#!/usr/bin/env python3
"""Use the icon from the user's installed Win16 JEWELS.EXE, without running it.

On Windows, optionally insert that icon into a NEW copy of JOTOFix.exe.
No game assets are distributed by this tool. Python 3 standard library only.
"""
import argparse
import ctypes
import os
from pathlib import Path
import shutil
import struct
import sys


def take(data, offset, length):
    if offset < 0 or length < 0 or offset + length > len(data):
        raise ValueError("truncated executable resource")
    return data[offset:offset + length]


def u16(data, offset):
    return struct.unpack("<H", take(data, offset, 2))[0]


def u32(data, offset):
    return struct.unpack("<I", take(data, offset, 4))[0]


def ne_icons(data):
    """Return numeric icon and icon group resource dictionaries."""
    if take(data, 0, 2) != b"MZ":
        raise ValueError("not an MZ executable")
    ne = u32(data, 60)
    if take(data, ne, 2) != b"NE":
        raise ValueError("expected the original Win16 NE JEWELS.EXE")
    start = ne + u16(data, ne + 0x24)
    end = ne + u16(data, ne + 0x26)
    if end <= start or end > len(data):
        raise ValueError("invalid NE resource table")
    table = take(data, start, end - start)
    shift = u16(table, 0)
    if shift > 16:
        raise ValueError("unsupported NE resource alignment")
    result = {3: {}, 14: {}}
    pos = 2
    while True:
        kind = u16(table, pos)
        if kind == 0:
            break
        count = u16(table, pos + 2)
        take(table, pos, 8 + count * 12)
        pos += 8
        for _ in range(count):
            sector, length, _, ident, _, _ = struct.unpack(
                "<6H", take(table, pos, 12))
            pos += 12
            if kind not in (0x8003, 0x800e) or not ident & 0x8000:
                continue
            resources = result[kind & 0x7fff]
            ident &= 0x7fff
            if ident in resources:
                raise ValueError("duplicate NE icon resource ID")
            size = length << shift
            if size > 4 * 1024 * 1024:
                raise ValueError("oversized icon resource")
            resources[ident] = take(data, sector << shift, size)
    return result[3], result[14]


