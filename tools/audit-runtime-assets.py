#!/usr/bin/env python3
"""Measure lossless resource packing without compiling or publishing JOTOFix."""
import argparse
import io
import lzma
from pathlib import Path
import re
import urllib.request
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
ASSETS = (
    "dists/engine-data/classicmacfonts.dat",
    "dists/engine-data/macgui.dat",
    "dists/engine-data/fonts.dat",
    "gui/themes/translations.dat",
    "gui/themes/gui-icons.dat",
    "gui/themes/scummremastered.zip",
)


def pinned_raw_base():
    lock = dict(line.split("=", 1) for line in
                (ROOT / "engine/source.lock").read_text().splitlines() if "=" in line)
    match = re.fullmatch(r"https://github\.com/([\w.-]+/[\w.-]+)\.git", lock["repository"])
    if not match or not re.fullmatch(r"[0-9a-f]{40}", lock["commit"]):
        raise ValueError("Invalid pinned GitHub source")
    return f"https://raw.githubusercontent.com/{match[1]}/{lock['commit']}/"


def audit(read):
    totals = [0, 0, 0]
    print(f"{'resource':24} {'original':>12} {'zlib':>12} {'xz':>12} {'ZIP':>5}")
    for path in ASSETS:
        data = read(path)
        if not data:
            raise ValueError(f"Empty resource: {path}")
        deflated = zlib.compress(data, level=9)
        xz = lzma.compress(data, preset=6)
        if zlib.decompress(deflated) != data or lzma.decompress(xz) != data:
            raise ValueError(f"Round-trip failed: {path}")
        # A future packer should keep original bytes whenever packing is larger.
        sizes = (len(data), min(len(data), len(deflated)), min(len(data), len(xz)))
        totals = [a + b for a, b in zip(totals, sizes)]
        is_zip = zipfile.is_zipfile(io.BytesIO(data))
        print(f"{Path(path).name:24} {sizes[0]:12,d} {sizes[1]:12,d} {sizes[2]:12,d} {str(is_zip):>5}")
    print(f"{'TOTAL (bytes)':24} {totals[0]:12,d} {totals[1]:12,d} {totals[2]:12,d}")
    for name, size in zip(("zlib", "xz"), totals[1:]):
        saved = totals[0] - size
        print(f"{name}: potential saving {saved:,} bytes ({100 * saved / totals[0]:.1f}%)")
    print("Payload sizes only; decoder and metadata overhead excluded.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--source", type=Path, default=ROOT / "build/director-source")
    mode.add_argument("--fetch", action="store_true", help="Read only six files from the pinned upstream revision")
    args = parser.parse_args()
    if args.fetch:
        base = pinned_raw_base()
        def read(path):
            with urllib.request.urlopen(base + path, timeout=60) as response:
                return response.read()
    else:
        def read(path):
            return (args.source / path).read_bytes()
    audit(read)


if __name__ == "__main__":
    main()
