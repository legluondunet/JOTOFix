#!/usr/bin/env python3
"""Pack the pinned translations.dat into a length-prefixed zlib stream."""
import argparse
from pathlib import Path
import struct
import zlib

MAX_SIZE = 64 * 1024 * 1024


def pack(data):
    if not 0 < len(data) <= MAX_SIZE:
        raise ValueError("Invalid translations resource size")
    compressed = zlib.compress(data, level=9)
    if zlib.decompress(compressed) != data:
        raise ValueError("Translation compression round-trip failed")
    result = struct.pack("<I", len(data)) + compressed
    if len(result) >= len(data):
        raise ValueError("Packing does not reduce the translation resource")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = args.source.read_bytes()
    packed = pack(data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(packed)
    print(f"translations_original_bytes={len(data)} translations_packed_bytes={len(packed)}")


if __name__ == "__main__":
    main()
