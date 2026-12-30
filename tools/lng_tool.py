#!/usr/bin/env python3
"""Parse, inspect, rebuild, and verify Codemasters EGO LNGT (.lng) localization files."""
from __future__ import annotations

import hashlib
import json
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

LNGT_MAGIC = b"LNGT"
DEFAULT_SEED = 5381
DEFAULT_MULT = 33


def djb2_hash(key: bytes, seed: int = DEFAULT_SEED, mult: int = DEFAULT_MULT) -> int:
    h = seed & 0xFFFFFFFF
    for b in key:
        sb = b - 256 if b >= 128 else b
        h = (h * mult + sb) & 0xFFFFFFFF
    return h


def _cstr(blob: bytes, off: int) -> str:
    end = blob.find(b"\x00", off)
    if end == -1:
        raise ValueError(f"Unterminated string at offset {off}")
    return blob[off:end].decode("utf-8", errors="surrogateescape")


@dataclass
class LngFile:
    entries: List[Tuple[str, str]]
    buckets: int
    seed: int = DEFAULT_SEED
    mult: int = DEFAULT_MULT

    @classmethod
    def parse(cls, data: bytes) -> "LngFile":
        if not data.startswith(LNGT_MAGIC):
            raise ValueError("Invalid magic: expected LNGT")
        total_size = struct.unpack_from(">I", data, 4)[0]
        pos = 8

        def read_chunk(expected_tag: bytes) -> bytes:
            nonlocal pos
            tag = data[pos : pos + 4]
            if tag != expected_tag:
                raise ValueError(f"Expected chunk {expected_tag!r} at {pos:#x}, got {tag!r}")
            sz = struct.unpack_from(">I", data, pos + 4)[0]
            pos += 8
            body = data[pos : pos + sz]
            pos += sz
            return body

        hshs = read_chunk(b"HSHS")
        buckets, seed, mult = struct.unpack_from(">III", hshs, 0)

        hsht = read_chunk(b"HSHT")
        if len(hsht) != buckets * 8:
            raise ValueError(f"HSHT length mismatch: {len(hsht)} != {buckets * 8}")

        tag = data[pos : pos + 4]
        if tag != b"SIDA":
            raise ValueError(f"Expected SIDA at {pos:#x}, got {tag!r}")
        sida_sz, count = struct.unpack_from(">II", data, pos + 4)
        pos += 12
        if count * 8 != sida_sz:
            raise ValueError(f"SIDA size mismatch: {sida_sz} != {count * 8}")
        sida = [struct.unpack_from(">II", data, pos + i * 8) for i in range(count)]
        pos += sida_sz

        sidb = read_chunk(b"SIDB")
        lngb = read_chunk(b"LNGB")
        if pos != len(data):
            raise ValueError(f"Trailing bytes: parsed {pos} of {len(data)}")
        if total_size != len(data):
            # Warn via strict check only when needed
            pass

        entries = [(_cstr(sidb, k_off), _cstr(lngb, v_off)) for k_off, v_off in sida]
        return cls(entries=entries, buckets=buckets, seed=seed, mult=mult)

    def build(self, buckets: int | None = None) -> bytes:
        n_buckets = buckets if buckets is not None else max(1, (len(self.entries) + 1) // 2)
        if self.buckets and buckets is None:
            n_buckets = self.buckets

        # Deduplicate strings in SIDB and LNGB while preserving exact UTF-8 bytes
        key_offsets: Dict[bytes, int] = {}
        sidb = bytearray()
        val_offsets: Dict[bytes, int] = {}
        lngb = bytearray()

        def intern(pool: bytearray, table: Dict[bytes, int], raw: bytes) -> int:
            off = table.get(raw)
            if off is not None:
                return off
            off = len(pool)
            pool.extend(raw)
            pool.append(0)
            table[raw] = off
            return off

        bucket_lists: List[List[Tuple[int, int, int]]] = [[] for _ in range(n_buckets)]
        for k, v in self.entries:
            kb = k.encode("utf-8", errors="surrogateescape")
            vb = v.encode("utf-8", errors="surrogateescape")
            h = djb2_hash(kb, self.seed, self.mult)
            b = h % n_buckets
            k_off = intern(sidb, key_offsets, kb)
            v_off = intern(lngb, val_offsets, vb)
            bucket_lists[b].append((h, k_off, v_off))

        hsht = bytearray()
        sida = bytearray()
        cursor = 0
        for blist in bucket_lists:
            hsht.extend(struct.pack(">II", cursor, len(blist)))
            for _h, k_off, v_off in blist:
                sida.extend(struct.pack(">II", k_off, v_off))
            cursor += len(blist)

        count = len(self.entries)
        hshs = struct.pack(">III", n_buckets, self.seed, self.mult)

        body = bytearray()
        body.extend(b"HSHS")
        body.extend(struct.pack(">I", len(hshs)))
        body.extend(hshs)

        body.extend(b"HSHT")
        body.extend(struct.pack(">I", len(hsht)))
        body.extend(hsht)

        body.extend(b"SIDA")
        body.extend(struct.pack(">II", len(sida), count))
        body.extend(sida)

        body.extend(b"SIDB")
        body.extend(struct.pack(">I", len(sidb)))
        body.extend(sidb)

        body.extend(b"LNGB")
        body.extend(struct.pack(">I", len(lngb)))
        body.extend(lngb)

        total = 8 + len(body)
        return LNGT_MAGIC + struct.pack(">I", total) + bytes(body)

    def lookup(self, key: str) -> str | None:
        raw = self.build()
        return lookup_in_lng(raw, key)


def lookup_in_lng(data: bytes, key: str) -> str | None:
    pos = 8
    assert data[pos : pos + 4] == b"HSHS"
    buckets, seed, mult = struct.unpack_from(">III", data, pos + 8)
    pos += 8 + 12
    assert data[pos : pos + 4] == b"HSHT"
    hsht_off = pos + 8
    hsht_sz = struct.unpack_from(">I", data, pos + 4)[0]
    pos += 8 + hsht_sz
    assert data[pos : pos + 4] == b"SIDA"
    sida_sz, _count = struct.unpack_from(">II", data, pos + 4)
    sida_off = pos + 12
    pos += 12 + sida_sz
    assert data[pos : pos + 4] == b"SIDB"
    sidb_sz = struct.unpack_from(">I", data, pos + 4)[0]
    sidb = data[pos + 8 : pos + 8 + sidb_sz]
    pos += 8 + sidb_sz
    assert data[pos : pos + 4] == b"LNGB"
    lngb_sz = struct.unpack_from(">I", data, pos + 4)[0]
    lngb = data[pos + 8 : pos + 8 + lngb_sz]

    kb = key.encode("utf-8")
    b = djb2_hash(kb, seed, mult) % buckets
    first, count = struct.unpack_from(">II", data, hsht_off + b * 8)
    for i in range(first, first + count):
        k_off, v_off = struct.unpack_from(">II", data, sida_off + i * 8)
        if _cstr(sidb, k_off) == key:
            return _cstr(lngb, v_off)
    return None


def verify_all_lookups(data: bytes, expected: Dict[str, str]) -> Tuple[int, List[str]]:
    pos = 8
    buckets, seed, mult = struct.unpack_from(">III", data, pos + 8)
    pos += 20
    hsht_sz = struct.unpack_from(">I", data, pos + 4)[0]
    hsht_off = pos + 8
    pos += 8 + hsht_sz
    sida_sz, count = struct.unpack_from(">II", data, pos + 4)
    sida_off = pos + 12
    pos += 12 + sida_sz
    sidb_sz = struct.unpack_from(">I", data, pos + 4)[0]
    sidb = data[pos + 8 : pos + 8 + sidb_sz]
    pos += 8 + sidb_sz
    lngb_sz = struct.unpack_from(">I", data, pos + 4)[0]
    lngb = data[pos + 8 : pos + 8 + lngb_sz]

    checked = 0
    errors: List[str] = []
    for k, exp_v in expected.items():
        b = djb2_hash(k.encode("utf-8"), seed, mult) % buckets
        first, n = struct.unpack_from(">II", data, hsht_off + b * 8)
        found = None
        for i in range(first, first + n):
            k_off, v_off = struct.unpack_from(">II", data, sida_off + i * 8)
            if _cstr(sidb, k_off) == k:
                found = _cstr(lngb, v_off)
                break
        if found != exp_v:
            errors.append(f"{k}: got {found!r} != expected {exp_v!r}")
            if len(errors) >= 10:
                break
        checked += 1
    return checked, errors


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["roundtrip", "dump", "apply"])
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", dest="out")
    ap.add_argument("--map", dest="map_json")
    args = ap.parse_args()

    src = Path(args.inp).read_bytes()
    lng = LngFile.parse(src)
    if args.cmd == "roundtrip":
        rebuilt = lng.build()
        exp = dict(lng.entries)
        checked, errs = verify_all_lookups(rebuilt, exp)
        print(f"entries={len(lng.entries)} orig={len(src)} rebuilt={len(rebuilt)} checked={checked} errs={len(errs)}")
        if errs:
            print("ERRORS:", errs)
            raise SystemExit(1)
        print("ROUNDTRIP OK!")
    elif args.cmd == "dump":
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(lng.entries, ensure_ascii=False, indent=0), encoding="utf-8")
        print(f"Dumped {len(lng.entries)} entries to {out}")
    elif args.cmd == "apply":
        mapping: Dict[str, str] = json.loads(Path(args.map_json).read_text(encoding="utf-8"))
        new_entries = [(k, mapping.get(v, mapping.get(k, v))) for k, v in lng.entries]
        rebuilt = LngFile(entries=new_entries, buckets=lng.buckets, seed=lng.seed, mult=lng.mult).build()
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(rebuilt)
        checked, errs = verify_all_lookups(rebuilt, dict(new_entries))
        if errs:
            print("VERIFY ERRORS:", errs)
            raise SystemExit(1)
        print(f"Wrote {out} ({len(rebuilt)} bytes), verified {checked} entries OK")
