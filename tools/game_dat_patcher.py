#!/usr/bin/env python3
"""In-place AES-256 NeFS 1.6 patcher for F1 25 game.dat localisation entries.

Patches:
- localisation/2025_release/language_jap.lng: FULL 100% zero-trimming Korean LNGT (7,001,017 / 7,251,084 bytes)
- localisation/2025_release/language_eng.lng: Compacted Korean LNGT (fits stock 6,533,209-byte slot via suffix sharing)
Always keeps a clean stock backup in _KoreanPatchBackup/game.dat.bak.
"""
from __future__ import annotations

import json
import shutil
import struct
import sys
from pathlib import Path
from typing import Callable, List, Tuple

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_lng import find_nefs_header  # noqa: E402
from lng_tool import LngFile  # noqa: E402


def _parse_nefs_table(exe_path: Path):
    hdr = find_nefs_header(exe_path)
    key = bytes.fromhex(hdr[36:100].decode("ascii"))
    _vol, _hb, block_shift, _split = struct.unpack_from("<4H", hdr, 128)
    block_size = block_shift << 15
    entry_at, _, shared_at, _, name_at, block_at, volume_at, _ = struct.unpack_from("<8I", hdr, 136)
    raw = [struct.unpack_from("<5I", hdr, p) for p in range(entry_at, shared_at, 20)]
    sh = [struct.unpack_from("<5I", hdr, p) for p in range(shared_at, name_at, 20)]
    names = hdr[name_at:block_at]
    blocks = [struct.unpack_from("<IHH", hdr, p) for p in range(block_at, volume_at, 8)]

    def get_name(off: int) -> str:
        return names[off : names.find(b"\x00", off)].decode("utf-8", "replace")

    entries = {}
    for i, (lo, hi, s, fb, _) in enumerate(raw):
        parts = []
        at = i
        while True:
            p2, _, n2, _, _ = sh[raw[at][2]]
            parts.append(get_name(n2))
            if p2 == at or len(parts) > len(raw):
                break
            at = p2
        parts.reverse()
        entries["/".join(parts).lower()] = ((hi << 32) | lo, sh[s][3], fb)
    return key, block_size, blocks, entries


def _read_entry(dat_path: Path, key: bytes, block_size: int, blocks, entry) -> bytes:
    start, size, fb = entry
    cipher = Cipher(algorithms.AES(key), modes.ECB())
    nblk = (size + block_size - 1) // block_size
    out = bytearray()
    prev = 0
    with dat_path.open("rb") as df:
        df.seek(start)
        for bend, xform, _ in blocks[fb : fb + nblk]:
            clen = bend - prev
            prev = bend
            chunk = df.read(clen)
            if xform == 4:
                dec = cipher.decryptor()
                chunk = dec.update(chunk) + dec.finalize()
            elif xform != 0:
                raise RuntimeError(f"Unsupported transform {xform}")
            out.extend(chunk[: min(size - len(out), block_size, len(chunk))])
    return bytes(out)


def _write_entry(dat_path: Path, key: bytes, block_size: int, blocks, entry, payload: bytes) -> None:
    start, size, fb = entry
    if len(payload) > size:
        raise ValueError(f"Payload ({len(payload):,}) exceeds stock slot ({size:,})")
    padded = payload + b"\x00" * (size - len(payload))
    cipher = Cipher(algorithms.AES(key), modes.ECB())
    nblk = (size + block_size - 1) // block_size
    prev = 0
    cursor = 0
    with dat_path.open("r+b") as df:
        file_pos = start
        for bend, xform, _ in blocks[fb : fb + nblk]:
            clen = bend - prev
            prev = bend
            raw_chunk = padded[cursor : cursor + block_size]
            cursor += len(raw_chunk)
            if len(raw_chunk) < clen:
                raw_chunk += b"\x00" * (clen - len(raw_chunk))
            if xform == 4:
                enc = cipher.encryptor()
                out_chunk = enc.update(raw_chunk) + enc.finalize()
            else:
                out_chunk = raw_chunk
            df.seek(file_pos)
            df.write(out_chunk)
            file_pos += clen


def _build_suffix_lng(stock_lng: bytes, entries: List[Tuple[int, str, str]]) -> bytes:
    pos = 8
    pos += 8 + struct.unpack_from(">I", stock_lng, pos + 4)[0]
    hsht_end = pos + 8 + struct.unpack_from(">I", stock_lng, pos + 4)[0]
    pos = hsht_end
    sida_sz, count = struct.unpack_from(">II", stock_lng, pos + 4)
    sida_end = pos + 12 + sida_sz
    pos = sida_end
    sidb_sz = struct.unpack_from(">I", stock_lng, pos + 4)[0]
    sidb_end = pos + 8 + sidb_sz

    uniq = sorted({v.encode("utf-8", errors="surrogateescape") for _, _, v in entries}, key=lambda b: b[::-1])
    blob = bytearray()
    vmap = {}
    for i in range(len(uniq) - 1, -1, -1):
        vb = uniq[i]
        if i < len(uniq) - 1 and uniq[i + 1].endswith(vb):
            vmap[vb] = vmap[uniq[i + 1]] + (len(uniq[i + 1]) - len(vb))
            continue
        vmap[vb] = len(blob)
        blob.extend(vb)
        blob.append(0)
    sida = bytearray()
    for k_off, _, v in entries:
        sida.extend(struct.pack(">II", k_off, vmap[v.encode("utf-8", errors="surrogateescape")]))
    body = (
        stock_lng[8:hsht_end]
        + b"SIDA"
        + struct.pack(">II", len(sida), count)
        + bytes(sida)
        + stock_lng[sida_end:sidb_end]
        + b"LNGB"
        + struct.pack(">I", len(blob))
        + bytes(blob)
    )
    return b"LNGT" + struct.pack(">I", 8 + len(body)) + body


