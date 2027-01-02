#!/usr/bin/env python3
"""Read-only media and detector-signature inventory from a JOTOFix --inspect-iso report.

Reports structural metadata only: no media is extracted, decoded, or executed.
"""
import argparse
import collections
import hashlib
import io
import os
import struct
import unittest
from pathlib import Path

SIGNATURE_PATHS = {"jewels.exe", "cipher/navload.dxr", "joto/intro.dxr"}
MAX_ATOMS = 4096


class Extent:
    def __init__(self, stream, offset, size, image_size):
        if offset < 0 or size < 0 or offset + size > image_size:
            raise ValueError(f"extent outside image: offset={offset}, size={size}")
        self.stream, self.offset, self.size = stream, offset, size

    def read_at(self, position, count):
        if position < 0 or count < 0 or position + count > self.size:
            raise ValueError("read outside extent")
        self.stream.seek(self.offset + position)
        data = self.stream.read(count)
        if len(data) != count:
            raise ValueError("short read")
        return data


def resource_type(extent):
    if extent.size < 16:
        return None
    data_offset, map_offset, data_len, map_len = struct.unpack(">4I", extent.read_at(0, 16))
    if data_offset in (0x00051600, 0x00051607):
        return "AppleSingle/AppleDouble-candidate"
    if (data_offset >= 16 and map_offset >= 16 and map_len >= 28
            and data_offset + data_len <= extent.size
            and map_offset + map_len <= extent.size
            and (data_offset + data_len <= map_offset or map_offset + map_len <= data_offset)):
        return "Mac-resource-fork-candidate"
    return None


def mov_atoms(extent):
    """Traverse top-level QuickTime atom headers, never reading payload bytes."""
    types = collections.Counter()
    pos = 0
    count = 0
    while pos < extent.size:
        if extent.size - pos < 8 or count >= MAX_ATOMS:
            return None
        size, kind = struct.unpack(">I4s", extent.read_at(pos, 8))
        if not all(32 <= c <= 126 for c in kind):
            return None
        header = 8
        if size == 1:
            if extent.size - pos < 16:
                return None
            size = struct.unpack(">Q", extent.read_at(pos + 8, 8))[0]
            header = 16
        elif size == 0:
            size = extent.size - pos
        if size < header or size > extent.size - pos:
            return None
        types[kind.decode("ascii")] += 1
        pos += size
        count += 1
    return types


def describe(extent, path):
    if path.lower().endswith(".mov"):
        atoms = mov_atoms(extent)
        if atoms:
            detail = ",".join(f"{key}:{value}" for key, value in atoms.items())
            if "moov" in atoms and "mdat" in atoms:
                return "MOV-moov+mdat", detail
            if "moov" in atoms:
                return "MOV-moov-only", detail
            if "mdat" in atoms:
                return "MOV-mdat-only", detail
            return "MOV-other-atoms", detail
    elif path.lower().endswith((".aif", ".aiff", ".aifc")):
        if extent.size >= 12:
            header = extent.read_at(0, 12)
            if header[:4] == b"FORM" and header[8:12] in (b"AIFF", b"AIFC"):
                size = struct.unpack(">I", header[4:8])[0] + 8
                if 12 <= size <= extent.size:
                    return header[8:12].decode("ascii"), f"form-bytes={size}"
    return resource_type(extent) or "unclassified", "-"


def audit(image, inventory, out):
    image_size = os.stat(image).st_size
    rows = []
    with open(inventory, encoding="utf-8") as file:
        for line in file:
            parts = line.rstrip("\r\n").split("\t")
            if len(parts) == 3 and parts[0].isdigit() and parts[2].isdigit():
                rows.append((parts[1], int(parts[0]), int(parts[2])))
    if not rows:
        raise ValueError("no inventory rows; generate a complete --inspect-iso report first")
    counts = collections.Counter()
    groups = collections.defaultdict(list)
    print(f"image={Path(image).name} bytes={image_size} inventory_entries={len(rows)}", file=out)
    with open(image, "rb") as stream:
        for path, size, offset in rows:
            extent = Extent(stream, offset, size, image_size)
            key = path.lower()
            if key in SIGNATURE_PATHS:
                count = min(5000, size)
                head = hashlib.md5(extent.read_at(0, count)).hexdigest()
                tail = hashlib.md5(extent.read_at(size - count, count)).hexdigest()
                print(f"SIGNATURE\t{path}\t{size}\t{offset}\thead5000={head}\ttail5000={tail}", file=out)
            if key == "version.txt" and size <= 512:
                data = extent.read_at(0, size)
                if data and all(32 <= b < 127 or b in (9,10,13) for b in data):
                    print(f"VERSION\t{path}\t{size}\t{data.decode('ascii').strip()!r}", file=out)
            if key.endswith((".mov", ".aif", ".aiff", ".aifc")):
                kind, detail = describe(extent, path)
                counts[kind] += 1
                groups[key].append((kind, size, offset))
                print(f"MEDIA\t{kind}\t{size}\t{path}\t{offset}\t{detail}", file=out)
    for path, candidates in sorted(groups.items()):
        recognized = [candidate for candidate in candidates if candidate[0] in ("MOV-moov+mdat", "AIFF", "AIFC")]
        if len(recognized) != 1:
            print(f"REVIEW\t{path}\t{candidates!r}", file=out)
    print(f"media_paths={len(groups)} media_records={sum(counts.values())}", file=out)
    for kind, count in sorted(counts.items()):
        print(f"{kind}={count}", file=out)
    print("Structural metadata only; no playback, codec, self-contained-reference or asset validity guarantee.", file=out)


class Tests(unittest.TestCase):
    def extent(self, data):
        return Extent(io.BytesIO(data), 0, len(data), len(data))

    def test_mov(self):
        atom = lambda kind, payload: struct.pack(">I4s", 8+len(payload), kind) + payload
        self.assertEqual(describe(self.extent(atom(b"moov", b"x")+atom(b"mdat", b"xx")), "a.mov")[0], "MOV-moov+mdat")
        self.assertEqual(describe(self.extent(atom(b"mdat", b"xx")), "a.mov")[0], "MOV-mdat-only")
        self.assertIsNone(mov_atoms(self.extent(struct.pack(">I4s", 100, b"mdat"))))
        self.assertEqual(mov_atoms(self.extent(struct.pack(">I4sQ",1,b"moov",16))), {"moov":1})
        self.assertEqual(mov_atoms(self.extent(struct.pack(">I4s",0,b"mdat")+b"x")), {"mdat":1})

    def test_aiff_and_resource(self):
        self.assertEqual(describe(self.extent(b"FORM"+struct.pack(">I",4)+b"AIFF"), "a.aif")[0], "AIFF")
        fork = struct.pack(">4I",16,20,4,28)+b"\x00"*32
        self.assertEqual(describe(self.extent(fork), "a.mov")[0], "Mac-resource-fork-candidate")

    def test_bounds(self):
        with self.assertRaises(ValueError):
            Extent(io.BytesIO(b""), 5, 1, 5)
        with self.assertRaises(ValueError):
            self.extent(b"abc").read_at(2, 2)


if __name__ == "__main__":
    import sys
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", nargs="?")
    p.add_argument("inventory", nargs="?")
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args()
    if args.self_test:
        unittest.main(argv=[sys.argv[0]])
    elif args.image and args.inventory:
        audit(args.image, args.inventory, sys.stdout)
    else:
        p.error("provide IMAGE and INVENTORY, or --self-test")
