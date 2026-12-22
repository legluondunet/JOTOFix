#!/usr/bin/env python3
"""Exercise the actual packaged launcher with a synthetic Director bitmap.

The fixture is generated entirely in this script; it contains no game assets.
"""
import hashlib
import pathlib
import shutil
import struct
import subprocess
import sys
import zlib


def be(*values):
    return struct.pack(">" + "I" * len(values), *values)


def cast(kind, name, props=b""):
    info = be(20, 0, 0, 0, 0) + struct.pack(">H", 2)
    info += be(0, 0, len(name) + 1) + bytes([len(name)]) + name
    body = bytes([kind]) if kind == 4 else bytes([kind, 0]) + props
    return struct.pack(">HI", len(body), len(info)) + body + info


def fixture():
    keys = struct.pack(">HHII", 12, 12, 2, 2)
    keys += be(6, 4) + b"CLUT" + be(7, 5) + b"BITD"
    cfg = bytearray(80)
    struct.pack_into(">H", cfg, 12, 999)
    props = bytearray(26)
    struct.pack_into(">Hhhhh", props, 0, 640, 0, 0, 320, 640)
    props[23] = 8
    struct.pack_into(">H", props, 24, 999)
    palette = bytearray(1536)
    palette[6:12:2] = bytes([100, 50, 25])
    pixels = bytearray(640 * 320)
    for y in range(1, 31):
        for x in range(2, 22):
            pixels[(45+y)*640 + 412+x] = 1
    pixels[47*640 + 416] = 0
    resources = [
        (b"KEY*", keys), (b"VWCF", cfg), (b"CAS*", be(4, 5)),
        (b"CASt", cast(4, b"About Palette")),
        (b"CASt", cast(1, b"About BOX", props)),
        (b"CLUT", palette), (b"BITD", pixels),
    ]
    out = bytearray(b"RIFX" + be(0) + b"MV93imap" + be(24, 1, 44))
    out += bytes(44-len(out)) + b"mmap" + be(184)
    start = len(out)
    out += struct.pack(">HHII", 24, 20, 8, 8)
    out += bytes(184-12)
    for i, (tag, data) in enumerate(resources, 1):
        p = start + 24 + i*20
        out[p:p+12] = tag + be(len(data), len(out))
        out += tag + be(len(data)) + data
    out[4:8] = be(len(out)-8)
    return bytes(out)


def check_png(path, rgba):
    data = path.read_bytes()
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    pos = 8
    idat = bytearray()
    while pos < len(data):
        size = struct.unpack_from(">I", data, pos)[0]
        tag = data[pos+4:pos+8]
        payload = data[pos+8:pos+8+size]
        crc = struct.unpack_from(">I", data, pos+8+size)[0]
        assert zlib.crc32(tag+payload) == crc
        if tag == b"IHDR":
            assert payload == be(80, 80) + bytes([8, 6, 0, 0, 0])
        if tag == b"IDAT":
            idat += payload
        if tag == b"IEND":
            break
        pos += size+12
    raw = zlib.decompress(idat)
    assert len(raw) == 80*321
    assert all(raw[y*321] == 0 for y in range(80))
    assert b"".join(raw[y*321+1:(y+1)*321] for y in range(80)) == rgba


def check_ico(path):
    data = path.read_bytes()
    assert struct.unpack_from("<3H", data) == (0, 1, 7)
    for i, size in enumerate((16, 24, 32, 48, 64, 128, 256)):
        w, h, _, _, planes, depth, length, offset = struct.unpack_from("<4B2H2I", data, 6+i*16)
        assert (w or 256, h or 256, planes, depth) == (size, size, 1, 32)
        assert struct.unpack_from("<IIIHH", data, offset) == (40, size, size*2, 1, 32)
        assert length == 40 + size*size*4 + ((size+31)//32)*4*size
        assert offset+length <= len(data)


def main():
    source = pathlib.Path(sys.argv[1]).resolve()
    root = pathlib.Path(sys.argv[2]).resolve()
    root.mkdir(parents=True, exist_ok=False)
    player = root / source.name
    shutil.copyfile(source, player)
    player.chmod(source.stat().st_mode)
    (root/"game/cipher").mkdir(parents=True)
    (root/"game/cipher/shared.dxr").write_bytes(fixture())
    before = hashlib.sha256(player.read_bytes()).digest()
    subprocess.run([str(player), "--extract-icon"], cwd=root, check=True)
    state = root/"state"
    rgba = (state/"oracle-icon.rgba").read_bytes()
    assert len(rgba) == 80*80*4
    def pixel(x, y):
        p = ((y+19)*80+x+3)*4
        return rgba[p:p+4]
    assert pixel(2, 1) == bytes([100,50,25,255])
    assert pixel(4, 2) == bytes([0,0,0,255])
    assert pixel(0, 1) == bytes(4)
    check_png(state/"JOTOFix.png", rgba)
    check_ico(state/"JOTOFix.ico")
    subprocess.run([str(player), "--extract-icon"], cwd=root, check=True)
    if sys.platform == "win32":
        subprocess.run([str(player), "--personalize-icon"], cwd=root, check=True)
        personalized = root/"JOTOFix-Oracle.exe"
        assert personalized.is_file()
        icon_before = hashlib.sha256(personalized.read_bytes()).digest()
        assert subprocess.run([str(player), "--personalize-icon"], cwd=root).returncode != 0
        assert hashlib.sha256(personalized.read_bytes()).digest() == icon_before
        subprocess.run([str(personalized), "--version"], cwd=root, check=True)
    assert hashlib.sha256(player.read_bytes()).digest() == before
    print("Oracle icon integration test passed (synthetic assets only).")


if __name__ == "__main__":
    main()