def icon_entry(raw):
    """Validate a classic DIB icon and keep its existing pixel data unchanged."""
    header = u32(raw, 0)
    if header == 12:
        width, twice_height, planes, depth = struct.unpack(
            "<4H", take(raw, 4, 8))
        palette_stride, colors = 3, 0
    elif header in (40, 108, 124) and header <= len(raw):
        width, twice_height, planes, depth, compression = struct.unpack(
            "<IIHHI", take(raw, 4, 16))
        if compression != 0:
            raise ValueError("unsupported compressed icon")
        palette_stride, colors = 4, u32(raw, 32)
    else:
        raise ValueError("unsupported icon DIB header")
    if not (1 <= width <= 256 and 2 <= twice_height <= 512 and
            twice_height % 2 == 0 and planes == 1 and
            depth in (1, 4, 8, 24, 32)):
        raise ValueError("invalid icon dimensions or format")
    height = twice_height // 2
    if depth <= 8:
        colors = colors or (1 << depth)
        if colors > 1 << depth:
            raise ValueError("invalid icon palette")
    elif colors > 256:
        raise ValueError("invalid icon palette")
    xor_pitch = ((width * depth + 31) // 32) * 4
    and_pitch = ((width + 31) // 32) * 4
    size = header + colors * palette_stride + (xor_pitch + and_pitch) * height
    data = take(raw, 0, size)
    metadata = struct.pack("<BBBBHH", width % 256, height % 256,
                           colors % 256 if depth <= 8 else 0, 0,
                           planes, depth)
    return metadata, data


def select_icons(exe):
    icons, groups = ne_icons(exe)
    # Match the window icon loader: prefer the first valid application group.
    for group_id, group in groups.items():
        try:
            zero, kind, count = struct.unpack("<3H", take(group, 0, 6))
            if (zero, kind) != (0, 1) or not 1 <= count <= 256:
                continue
            take(group, 6, count * 14)
            entries = []
            seen = set()
            for index in range(count):
                icon_id = u16(group, 6 + index * 14 + 12)
                if icon_id in seen or icon_id not in icons:
                    continue
                try:
                    entries.append(icon_entry(icons[icon_id]))
                except ValueError:
                    continue
                seen.add(icon_id)
            if entries:
                return entries, f"group {group_id}"
        except ValueError:
            continue
    candidates = []
    for icon_id, raw in icons.items():
        try:
            entry = icon_entry(raw)
        except ValueError:
            continue
        w, h = entry[0][:2]
        candidates.append(((w or 256) * (h or 256), icon_id, entry))
    if not candidates:
        raise ValueError("no valid original icon found")
    _, ident, entry = max(candidates, key=lambda x: x[0])
    return [entry], f"resource {ident}"


def ico_bytes(entries):
    directory = bytearray(struct.pack("<3H", 0, 1, len(entries)))
    images = bytearray()
    offset = 6 + len(entries) * 16
    for metadata, raw in entries:
        directory += metadata + struct.pack("<II", len(raw), offset)
        images += raw
        offset += len(raw)
    return bytes(directory + images)


def group_bytes(entries):
    return struct.pack("<3H", 0, 1, len(entries)) + b"".join(
        metadata + struct.pack("<IH", len(raw), 20000 + i)
        for i, (metadata, raw) in enumerate(entries))


def change_pe_icon(path, entries):
    if os.name != "nt":
        raise OSError("PE resource personalization requires Windows")
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    begin = kernel.BeginUpdateResourceW
    begin.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    begin.restype = wintypes.HANDLE
    update = kernel.UpdateResourceW
    update.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                       wintypes.WORD, ctypes.c_void_p, wintypes.DWORD]
    update.restype = wintypes.BOOL
    end = kernel.EndUpdateResourceW
    end.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    end.restype = wintypes.BOOL
    handle = begin(str(path.resolve()), False)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    def put(kind, ident, raw):
        buffer = ctypes.create_string_buffer(raw)
        if not update(handle, kind, ident, 0x0409, buffer, len(raw)):
            raise ctypes.WinError(ctypes.get_last_error())
    try:
        for index, (_, raw) in enumerate(entries):
            put(3, 20000 + index, raw)
        put(14, 1001, group_bytes(entries))
    except BaseException:
        end(handle, True)  # discard incomplete resource edits
        raise
    if not end(handle, False):
        raise ctypes.WinError(ctypes.get_last_error())


def personalize(source, output, entries):
    if os.name != "nt":
        raise OSError("PE resource personalization requires Windows")
    with source.open("rb") as src:
        prefix = src.read(64)
        if len(prefix) != 64 or prefix[:2] != b"MZ":
            raise ValueError("expected a JOTOFix Windows PE executable")
        src.seek(u32(prefix, 60))
        if src.read(4) != b"PE\0\0":
            raise ValueError("expected a JOTOFix Windows PE executable")
        src.seek(0)
        # Exclusive create, never overwrite the existing player.
        with output.open("xb") as dst:
            try:
                shutil.copyfileobj(src, dst)
            except BaseException:
                dst.close()
                output.unlink()
                raise
    try:
        change_pe_icon(output, entries)
    except BaseException:
        output.unlink()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-exe", type=Path, default=Path("game/jewels.exe"))
    parser.add_argument("--ico", type=Path, help="export the original ICO")
    parser.add_argument("--player", type=Path, help="Windows JOTOFix.exe to copy")
    parser.add_argument("--output", type=Path, help="new personalized EXE path")
    args = parser.parse_args()
    if bool(args.player) != bool(args.output) or not (args.ico or args.player):
        parser.error("specify --ico PATH and/or --player PATH --output PATH")
    if args.player and args.player.resolve().parent != args.output.resolve().parent:
        parser.error("the personalized EXE must be beside the original player")
    if args.player and os.name != "nt":
        parser.error("EXE personalization requires Windows; ICO export works everywhere")
    entries, resource = select_icons(args.game_exe.read_bytes())
    if args.ico:
        with args.ico.open("xb") as file:
            file.write(ico_bytes(entries))
        print(f"Exported {args.ico}")
    if args.player:
        personalize(args.player, args.output, entries)
        print(f"Created {args.output}; original player left unchanged")
    print(f"Icon source: {args.game_exe}, {resource}, {len(entries)} image(s)")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        print(f"JOTOFix icon: {error}", file=sys.stderr)
        sys.exit(1)
