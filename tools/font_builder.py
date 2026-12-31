#!/usr/bin/env python3
"""Build Hangul-enabled F1 25 UIFont ERPK archives (fonts_japanese.erp & fonts_efigs_r_p.erp).

Exact verified format:
- Each UIFont `fmta` embeds 3 TTF files starting at 0x2cf (len-prefixed), followed by (total_glyphs, 3)
  and 3 sub-tables of 80-byte SDF glyph records.
- Keeps ttf[0]/ttf[1] (Formula 1 Display/TV Latin, numbers, icons) verbatim and replaces ttf[2]
  with a fontTools.subset Korean TTF (malgun.ttf / malgunbd.ttf) matched 1:1 by glyph_id.
- Atlas pages are stored top-down while `v0, v1` are BOTTOM-UP: (H - (y+h))/H .. (H - y)/H.
- SDF intensity uses the exact native F1 25 curve: `clip(128.0 + signed_px * 16.0, 0, 255)` (edge=128, slope=16/px, 2x supersampled EDT).
"""
from __future__ import annotations

import argparse
import io
import json
import os
import struct
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple

import numpy as np
import zstandard as zstd
from fontTools import subset
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

PAGE_W = 1024
PAGE_H = 512
GLYPH_REC_SIZE = 80

INFO_TEMP_UNPACKED = 0x6E
INFO_TEMP_PACKED = 0x7B
INFO_TEMPP_OFFSET = 0x87
INFO_TEMPP_UNPACKED = 0x8F
INFO_TEMPP_PACKED = 0x9C
INFO_FMTA_OFFSET = 0x10C
INFO_FMTA_UNPACKED = 0x114
INFO_FMTA_PACKED = 0x121

CELL_FONT_SIZE = 44
PAD = 5
SDF_SPREAD = 8.0
SDF_EDGE = 128.0
SDF_SLOPE = 16.0
SDF_SS = 2
CELL_STEP_Y = 60
CELL_MARGIN_X = 2


def ks_x_1001_hangul() -> List[str]:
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


def _chamfer_dt(binary: np.ndarray, h: int, w: int) -> np.ndarray:
    d = np.where(binary, 1e6, 0.0).astype(np.float32)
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


def compute_sdf_8bit(mask: np.ndarray, spread: float = SDF_SPREAD) -> np.ndarray:
    """Legacy 1x SDF matching F1 25 native curve: edge=128, slope=16/px, spread=8px."""
    try:
        from scipy.ndimage import distance_transform_edt

        inside = mask > 127
        signed = distance_transform_edt(inside) - distance_transform_edt(~inside)
    except ImportError:
        h, w = mask.shape
        inside = mask > 127
        signed = _chamfer_dt(inside, h, w) - _chamfer_dt(~inside, h, w)
    return np.clip(SDF_EDGE + signed * SDF_SLOPE, 0.0, 255.0).astype(np.uint8)


def render_glyph_sdf(pil_font_ss: ImageFont.FreeTypeFont, ch: str, tw: int, th: int, bx0: int, by0: int) -> np.ndarray:
    """Render glyph at SDF_SS supersampling and compute exact F1 25 SDF (edge=128, slope=16/px)."""
    ss = SDF_SS
    sw, sh = tw * ss, th * ss
    canvas = Image.new("L", (sw, sh), 0)
    ImageDraw.Draw(canvas).text((PAD * ss - bx0, PAD * ss - by0), ch, fill=255, font=pil_font_ss)
    mask = np.asarray(canvas, dtype=np.uint8) > 127
    try:
        from scipy.ndimage import distance_transform_edt

        signed_ss = (distance_transform_edt(mask) - distance_transform_edt(~mask)) / float(ss)
    except ImportError:
        signed_ss = (_chamfer_dt(mask, sh, sw) - _chamfer_dt(~mask, sh, sw)) / float(ss)
    signed = signed_ss.reshape(th, ss, tw, ss).mean(axis=(1, 3))
    return np.clip(SDF_EDGE + signed * SDF_SLOPE, 0.0, 255.0).astype(np.uint8)


