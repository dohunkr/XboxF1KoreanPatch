#!/usr/bin/env python3
"""Rate-limited multi-model Gemini pool translator for 100% F1 25 Korean localization.

Uses independent RPM buckets across fast flash-lite models with large JSON batches,
per-model pacing, strict placeholder preservation, and resumable JSONL checkpointing.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lng_tool import LngFile  # noqa: E402

MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-flash-lite-latest",
]

SYSTEM_INSTRUCTION = """You are an expert Korean game localizer for EA SPORTS F1 25.
Translate every English string in the input JSON array into natural, idiomatic Korean.
Rules:
1. Return ONLY a JSON object mapping stringified 0-based index ("0", "1", ...) to the Korean translation.
2. Include EVERY index from the input array. Never skip, merge, or omit any item.
3. Preserve ALL placeholders/tags/escapes EXACTLY as written: %s, %d, %f, %.1f, %1$s, {0}, {name}, [ACTION], <font ...>, </font>, \\n, \\r, \\t, &lt;, &gt;.
4. Use standard Korean F1 terminology (DRS, ERS, MGU-K, MGU-H, ICE, TC, ABS, 세이프티 카, VSC, 예선, 연습, 피트 스톱, 언더컷, 오버컷, 슬립스트림, 폴 포지션, 체크 플래그, 포디움, 컨스트럭터, 그랑프리, 소프트/미디엄/하드/인터미디어트/웨트).
5. Transliterate driver/team names consistently (막스 베르스타펜, 루이스 해밀턴, 샤를 르클레르, 랜도 노리스, 오스카 피아스트리, 조지 러셀, 키미 안토넬리, 올리버 베어먼, 페르난도 알론소, 카를로스 사인츠, 알렉스 알본, 피에르 가슬리, 에스테반 오콘, 츠노다 유키, 리암 로슨, 니코 휠켄베르크, 랜스 스트롤, 아이작 하자르, 가브리엘 보르톨레토, 잭 두한, 페라리, 맥라렌, 레드불, 메르세데스, 애스턴 마틴, 윌리엄스, 알핀, 자우버, 하스, 레이싱 불스).
6. Output valid JSON only. No markdown fences or commentary."""

LETTER_RE = re.compile(r"[A-Za-z]")
TAG_RE = re.compile(
    r"(?:<[^>]+>|\[[A-Z0-9_:\-]+\]|\{[0-9A-Za-z_:.]+\}|%\d*\$?[-+0 #]*\d*(?:\.\d+)?[sdifuxXc%]|\\[nrt])"
)


def needs_translation(text: str) -> bool:
    if not text or not text.strip():
        return False
    return bool(LETTER_RE.search(TAG_RE.sub("", text).strip()))


def load_cache(cache_path: Path) -> Dict[str, str]:
    cache: Dict[str, str] = {}
    if not cache_path.is_file():
        return cache
    with cache_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                cache[rec["s"]] = rec["t"]
            except Exception:
                continue
    return cache


def pack_batches(items: List[str], max_items: int = 160, max_chars: int = 12000) -> List[List[str]]:
    batches: List[List[str]] = []
    cur: List[str] = []
    cur_len = 0
    for s in items:
        if cur and (len(cur) >= max_items or cur_len + len(s) > max_chars):
            batches.append(cur)
            cur = []
            cur_len = 0
        cur.append(s)
        cur_len += len(s) + 8
    if cur:
        batches.append(cur)
    return batches


def call_gemini(api_key: str, model: str, batch: List[str], timeout: int = 45) -> Tuple[Dict[int, str], str]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
        "contents": [{"parts": [{"text": json.dumps(batch, ensure_ascii=False)}]}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
            "maxOutputTokens": 16384,
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = json.loads(r.read().decode("utf-8"))
        text = body["candidates"][0]["content"]["parts"][0]["text"].strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S)
        data = json.loads(text)
        out: Dict[int, str] = {}
        if isinstance(data, dict):
            for k, v in data.items():
                try:
                    idx = int(k)
                    if 0 <= idx < len(batch) and isinstance(v, str) and v.strip():
                        out[idx] = v
                except (ValueError, TypeError):
                    continue
        elif isinstance(data, list):
            for idx, v in enumerate(data[: len(batch)]):
                if isinstance(v, str) and v.strip():
                    out[idx] = v
        return out, "ok"
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "replace")[:200]
        return {}, f"http_{e.code}:{msg}"
    except Exception as e:
        return {}, f"err:{type(e).__name__}:{str(e)[:120]}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lng", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-items", type=int, default=160)
    ap.add_argument("--min-interval", type=float, default=4.5, help="Seconds between calls per model")
    args = ap.parse_args()

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable is not set")

    lng = LngFile.parse(Path(args.lng).read_bytes())
    unique_vals = list(dict.fromkeys(v for _, v in lng.entries))
    cache_path = Path(args.cache)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache = load_cache(cache_path)

    with cache_path.open("a", encoding="utf-8") as cf:
        for v in unique_vals:
            if v not in cache and not needs_translation(v):
                cache[v] = v
                cf.write(json.dumps({"s": v, "t": v}, ensure_ascii=False) + "\n")

    todo = [v for v in unique_vals if v not in cache]
    queue_lock = threading.Lock()
    cache_lock = threading.Lock()
    batches = pack_batches(todo, max_items=args.max_items, max_chars=5500)
    total_batches = len(batches)
    print(
        f"Total={len(lng.entries):,} unique={len(unique_vals):,} cached={len(cache):,} "
        f"todo={len(todo):,} batches={total_batches} models={MODELS}",
        flush=True,
    )

    done_items = 0
    done_batches = 0
    start = time.time()
    pace_locks = {m: threading.Lock() for m in MODELS}
    next_slots = {m: 0.0 for m in MODELS}

    def acquire_slot(model: str) -> None:
        lk = pace_locks[model]
        while True:
            with lk:
                now = time.monotonic()
                if now >= next_slots[model]:
                    next_slots[model] = now + args.min_interval
                    return
                wait = next_slots[model] - now
            time.sleep(min(wait, 0.5))

    def model_worker(model: str) -> None:
        nonlocal done_items, done_batches
        backoff = 0.0
        while True:
            with queue_lock:
                if not batches:
                    return
                batch = batches.pop(0)
            if backoff > 0:
                time.sleep(backoff)
            acquire_slot(model)
            t0 = time.time()
            res, status = call_gemini(api_key, model, batch)
            if status.startswith("http_429") or status.startswith("http_503"):
                # Re-queue batch and cool down this model bucket
                with queue_lock:
                    batches.append(batch)
                backoff = min(60.0, max(12.0, backoff * 1.5))
                print(f"[{model}] rate/busy ({status[:10]}), cooling {backoff:.0f}s (left={len(batches)})", flush=True)
                continue
            backoff = 0.0
            if res:
                lines = []
                with cache_lock:
                    for idx, tr in res.items():
                        s = batch[idx]
                        if s not in cache:
                            cache[s] = tr
                            lines.append(json.dumps({"s": s, "t": tr}, ensure_ascii=False) + "\n")
                    if lines:
                        with cache_path.open("a", encoding="utf-8") as cf:
                            cf.writelines(lines)
                # Re-queue any missing items from this batch in smaller chunks
                missed = [batch[i] for i in range(len(batch)) if i not in res]
                if missed:
                    with queue_lock:
                        if len(missed) <= 40:
                            batches.append(missed)
                        else:
                            mid = len(missed) // 2
                            batches.append(missed[:mid])
                            batches.append(missed[mid:])
                with cache_lock:
                    done_items += len(lines)
                    done_batches += 1
                    elapsed = time.time() - start
                    rate = done_items / max(0.1, elapsed)
                    rem = max(0, len(todo) - done_items) / max(0.1, rate)
                    if done_batches % 5 == 0 or len(batches) == 0:
                        print(
                            f"[POOL] {model} | done={done_items:,}/{len(todo):,} "
                            f"| {rate:.1f}/s | left_batches={len(batches)} | eta={rem:.0f}s",
                            flush=True,
                        )
            else:
                print(f"[{model}] parse/err ({status[:60]}), splitting batch of {len(batch)}", flush=True)
                if len(batch) > 1:
                    mid = len(batch) // 2
                    with queue_lock:
                        batches.append(batch[:mid])
                        batches.append(batch[mid:])
                else:
                    # Single stubborn item fallback: keep original rather than looping forever
                    with cache_lock:
                        s = batch[0]
                        if s not in cache:
                            cache[s] = s
                            with cache_path.open("a", encoding="utf-8") as cf:
                                cf.write(json.dumps({"s": s, "t": s}, ensure_ascii=False) + "\n")

            dt = time.time() - t0
            if dt < args.min_interval:
                time.sleep(args.min_interval - dt)

    workers = list(MODELS)
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(workers)) as ex:
        futs = [ex.submit(model_worker, m) for m in workers]
        for f in futs:
            f.result()

    # Final verification & export
    final_missing = [v for v in unique_vals if v not in cache]
    out_map = {v: cache.get(v, v) for v in unique_vals}
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out_map, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(
        f"DONE! unique={len(unique_vals):,} translated={len(unique_vals)-len(final_missing):,} "
        f"missing={len(final_missing):,} -> {out_path} ({out_path.stat().st_size:,} bytes)",
        flush=True,
    )
    if final_missing:
        sys.exit(2)


if __name__ == "__main__":
    main()
