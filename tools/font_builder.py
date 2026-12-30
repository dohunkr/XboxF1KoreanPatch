#!/usr/bin/env python3
"""Build a Hangul-enabled F1 25 UIFont ERPK archive (fonts_japanese.erp) from stock fonts_japanese.erp.

Keeps sub-tables 0 and 1 (Latin/Condensed/symbols) completely intact and replaces sub-table 2
with crisp Signed Distance Field (SDF) glyphs rendered from a local Korean TTF (e.g. Malgun Gothic Bold
or Noto Sans KR) covering KS X 1001 Hangul syllables + Hangul Jamo + extra characters from translation data.
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path
from typing import Dict, List, Set, Tuple

import numpy as np
import zstandard as zstd
from PIL import Image, ImageDraw, ImageFont

PAGE_W = 1024
PAGE_H = 512
GLYPH_REC_SIZE = 80
GLYPH_TABLE_COUNT_OFF = 0x8F733
SUBTABLE_START_OFF = 0x8F73B
FMTA_NUM_PAGES_OFF = 0x70

# Exact offsets inside ERPK res_info (bytes 48..361 of stock fonts_japanese.erp)
# Each fragment record is: name(4B) + offset(u64) + unpacked(u64) + flags(5B) + packed(u64)
INFO_TEMP_UNPACKED = 0x6E
INFO_TEMP_PACKED = 0x7B
INFO_TEMPP_OFFSET = 0x87
INFO_TEMPP_UNPACKED = 0x8F
INFO_TEMPP_PACKED = 0x9C
INFO_FMTA_OFFSET = 0x10C
INFO_FMTA_UNPACKED = 0x114
INFO_FMTA_PACKED = 0x121

# SDF rendering parameters matching stock JapaneseHybridCondensed
CELL_FONT_SIZE = 44
PAD = 5
SDF_SPREAD = 4.0
CELL_STEP_Y = 54
CELL_MARGIN_X = 2


def ks_x_1001_hangul() -> List[str]:
    """Return all 2,350 KS X 1001 Hangul syllables (EUC-KR rows 0xB0..0xC8)."""
    chars: List[str] = []
    for lead in range(0xB0, 0xC9):
        for trail in range(0xA1, 0xFF):
            try:
                ch = bytes([lead, trail]).decode("euc-kr")
                if "\uAC00" <= ch <= "\uD7A3":
                    chars.append(ch)
            except UnicodeDecodeError:
                continue
    return chars


def compute_sdf_8bit(mask: np.ndarray, spread: float = SDF_SPREAD) -> np.ndarray:
    """Compute fast 8-bit SDF matching stock F1 25 font atlas (edge at ~128, bg 0, inside >128)."""
    # Use exact Euclidean distance transform via pure NumPy fallback or scipy if available
    try:
        from scipy.ndimage import distance_transform_edt

        inside = mask > 127
        dist_out = distance_transform_edt(~inside)
        dist_in = distance_transform_edt(inside)
        signed = dist_in - dist_out
    except ImportError:
        # Pure-NumPy Chamfer 2-pass approximate EDT (fast enough for small 52x52 glyph patches)
        h, w = mask.shape
        inside = mask > 127
        dist_out = _chamfer_dt(~inside, h, w)
        dist_in = _chamfer_dt(inside, h, w)
        signed = dist_in - dist_out

    norm = 0.5 + signed / (2.0 * spread)
    norm = np.clip(norm, 0.0, 1.0)
    # Match stock JapaneseHybridCondensed peak (~195-204 inside thin strokes, 0 far outside)
    return (norm * 255.0).astype(np.uint8)


def _chamfer_dt(binary: np.ndarray, h: int, w: int) -> np.ndarray:
    inf = 1e6
    d = np.where(binary, inf, 0.0).astype(np.float32)
    s2 = 1.4142135
    for y in range(h):
        row = d[y]
        for x in range(w):
            v = row[x]
            if v == 0.0:
                continue
            if y > 0:
                up = d[y - 1]
                if up[x] + 1.0 < v:
                    v = up[x] + 1.0
                if x > 0 and up[x - 1] + s2 < v:
                    v = up[x - 1] + s2
                if x + 1 < w and up[x + 1] + s2 < v:
                    v = up[x + 1] + s2
            if x > 0 and row[x - 1] + 1.0 < v:
                v = row[x - 1] + 1.0
            row[x] = v
    for y in range(h - 1, -1, -1):
        row = d[y]
        for x in range(w - 1, -1, -1):
            v = row[x]
            if v == 0.0:
                continue
            if y + 1 < h:
                dn = d[y + 1]
                if dn[x] + 1.0 < v:
                    v = dn[x] + 1.0
                if x > 0 and dn[x - 1] + s2 < v:
                    v = dn[x - 1] + s2
                if x + 1 < w and dn[x + 1] + s2 < v:
                    v = dn[x + 1] + s2
            if x + 1 < w and row[x + 1] + 1.0 < v:
                v = row[x + 1] + 1.0
            row[x] = v
    return d


def pick_korean_font(explicit: str | None = None) -> Path:
    if explicit:
        p = Path(explicit)
        if p.is_file():
            return p
        raise FileNotFoundError(f"Font not found: {p}")
    candidates = [
        Path(r"C:\Windows\Fonts\malgunbd.ttf"),
        Path(r"C:\Windows\Fonts\malgun.ttf"),
        Path(r"C:\Windows\Fonts\Hancom Gothic Bold.ttf"),
        Path(r"C:\Windows\Fonts\HANDotumB.ttf"),
        Path(r"C:\Windows\Fonts\NotoSansKR-VF.ttf"),
        Path(r"C:\Windows\Fonts\gulim.ttc"),
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError("No Korean TTF font found in C:\\Windows\\Fonts")


def collect_target_chars(translations_json: Path | None, existing_cps: Set[int]) -> List[int]:
    chars: Set[int] = set()
    # Always include full KS X 1001 2,350 Hangul syllables
    for ch in ks_x_1001_hangul():
        chars.add(ord(ch))
    # Hangul Compatibility Jamo (ㄱ..ㅎ, ㅏ..ㅣ)
    for cp in range(0x3131, 0x3164):
        chars.add(cp)
    # Common Korean punctuation/brackets
    for ch in "·…‘’“”「」『』《》〈〉【】（）※★☆♠♣♥♦→←↑↓°±×÷₩":
        chars.add(ord(ch))
    # Include every non-ASCII character actually used in translations!
    if translations_json and translations_json.is_file():
        data = json.loads(translations_json.read_text(encoding="utf-8"))
        vals = data.values() if isinstance(data, dict) else []
        for s in vals:
            if not isinstance(s, str):
                continue
            for ch in s:
                cp = ord(ch)
                if 0xAC00 <= cp <= 0xD7A3 or 0x3131 <= cp <= 0x318F:
                    chars.add(cp)
                elif cp > 0x7F and cp not in existing_cps and cp <= 0xFFFF:
                    chars.add(cp)
    # Remove codepoints already provided by sub-tables 0 and 1
    out = sorted(cp for cp in chars if cp not in existing_cps)
    return out


def render_hangul_pages(
    base_pages: bytearray,
    base_page_count: int,
    cps: List[int],
    font_path: Path,
    start_gidx: int = 1,
) -> Tuple[bytearray, int, List[bytes]]:
    font = ImageFont.truetype(str(font_path), CELL_FONT_SIZE)
    pages = bytearray(base_pages)
    # Append new pages starting cleanly after existing stock pages used by sub-tables 0 & 1
    cur_page = base_page_count
    page_buf = np.zeros((PAGE_H, PAGE_W), dtype=np.uint8)
    cx = CELL_MARGIN_X
    cy = 2
    row_h = CELL_STEP_Y
    records: List[bytes] = []

    def flush_page() -> None:
        nonlocal cur_page, page_buf, cx, cy
        pages.extend(page_buf.tobytes())
        cur_page += 1
        page_buf = np.zeros((PAGE_H, PAGE_W), dtype=np.uint8)
        cx = CELL_MARGIN_X
        cy = 2

    scale_div = 70.0
    em_div = 64.0
    for idx_off, cp in enumerate(cps):
        ch = chr(cp)
        bbox = font.getbbox(ch)
        if bbox is None:
            continue
        bx0, by0, bx1, by1 = bbox
        gw = max(4, bx1 - bx0)
        gh = max(4, by1 - by0)
        tw = gw + PAD * 2
        th = gh + PAD * 2
        if tw >= PAGE_W - 4 or th >= PAGE_H - 4:
            continue

        if cx + tw + CELL_MARGIN_X > PAGE_W:
            cx = CELL_MARGIN_X
            cy += row_h
        if cy + th + 2 > PAGE_H:
            flush_page()

        # Render crisp grayscale mask then compute SDF
        canvas = Image.new("L", (tw, th), 0)
        draw = ImageDraw.Draw(canvas)
        draw.text((PAD - bx0, PAD - by0), ch, fill=255, font=font)
        sdf = compute_sdf_8bit(np.asarray(canvas, dtype=np.uint8), SDF_SPREAD)
        page_buf[cy : cy + th, cx : cx + tw] = sdf

        adv = float(font.getlength(ch))
        bearing_x = max(0.0, float(bx0))
        bearing_y = max(0.0, float(CELL_FONT_SIZE - by0))
        u0 = cx / PAGE_W
        v0 = cy / PAGE_H
        u1 = (cx + tw) / PAGE_W
        v1 = (cy + th) / PAGE_H

        f10 = tw / scale_div
        f11 = -th / scale_div
        f12 = (tw + 20.0) / scale_div
        f13 = -(th + 20.0) / scale_div
        f14 = SDF_SPREAD / scale_div
        f15 = bearing_x / em_div
        f16 = min(1.0, (bearing_y + 10.0) / em_div)

        rec = struct.pack(
            "<II17fI",
            cp,
            start_gidx + idx_off,
            bearing_x,
            bearing_y,
            float(gw),
            float(gh),
            bearing_x,
            adv,
            u0,
            v0,
            u1,
            v1,
            f10,
            f11,
            f12,
            f13,
            f14,
            f15,
            f16,
            cur_page,
        )
        records.append(rec)
        cx += tw + CELL_MARGIN_X

    # Flush final page if any glyphs were written to it
    if cx > CELL_MARGIN_X or cy > 2:
        flush_page()

    return pages, cur_page, records


def build_font_erp(
    stock_erp_path: Path,
    out_erp_path: Path,
    font_path: Path,
    translations_json: Path | None = None,
) -> Dict[str, int]:
    d = stock_erp_path.read_bytes()
    magic, ver, pad, info_off, info_size, data_off = struct.unpack_from("<4sIQQQQ", d, 0)
    if magic != b"ERPK" or ver != 3:
        raise ValueError(f"Unexpected ERPK header: magic={magic!r} ver={ver}")

    dc = zstd.ZstdDecompressor()
    # Read exact stock fragment offsets
    t_unp = struct.unpack_from("<Q", d, info_off + INFO_TEMP_UNPACKED)[0]
    t_pk = struct.unpack_from("<Q", d, info_off + INFO_TEMP_PACKED)[0]
    tp_off = struct.unpack_from("<Q", d, info_off + INFO_TEMPP_OFFSET)[0]
    tp_unp = struct.unpack_from("<Q", d, info_off + INFO_TEMPP_UNPACKED)[0]
    tp_pk = struct.unpack_from("<Q", d, info_off + INFO_TEMPP_PACKED)[0]
    fm_off = struct.unpack_from("<Q", d, info_off + INFO_FMTA_OFFSET)[0]
    fm_unp = struct.unpack_from("<Q", d, info_off + INFO_FMTA_UNPACKED)[0]
    fm_pk = struct.unpack_from("<Q", d, info_off + INFO_FMTA_PACKED)[0]

    temp_raw = bytearray(dc.decompress(d[data_off : data_off + t_pk], max_output_size=t_unp + 1024))
    pages_raw = dc.decompress(
        d[data_off + tp_off : data_off + tp_off + tp_pk], max_output_size=tp_unp + 1024
    )
    fmta_raw = dc.decompress(
        d[data_off + fm_off : data_off + fm_off + fm_pk], max_output_size=fm_unp + 1024
    )

    # Parse stock sub-tables 0 and 1 (keep them verbatim so Latin/UI icons never break)
    pos = SUBTABLE_START_OFF
    sub0_cnt = struct.unpack_from("<I", fmta_raw, pos)[0]
    pos0_end = pos + 4 + sub0_cnt * GLYPH_REC_SIZE
    sub1_cnt = struct.unpack_from("<I", fmta_raw, pos0_end)[0]
    pos1_end = pos0_end + 4 + sub1_cnt * GLYPH_REC_SIZE

    existing_cps: Set[int] = set()
    used_pages: Set[int] = set()
    for base, cnt in ((pos + 4, sub0_cnt), (pos0_end + 4, sub1_cnt)):
        for i in range(cnt):
            cp, _gidx = struct.unpack_from("<II", fmta_raw, base + i * GLYPH_REC_SIZE)
            pg = struct.unpack_from("<I", fmta_raw, base + i * GLYPH_REC_SIZE + 76)[0]
            existing_cps.add(cp)
            used_pages.add(pg)

    max_used_page = max(used_pages) + 1
    orig_page_count = struct.unpack_from("<I", temp_raw, 7 * 4)[0]
    # Keep stock pages used by sub-tables 0 and 1 (actually keep all orig_page_count? Trim unused tail?
    # Better: keep orig_page_count so page indices referenced by sub0/sub1 are 100% valid, or keep max_used_page.)
    base_page_count = max(max_used_page, orig_page_count)
    base_pages = bytearray(pages_raw[: base_page_count * PAGE_W * PAGE_H])

    target_cps = collect_target_chars(translations_json, existing_cps)
    new_pages, total_pages, hangul_recs = render_hangul_pages(
        base_pages=base_pages,
        base_page_count=base_page_count,
        cps=target_cps,
        font_path=font_path,
        start_gidx=1,
    )

    # Rebuild fmta: keep 0x00..SUBTABLE_START_OFF + sub0 + sub1, replace sub2 with hangul_recs
    new_total_glyphs = sub0_cnt + sub1_cnt + len(hangul_recs)
    new_fmta = bytearray(fmta_raw[:pos1_end])
    struct.pack_into("<I", new_fmta, GLYPH_TABLE_COUNT_OFF, new_total_glyphs)
    struct.pack_into("<I", new_fmta, FMTA_NUM_PAGES_OFF, total_pages)
    new_fmta.extend(struct.pack("<I", len(hangul_recs)))
    for rec in hangul_recs:
        new_fmta.extend(rec)

    # Update temp descriptor page count
    struct.pack_into("<I", temp_raw, 7 * 4, total_pages)

    # Compress all 3 streams with zstd (level 6 for good speed/size ratio)
    cc = zstd.ZstdCompressor(level=6)
    temp_z = cc.compress(bytes(temp_raw))
    pages_z = cc.compress(bytes(new_pages))
    fmta_z = cc.compress(bytes(new_fmta))

    new_tp_off = len(temp_z)
    new_fm_off = new_tp_off + len(pages_z)

    # Patch ERPK res_info sizes and offsets
    new_info = bytearray(d[info_off : info_off + info_size])
    struct.pack_into("<Q", new_info, INFO_TEMP_UNPACKED, len(temp_raw))
    struct.pack_into("<Q", new_info, INFO_TEMP_PACKED, len(temp_z))
    struct.pack_into("<Q", new_info, INFO_TEMPP_OFFSET, new_tp_off)
    struct.pack_into("<Q", new_info, INFO_TEMPP_UNPACKED, len(new_pages))
    struct.pack_into("<Q", new_info, INFO_TEMPP_PACKED, len(pages_z))
    struct.pack_into("<Q", new_info, INFO_FMTA_OFFSET, new_fm_off)
    struct.pack_into("<Q", new_info, INFO_FMTA_UNPACKED, len(new_fmta))
    struct.pack_into("<Q", new_info, INFO_FMTA_PACKED, len(fmta_z))

    out_bytes = d[:info_off] + bytes(new_info) + temp_z + pages_z + fmta_z
    out_erp_path.parent.mkdir(parents=True, exist_ok=True)
    out_erp_path.write_bytes(out_bytes)

    return {
        "sub0": sub0_cnt,
        "sub1": sub1_cnt,
        "hangul_glyphs": len(hangul_recs),
        "total_glyphs": new_total_glyphs,
        "total_pages": total_pages,
        "output_bytes": len(out_bytes),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stock-erp", required=True, help="Path to stock fonts_japanese.erp")
    ap.add_argument("--out-erp", required=True, help="Output patched fonts_japanese.erp")
    ap.add_argument("--font", default=None, help="Path to Korean TTF font (auto-detected if omitted)")
    ap.add_argument("--translations", default=None, help="Optional translations_ko.json for full char coverage")
    args = ap.parse_args()

    font_path = pick_korean_font(args.font)
    print(f"Using Korean font: {font_path}")
    stats = build_font_erp(
        stock_erp_path=Path(args.stock_erp),
        out_erp_path=Path(args.out_erp),
        font_path=font_path,
        translations_json=Path(args.translations) if args.translations else None,
    )
    print("Font ERP built OK:", json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