def _parse_key_entries(stock_lng: bytes) -> List[Tuple[int, str, str]]:
    pos = 8
    pos += 8 + struct.unpack_from(">I", stock_lng, pos + 4)[0]
    pos += 8 + struct.unpack_from(">I", stock_lng, pos + 4)[0]
    sida_sz, count = struct.unpack_from(">II", stock_lng, pos + 4)
    sida_off = pos + 12
    pos = sida_off + sida_sz
    sidb_sz = struct.unpack_from(">I", stock_lng, pos + 4)[0]
    sidb = stock_lng[pos + 8 : pos + 8 + sidb_sz]
    pos += 8 + sidb_sz
    lngb_sz = struct.unpack_from(">I", stock_lng, pos + 4)[0]
    lngb = stock_lng[pos + 8 : pos + 8 + lngb_sz]
    out = []
    for i in range(count):
        k_off, v_off = struct.unpack_from(">II", stock_lng, sida_off + i * 8)
        key = sidb[k_off : sidb.find(b"\x00", k_off)].decode("utf-8", errors="surrogateescape")
        val = lngb[v_off : lngb.find(b"\x00", v_off)].decode("utf-8", errors="surrogateescape")
        out.append((k_off, key, val))
    return out


def patch_game_dat(game_dir: Path, trans_json: Path, log: Callable[[str], None] = print) -> dict:
    dat_path = game_dir / "game.dat"
    bak_path = game_dir / "_KoreanPatchBackup" / "game.dat.bak"
    bak_path.parent.mkdir(parents=True, exist_ok=True)
    if not bak_path.is_file():
        shutil.copy2(dat_path, bak_path)
        log(f"원본 game.dat 백업 완료 ({bak_path.stat().st_size:,} bytes)")
    # Always patch cleanly from stock backup (idempotent)
    shutil.copy2(bak_path, dat_path)

    trans_map = json.loads(trans_json.read_text(encoding="utf-8"))
    key, block_size, blocks, entries = _parse_nefs_table(game_dir / "F1_25.exe")

    eng_entry = entries["localisation/2025_release/language_eng.lng"]
    jap_entry = entries["localisation/2025_release/language_jap.lng"]
    stock_eng = _read_entry(bak_path, key, block_size, blocks, eng_entry)
    stock_jap = _read_entry(bak_path, key, block_size, blocks, jap_entry)
    eng_by_key = dict(LngFile.parse(stock_eng).entries)

    # 1. FULL 100% ZERO-TRIMMING Korean -> language_jap.lng slot
    jap_raw = _parse_key_entries(stock_jap)
    jap_ko = [(k_off, k, trans_map.get(eng_by_key.get(k, ""), eng_by_key.get(k, ""))) for k_off, k, _ in jap_raw]
    jap_payload = _build_suffix_lng(stock_jap, jap_ko)
    _write_entry(dat_path, key, block_size, blocks, jap_entry, jap_payload)
    log(f"game.dat language_jap.lng 무축약 100% 한글 삽입 완료 ({len(jap_payload):,} / {jap_entry[1]:,} bytes)")

    # 2. Suffix-shared Korean -> language_eng.lng slot (fallback if EA App launches en_GB)
    eng_raw = _parse_key_entries(stock_eng)
    eng_ko = []
    for k_off, k, v in eng_raw:
        kv = trans_map.get(v, v).replace("\r\n", "\n").replace("  ", " ")
        if k in ("lng_eula_body", "lng_eula_body_2"):
            kv = "EA 사용자 계약 전문은 ea.com/ko-kr/legal/user-agreement 에서 확인할 수 있습니다."
        elif k in ("lng_privacy_policy_body", "lng_privacy_policy_body_2"):
            kv = "EA 개인정보 및 쿠키 정책 전문은 ea.com/ko-kr/legal/privacy-and-cookie-policy 에서 확인할 수 있습니다."
        eng_ko.append((k_off, k, kv))
    eng_payload = _build_suffix_lng(stock_eng, eng_ko)
    for pfx in ("lng_subtitle_com2_", "lng_subtitle_f2com2_", "lng_subtitle_f2com1_", "lng_subtitle_com1_customdriver_"):
        if len(eng_payload) <= eng_entry[1]:
            break
        eng_ko = [(ko, k, "" if k.startswith(pfx) else v) for ko, k, v in eng_ko]
        eng_payload = _build_suffix_lng(stock_eng, eng_ko)
    _write_entry(dat_path, key, block_size, blocks, eng_entry, eng_payload)
    log(f"game.dat language_eng.lng 한글 삽입 완료 ({len(eng_payload):,} / {eng_entry[1]:,} bytes)")

    return {
        "jap_bytes": len(jap_payload),
        "jap_slot": jap_entry[1],
        "eng_bytes": len(eng_payload),
        "eng_slot": eng_entry[1],
    }
