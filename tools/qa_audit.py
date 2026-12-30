#!/usr/bin/env python3
"""Strict QA auditor for F1 25 Korean localization cache.

Detects:
1. Placeholder / tag mismatches (exact multiset comparison — catches index-shifted batches!)
2. Extreme length-ratio anomalies (catches index-shifted batches even without tags)
3. Identical untranslated English sentences (excluding pure tags/proper event titles)
4. Garbled/replacement characters or empty translations
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Dict, List

TAG_RE = re.compile(
    r"(?:<[^>]+>|\[[^\]]+\]|\{[^}]+\}|%\d*\$?[-+0 #]*\d*(?:\.\d+)?[sdifuxXc%]|\\[nrt])"
)
HAS_KO = re.compile(r"[가-힣]")
EN_WORD = re.compile(r"[A-Za-z]{3,}")


def audit_cache(cache: Dict[str, str]) -> Dict[str, List[str]]:
    ph_mismatch: List[str] = []
    len_anomaly: List[str] = []
    untranslated: List[str] = []
    garbled: List[str] = []
    flagged_set = set()

    for s, t in cache.items():
        if not s or not s.strip():
            continue
        if not isinstance(t, str) or not t.strip() or "\ufffd" in t:
            garbled.append(s)
            flagged_set.add(s)
            continue

        s_tags = sorted(TAG_RE.findall(s))
        t_tags = sorted(TAG_RE.findall(t))
        if s_tags != t_tags:
            ph_mismatch.append(s)
            flagged_set.add(s)
            continue

        st = TAG_RE.sub("", s).strip()
        tt = TAG_RE.sub("", t).strip()
        if not st:
            continue

        # Length anomaly check (Korean is typically 0.35x .. 1.6x of English char count)
        if len(st) >= 20 and (len(tt) > len(st) * 2.1 + 12 or len(tt) < len(st) * 0.18):
            len_anomaly.append(s)
            flagged_set.add(s)
            continue
        if len(st) <= 12 and len(tt) >= 45:
            len_anomaly.append(s)
            flagged_set.add(s)
            continue

        # Untranslated English sentences (2+ English words, no Korean at all)
        if s == t and not HAS_KO.search(tt):
            words = EN_WORD.findall(st)
            if len(words) >= 2 and not st.isupper():
                untranslated.append(s)
                flagged_set.add(s)

    return {
        "ph_mismatch": ph_mismatch,
        "len_anomaly": len_anomaly,
        "untranslated": untranslated,
        "garbled": garbled,
        "all_flagged": sorted(flagged_set),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--out-flagged", required=True)
    args = ap.parse_args()

    cache: Dict[str, str] = {}
    with Path(args.cache).open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
                cache[r["s"]] = r["t"]
            except Exception:
                continue

    res = audit_cache(cache)
    print(f"Audited {len(cache):,} entries:")
    print(f"  ph_mismatch  : {len(res['ph_mismatch'])}")
    print(f"  len_anomaly  : {len(res['len_anomaly'])}")
    print(f"  untranslated : {len(res['untranslated'])}")
    print(f"  garbled      : {len(res['garbled'])}")
    print(f"  TOTAL FLAGGED: {len(res['all_flagged'])}")

    out_p = Path(args.out_flagged)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(res["all_flagged"], ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"Wrote {out_p} ({out_p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
