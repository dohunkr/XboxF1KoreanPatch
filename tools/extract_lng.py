#!/usr/bin/env python3
"""Extract localisation/2025_release/language_*.lng from a local F1 25 installation (read-only)."""
from __future__ import annotations

import argparse
import struct
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MAGIC = b"NeFS"
VERSION_160 = struct.pack("<I", 0x10600)
HEX_BYTES = set(b"0123456789abcdefABCDEF")


def find_nefs_header(exe_path: Path) -> bytes:
    chunk_size = 8 << 20
    overlap = 128
    with exe_path.open("rb") as f:
        base = 0
        carry = b""
        while True:
            buf = f.read(chunk_size)
            if not buf:
                break
            win = carry + buf
            pos = 0
            while True:
                idx = win.find(MAGIC, pos)
                if idx == -1 or idx + 108 > len(win):
                    break
                if win[idx + 104 : idx + 108] == VERSION_160:
                    size = struct.unpack_from("<I", win, idx + 100)[0]
                    key = win[idx + 36 : idx + 100]
                    if 168 <= size <= (64 << 20) and all(c in HEX_BYTES for c in key):
                        f.seek(base - len(carry) + idx)
                        return f.read(size)
                pos = idx + 4
            base += len(buf)
            carry = win[-overlap:]
    raise RuntimeError(f"NeFS 1.6 header not found in {exe_path}")


def extract_lng(game_dir: Path, target_entry: str, out_path: Path) -> None:
    exe_path = game_dir / "F1_25.exe"
    dat_path = game_dir / "game.dat"
    if not exe_path.is_file() or not dat_path.is_file():
        raise FileNotFoundError(f"F1_25.exe or game.dat not found in {game_dir}")

    hdr = find_nefs_header(exe_path)
    key = bytes.fromhex(hdr[36:100].decode("ascii"))
    _volumes, _hash_block, block_shift, _split = struct.unpack_from("<4H", hdr, 128)
    block_size = block_shift << 15
    entry_at, _, shared_at, _, name_at, block_at, volume_at, _ = struct.unpack_from("<8I", hdr, 136)

    raw = [struct.unpack_from("<5I", hdr, p) for p in range(entry_at, shared_at, 20)]
    sh = [struct.unpack_from("<5I", hdr, p) for p in range(shared_at, name_at, 20)]
    names = hdr[name_at:block_at]
    blocks = [struct.unpack_from("<IHH", hdr, p) for p in range(block_at, volume_at, 8)]

    def get_name(off: int) -> str:
        end = names.find(b"\x00", off)
        return names[off:end].decode("utf-8", errors="replace")

    cipher = Cipher(algorithms.AES(key), modes.ECB())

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
        full = "/".join(parts)
        if full.lower() == target_entry.lower():
            start = (hi << 32) | lo
            size = sh[s][3]
            count = (size + block_size - 1) // block_size
            out = bytearray()
            prev = 0
            with dat_path.open("rb") as df:
                df.seek(start)
                for bend, xform, _ in blocks[fb : fb + count]:
                    clen = bend - prev
                    prev = bend
                    chunk = df.read(clen)
                    if xform == 4:
                        dec = cipher.decryptor()
                        chunk = dec.update(chunk) + dec.finalize()
                    elif xform != 0:
                        raise RuntimeError(f"Unsupported block transform: {xform}")
                    want = min(size - len(out), block_size, len(chunk))
                    out.extend(chunk[:want])
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(out)
            print(f"Extracted {full} ({len(out):,} bytes) -> {out_path}")
            return

    raise FileNotFoundError(f"Entry not found in game.dat: {target_entry}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--game-dir", required=True)
    ap.add_argument("--entry", default="localisation/2025_release/language_eng.lng")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    extract_lng(Path(args.game_dir), args.entry, Path(args.out))