def _bundled_font_dirs() -> List[Path]:
    dirs: List[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        dirs.append(Path(meipass) / "assets" / "fonts")
    dirs.append(Path(__file__).resolve().parent.parent / "assets" / "fonts")
    return dirs


def pick_korean_font(explicit: str | None = None, bold: bool = True) -> Path:
    if explicit:
        p = Path(explicit)
        if p.is_file():
            return p
        raise FileNotFoundError(f"Font not found: {p}")
    user_fonts = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"
    win_fonts = Path(r"C:\Windows\Fonts")
    pretendard_names = (
        [
            "Pretendard-Bold.ttf",
            "Pretendard-Bold.otf",
            "Pretendard-ExtraBold.ttf",
            "Pretendard-ExtraBold.otf",
            "Pretendard-SemiBold.ttf",
            "Pretendard-SemiBold.otf",
        ]
        if bold
        else [
            "Pretendard-Regular.ttf",
            "Pretendard-Regular.otf",
            "Pretendard-Medium.ttf",
            "Pretendard-Medium.otf",
            "Pretendard-ExtraBold.ttf",
            "Pretendard-ExtraBold.otf",
        ]
    )
    for base in (*_bundled_font_dirs(), user_fonts, win_fonts):
        for name in pretendard_names:
            p = base / name
            if p.is_file():
                return p
    cands = (
        [r"C:\Windows\Fonts\malgunbd.ttf", r"C:\Windows\Fonts\malgun.ttf", r"C:\Windows\Fonts\Hancom Gothic Bold.ttf"]
        if bold
        else [r"C:\Windows\Fonts\malgun.ttf", r"C:\Windows\Fonts\malgunbd.ttf", r"C:\Windows\Fonts\Hancom Gothic Regular.ttf"]
    )
    for c in cands:
        p = Path(c)
        if p.is_file():
            return p
    raise FileNotFoundError("No Korean TTF/OTF font found in Windows Fonts")


def collect_target_chars(translations_json: Path | None, existing_cps: Set[int]) -> List[int]:
    chars: Set[int] = {ord(ch) for ch in ks_x_1001_hangul()}
    for cp in range(0x3131, 0x3164):
        chars.add(cp)
    for ch in "·…‘’“”「」『』《》〈〉【】（）※★☆♠♣♥♦→←↑↓°±×÷₩":
        chars.add(ord(ch))
    if translations_json and translations_json.is_file():
        data = json.loads(translations_json.read_text(encoding="utf-8"))
        for s in data.values() if isinstance(data, dict) else []:
            if not isinstance(s, str):
                continue
            for ch in s:
                cp = ord(ch)
                if 0xAC00 <= cp <= 0xD7A3 or 0x3131 <= cp <= 0x318F:
                    chars.add(cp)
                elif cp > 0x7F and cp not in existing_cps and cp <= 0xFFFF:
                    chars.add(cp)
    return sorted(cp for cp in chars if cp not in existing_cps)


def _convert_cff_to_ttf(tt: TTFont) -> TTFont:
    """Convert a subsetted CFF (.otf) TTFont into a TrueType (glyf) TTFont."""
    glyph_order = tt.getGlyphOrder()
    glyph_set = tt.getGlyphSet()
    glyf_dict = {}
    for gname in glyph_order:
        tt_pen = TTGlyphPen(glyph_set)
        cu_pen = Cu2QuPen(tt_pen, max_err=1.0, reverse_direction=True)
        glyph_set[gname].draw(cu_pen)
        glyf_dict[gname] = tt_pen.glyph()

    head = tt["head"]
    hhea = tt["hhea"]
    os2 = tt["OS/2"]
    hmtx = tt["hmtx"].metrics
    cmap = tt.getBestCmap() or {}
    name_tbl = tt["name"]
    family = name_tbl.getDebugName(1) or "Pretendard"
    style = name_tbl.getDebugName(2) or "Regular"

    fb = FontBuilder(head.unitsPerEm, isTTF=True)
    fb.setupGlyphOrder(glyph_order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyf_dict)
    fb.setupHorizontalMetrics(hmtx)
    fb.setupHorizontalHeader(ascent=hhea.ascent, descent=hhea.descent, lineGap=hhea.lineGap)
    fb.setupNameTable({"familyName": family, "styleName": style})
    fb.setupOS2(
        sTypoAscender=os2.sTypoAscender,
        sTypoDescender=os2.sTypoDescender,
        sTypoLineGap=os2.sTypoLineGap,
        usWinAscent=os2.usWinAscent,
        usWinDescent=os2.usWinDescent,
        usWeightClass=os2.usWeightClass,
    )
    fb.setupPost()
    return fb.font


def build_subset_ttf(font_path: Path, codepoints: List[int]) -> Tuple[bytes, Dict[int, int]]:
    tt = TTFont(str(font_path))
    opts = subset.Options()
    opts.layout_features = []
    opts.name_IDs = [0, 1, 2, 3, 4, 6]
    opts.hinting = False
    opts.desubroutinize = True
    opts.drop_tables += ["GPOS", "GSUB", "GDEF", "BASE", "JSTF", "DSIG", "hdmx", "LTSH", "VDMX", "PCLT"]
    sub = subset.Subsetter(options=opts)
    sub.populate(unicodes=codepoints)
    sub.subset(tt)
    if "CFF " in tt or "CFF2" in tt:
        tt = _convert_cff_to_ttf(tt)
    buf = io.BytesIO()
    tt.save(buf)
    raw = buf.getvalue()
    tt2 = TTFont(io.BytesIO(raw))
    cmap = tt2.getBestCmap()
    cp_to_gid = {cp: tt2.getGlyphID(gn) for cp, gn in cmap.items() if cp in codepoints}
    return raw, cp_to_gid


def _rebuild_single_uifont(
    temp_raw: bytearray, pages_raw: bytes, fmta_raw: bytearray, ko_ttf_path: Path, trans_json: Path | None
) -> Tuple[bytes, bytes, bytes, int, int]:
    idx_sub = fmta_raw.find(struct.pack("<II", 0x20, 3))
    if idx_sub == -1:
        raise ValueError("Could not locate sub0 marker (0x20, 3) in fmta")
    pos = 0x2CF
    ttfs = []
    for _ in range(3):
        sz = struct.unpack_from("<I", fmta_raw, pos)[0]
        pos += 4
        ttfs.append(bytes(fmta_raw[pos : pos + sz]))
        pos += sz

    s0_off = idx_sub - 4
    s0_cnt = struct.unpack_from("<I", fmta_raw, s0_off)[0]
    s1_off = s0_off + 4 + s0_cnt * GLYPH_REC_SIZE
    s1_cnt = struct.unpack_from("<I", fmta_raw, s1_off)[0]
    s2_off = s1_off + 4 + s1_cnt * GLYPH_REC_SIZE

    existing_cps: Set[int] = {
        struct.unpack_from("<I", fmta_raw, boff + i * GLYPH_REC_SIZE)[0]
        for boff, bcnt in ((s0_off + 4, s0_cnt), (s1_off + 4, s1_cnt))
        for i in range(bcnt)
    }
    target_cps = collect_target_chars(trans_json, existing_cps)
    ko_ttf_bytes, cp_to_gid = build_subset_ttf(ko_ttf_path, target_cps)
    valid_cps = sorted(cp_to_gid.keys())

    orig_pages = struct.unpack_from("<I", temp_raw, 28)[0]
    new_pages = bytearray(pages_raw)
    cur_page = orig_pages
    page_buf = np.zeros((PAGE_H, PAGE_W), dtype=np.uint8)
    cx, cy = CELL_MARGIN_X, 4
    s2_recs: List[bytes] = []

    def flush() -> None:
        nonlocal cur_page, page_buf, cx, cy
        new_pages.extend(page_buf.tobytes())
        cur_page += 1
        page_buf = np.zeros((PAGE_H, PAGE_W), dtype=np.uint8)
        cx, cy = CELL_MARGIN_X, 4

    pil_font = ImageFont.truetype(str(ko_ttf_path), CELL_FONT_SIZE)
    pil_font_ss = ImageFont.truetype(str(ko_ttf_path), CELL_FONT_SIZE * SDF_SS)
    scale_div, em_div = 70.0, 64.0
    for cp in valid_cps:
        ch = chr(cp)
        bbox = pil_font.getbbox(ch)
        if bbox is None:
            continue
        bx0, by0, bx1, by1 = bbox
        gw, gh = max(4, bx1 - bx0), max(4, by1 - by0)
        tw, th = gw + PAD * 2, gh + PAD * 2
        if tw >= PAGE_W - 4 or th >= PAGE_H - 4:
            continue
        if cx + tw + CELL_MARGIN_X > PAGE_W:
            cx, cy = CELL_MARGIN_X, cy + CELL_STEP_Y
        if cy + th + 4 > PAGE_H:
            flush()
        bbox_ss = pil_font_ss.getbbox(ch)
        ss_bx0, ss_by0 = (bbox_ss[0], bbox_ss[1]) if bbox_ss else (bx0 * SDF_SS, by0 * SDF_SS)
        page_buf[cy : cy + th, cx : cx + tw] = render_glyph_sdf(pil_font_ss, ch, tw, th, ss_bx0, ss_by0)
        adv = float(pil_font.getlength(ch))
        bx, by = max(0.0, float(bx0)), max(0.0, float(CELL_FONT_SIZE - by0))
        u0, u1 = cx / PAGE_W, (cx + tw) / PAGE_W
        v0, v1 = (PAGE_H - (cy + th)) / PAGE_H, (PAGE_H - cy) / PAGE_H
        s2_recs.append(
            struct.pack(
                "<II17fI",
                cp,
                cp_to_gid[cp],
                bx,
                by,
                float(gw),
                float(gh),
                bx,
                adv,
                u0,
                v0,
                u1,
                v1,
                tw / scale_div,
                -th / scale_div,
                (tw + 20.0) / scale_div,
                -(th + 20.0) / scale_div,
                SDF_SPREAD / scale_div,
                bx / em_div,
                min(1.0, (by + 10.0) / em_div),
                cur_page,
            )
        )
        cx += tw + CELL_MARGIN_X
    if cx > CELL_MARGIN_X or cy > 4:
        flush()

    new_fmta = bytearray(fmta_raw[:0x2CF])
    struct.pack_into("<I", new_fmta, 0x70, cur_page)
    for tb in (ttfs[0], ttfs[1], ko_ttf_bytes):
        new_fmta.extend(struct.pack("<I", len(tb)))
        new_fmta.extend(tb)
    new_fmta.extend(struct.pack("<II", s0_cnt + s1_cnt + len(s2_recs), 3))
    new_fmta.extend(fmta_raw[s0_off:s2_off])
    new_fmta.extend(struct.pack("<I", len(s2_recs)))
    for r in s2_recs:
        new_fmta.extend(r)
    struct.pack_into("<I", temp_raw, 28, cur_page)
    return bytes(temp_raw), bytes(new_pages), bytes(new_fmta), len(s2_recs), cur_page


def build_font_erp(
    stock_erp_path: Path, out_erp_path: Path, font_path: Path | None = None, translations_json: Path | None = None
) -> Dict[str, int]:
    d = stock_erp_path.read_bytes()
    magic, ver, _pad, info_off, info_size, data_off = struct.unpack_from("<4sIQQQQ", d, 0)
    if magic != b"ERPK" or ver != 3:
        raise ValueError(f"Unexpected ERPK header: magic={magic!r} ver={ver}")
    info = bytearray(d[info_off : info_off + info_size])
    dc = zstd.ZstdDecompressor()
    cc = zstd.ZstdCompressor(level=6)

    t_unp = struct.unpack_from("<Q", info, INFO_TEMP_UNPACKED)[0]
    t_pk = struct.unpack_from("<Q", info, INFO_TEMP_PACKED)[0]
    tp_off = struct.unpack_from("<Q", info, INFO_TEMPP_OFFSET)[0]
    tp_unp = struct.unpack_from("<Q", info, INFO_TEMPP_UNPACKED)[0]
    tp_pk = struct.unpack_from("<Q", info, INFO_TEMPP_PACKED)[0]
    fm_off = struct.unpack_from("<Q", info, INFO_FMTA_OFFSET)[0]
    fm_unp = struct.unpack_from("<Q", info, INFO_FMTA_UNPACKED)[0]
    fm_pk = struct.unpack_from("<Q", info, INFO_FMTA_PACKED)[0]

    temp_raw = bytearray(dc.decompress(d[data_off : data_off + t_pk], max_output_size=t_unp + 1024))
    pages_raw = dc.decompress(d[data_off + tp_off : data_off + tp_off + tp_pk], max_output_size=tp_unp + 1024)
    fmta_raw = bytearray(dc.decompress(d[data_off + fm_off : data_off + fm_off + fm_pk], max_output_size=fm_unp + 1024))

    ko_font = font_path or pick_korean_font(None, bold=True)
    nt, np_, nf, glyphs, pages = _rebuild_single_uifont(temp_raw, pages_raw, fmta_raw, ko_font, translations_json)
    tz, pz, fz = cc.compress(nt), cc.compress(np_), cc.compress(nf)

    struct.pack_into("<Q", info, INFO_TEMP_UNPACKED, len(nt))
    struct.pack_into("<Q", info, INFO_TEMP_PACKED, len(tz))
    struct.pack_into("<Q", info, INFO_TEMPP_OFFSET, len(tz))
    struct.pack_into("<Q", info, INFO_TEMPP_UNPACKED, len(np_))
    struct.pack_into("<Q", info, INFO_TEMPP_PACKED, len(pz))
    struct.pack_into("<Q", info, INFO_FMTA_OFFSET, len(tz) + len(pz))
    struct.pack_into("<Q", info, INFO_FMTA_UNPACKED, len(nf))
    struct.pack_into("<Q", info, INFO_FMTA_PACKED, len(fz))

    out_bytes = d[:info_off] + bytes(info) + tz + pz + fz
    out_erp_path.parent.mkdir(parents=True, exist_ok=True)
    out_erp_path.write_bytes(out_bytes)
    return {"hangul_glyphs": glyphs, "total_pages": pages, "output_bytes": len(out_bytes)}


def build_efigs_erp(stock_erp_path: Path, out_erp_path: Path, translations_json: Path | None = None) -> Dict[str, int]:
    d = stock_erp_path.read_bytes()
    magic, ver, _pad, info_off, info_size, data_off = struct.unpack_from("<4sIQQQQ", d, 0)
    if magic != b"ERPK" or ver != 3:
        raise ValueError(f"Unexpected ERPK header: magic={magic!r} ver={ver}")
    info = bytearray(d[info_off : info_off + info_size])
    dc = zstd.ZstdDecompressor()
    cc = zstd.ZstdCompressor(level=6)

    frags = {
        "f0_temp": (0x06A + 4, 0x06A + 12, 0x06A + 25),
        "f0_tempp": (0x08B + 4, 0x08B + 12, 0x08B + 25),
        "f1_temp": (0x117 + 4, 0x117 + 12, 0x117 + 25),
        "f1_tempp": (0x138 + 4, 0x138 + 12, 0x138 + 25),
        "f0_fmta": (0x1C5 + 4, 0x1C5 + 12, 0x1C5 + 25),
        "f1_fmta": (0x24B + 4, 0x24B + 12, 0x24B + 25),
    }

    def df(name: str) -> bytearray:
        o, u, p = frags[name]
        off, unp, pk = struct.unpack_from("<Q", info, o)[0], struct.unpack_from("<Q", info, u)[0], struct.unpack_from("<Q", info, p)[0]
        return bytearray(dc.decompress(d[data_off + off : data_off + off + pk], max_output_size=unp + 1024))

    f0t, f0p, f0f, g0, p0 = _rebuild_single_uifont(df("f0_temp"), bytes(df("f0_tempp")), df("f0_fmta"), pick_korean_font(None, bold=False), translations_json)
    f1t, f1p, f1f, g1, p1 = _rebuild_single_uifont(df("f1_temp"), bytes(df("f1_tempp")), df("f1_fmta"), pick_korean_font(None, bold=True), translations_json)

    dout = bytearray()
    for nm, rw in [("f0_temp", f0t), ("f0_tempp", f0p), ("f1_temp", f1t), ("f1_tempp", f1p), ("f0_fmta", f0f), ("f1_fmta", f1f)]:
        z = cc.compress(rw)
        o, u, p = frags[nm]
        struct.pack_into("<Q", info, o, len(dout))
        struct.pack_into("<Q", info, u, len(rw))
        struct.pack_into("<Q", info, p, len(z))
        dout.extend(z)

    out_bytes = d[:info_off] + bytes(info) + bytes(dout)
    out_erp_path.parent.mkdir(parents=True, exist_ok=True)
    out_erp_path.write_bytes(out_bytes)
    return {"reg_glyphs": g0, "reg_pages": p0, "bold_glyphs": g1, "bold_pages": p1, "output_bytes": len(out_bytes)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["jp", "efigs"], default="jp")
    ap.add_argument("--stock-erp", required=True)
    ap.add_argument("--out-erp", required=True)
    ap.add_argument("--font", default=None)
    ap.add_argument("--translations", default=None)
    args = ap.parse_args()
    trans = Path(args.translations) if args.translations else None
    if args.mode == "jp":
        stats = build_font_erp(Path(args.stock_erp), Path(args.out_erp), Path(args.font) if args.font else None, trans)
    else:
        stats = build_efigs_erp(Path(args.stock_erp), Path(args.out_erp), trans)
    print("Font ERP built OK:", json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
