#!/usr/bin/env python3
"""Exercise the actual MovieIdx parser on synthetic NE files (no game data)."""
import argparse
import pathlib
import struct
import subprocess
import tempfile

HARNESS = r'''
#include <cstdint>
#include <cstring>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <vector>
using byte = uint8_t;
using uint16 = uint16_t;
using uint32 = uint32_t;
using uint = unsigned int;
static uint16 READ_LE_UINT16(const byte *p) {
    return uint16(p[0]) | (uint16(p[1]) << 8);
}
static uint32 READ_LE_UINT32(const byte *p) {
    return uint32(READ_LE_UINT16(p)) | (uint32(READ_LE_UINT16(p+2)) << 16);
}
namespace Common {
using String = std::string;
template <class T> using Array = std::vector<T>;
}
'''
MAIN = r'''
int main(int argc, char **argv) {
    if (argc != 2) return 2;
    std::ifstream input(argv[1], std::ios::binary);
    if (!input) return 3;
    std::vector<byte> bytes((std::istreambuf_iterator<char>(input)), {});
    Common::Array<MovieIndexEntry> entries(1);
    entries[0].name = "UNCHANGED";
    if (!parseMovieIndex(bytes.data(), bytes.size(), entries)) {
        if (entries.size() != 1 || entries[0].name != "UNCHANGED") return 4;
        std::cout << "rejected\n";
        return 0;
    }
    unsigned maxContainer = 0;
    for (const auto &entry : entries)
        if (entry.container > maxContainer) maxContainer = entry.container;
    std::cout << entries.size() << " " << maxContainer << "\n";
}
'''


def fixture(rows, max_container, ne=0x100, base=0x1000, shift=9, auto_data=2,
            table=0x50, reverse=False):
    """Build a bounded NE data segment and independent relocation list."""
    block = bytearray(table + (rows + 1) * 18 + 8)
    relocations = []
    offsets = []
    for i in range(rows + 1):
        entry = table + i * 18
        name = b"pEND\0" if i == rows else ("pTEST_%04d" % i).encode() + b"\0"
        target = len(block)
        offsets.append(target)
        block.extend(name)
        struct.pack_into("<HHHIIHH", block, entry,
                         0 if i == rows else i % max_container + 1,
                         0xffff, 0,
                         0 if i == rows else i * 100,
                         0 if i == rows else 99,
                         0 if i == rows else i % 2, 0)
        relocations.append(struct.pack("<BBHHH", 3, 0, entry + 2, auto_data, target))
    signature = len(block)
    block.extend(b"%d,%ld,%ld,%d,%d\0")
    block.extend(b"\x00" * 24)
    assert len(block) < 65536
    image = bytearray(base)
    struct.pack_into("<H", image, 0, 0x5a4d)
    struct.pack_into("<I", image, 0x3c, ne)
    struct.pack_into("<H", image, ne, 0x454e)
    for pos, value in [(0x0e, auto_data), (0x1c, auto_data), (0x22, 0x40), (0x32, shift)]:
        struct.pack_into("<H", image, ne + pos, value)
    descriptor = ne + 0x40 + (auto_data - 1) * 8
    struct.pack_into("<HHHH", image, descriptor, base >> shift, len(block), 0x101, len(block))
    image += block
    reloc = len(image)
    # Unrelated relocation should have no effect.
    relocations.append(struct.pack("<BBHHH", 5, 0, 0, 1, 0))
    if reverse:
        relocations.reverse()
    image += struct.pack("<H", len(relocations)) + b"".join(relocations)
    return image, dict(base=base, table=base+table, reloc=reloc,
                       descriptor=descriptor, names=[base+x for x in offsets],
                       signature=base+signature, ne=ne)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_dir", type=pathlib.Path)
    parser.add_argument("--dll", type=pathlib.Path, help="Optional locally owned DLL, never copied")
    args = parser.parse_args()
    source = (args.source_dir / "engines/director/lingo/xlibs/m/movieidxxobj.cpp").read_text()
    start = source.index("struct MovieIndexEntry {")
    end = source.index("static bool loadMovieIndex()", start)
    # Use the production parser itself, not a second implementation.
    implementation = source[start:end].replace("static Common::Array<MovieIndexEntry> movieIndex;", "")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        cpp = tmp / "test.cpp"
        exe = tmp / "test.exe"
        cpp.write_text(HARNESS + implementation + MAIN)
        subprocess.run(["g++", "-std=c++11", "-Wall", "-Wextra", "-Werror",
                        str(cpp), "-o", str(exe)], check=True)
        path = tmp / "test.ne"

        def run(image, expected, label):
            path.write_bytes(image)
            result = subprocess.check_output([str(exe), str(path)], text=True).strip()
            assert result == expected, (label, result, expected)

        for rows, max_id, kwargs in [
            (736, 28, dict(ne=0x250, base=0x2000, table=0x70)),
            (737, 30, dict(ne=0x250, base=0x2000, table=0x70, reverse=True)),
            (5, 5, dict(ne=0x180, base=0x1800, shift=8, auto_data=3, table=0x90)),
        ]:
            image, _ = fixture(rows, max_id, **kwargs)
            run(image, f"{rows} {max_id}", "valid alternate layout")

        good, layout = fixture(5, 5)
        for label, pos, replacement in [
            ("bad DOS signature", 0, b"\0\0"),
            ("out of bounds NE", 0x3c, b"\xff" * 4),
            ("bad segment count", layout["ne"]+0x1c, b"\xff\xff"),
            ("bad segment offset", layout["descriptor"], b"\xff\xff"),
            ("bad data flags", layout["descriptor"]+4, b"\x01\x00"),
            ("relocation count", layout["reloc"], b"\xff\xff"),
            ("duplicate relocation source", layout["reloc"]+2+8+2,
             struct.pack("<H", layout["table"]-layout["base"]+2)),
            ("missing first relocation", layout["reloc"]+2, b"\x05"),
            ("missing middle relocation", layout["reloc"]+2+2*8, b"\x05"),
            ("chain not terminated", layout["table"]+2, b"\0\0"),
            ("invalid name", layout["names"][1]+1, b"!"),
            ("duplicate name", layout["names"][1], b"pTEST_0000\0"),
            ("bad END", layout["names"][-1]+1, b"X"),
            ("invalid END fields", layout["table"]+5*18, b"\x01\0"),
            ("zero container", layout["table"], b"\0\0"),
            ("zero size", layout["table"]+10, b"\0"*4),
            ("offset overflow", layout["table"]+6, b"\xff"*4),
            ("invalid flag", layout["table"]+14, b"\x02\0"),
            ("format signature", layout["signature"], b"!"),
        ]:
            bad = bytearray(good)
            bad[pos:pos+len(replacement)] = replacement
            run(bad, "rejected", label)
        for truncated in (b"", good[:63], good[:layout["reloc"]], good[:-1]):
            run(truncated, "rejected", "truncated")
        print("MovieIdx: 3 valid alternate layouts; 23 malformed layouts rejected; failure atomic")
        if args.dll:
            result = subprocess.check_output([str(exe), str(args.dll.resolve())], text=True).strip()
            if result == "rejected":
                raise SystemExit("Local DLL rejected")
            print("Local DLL: " + result + " (entries, highest container ID)")


if __name__ == "__main__":
    main()
