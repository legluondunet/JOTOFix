import importlib.util
from pathlib import Path
import struct
import unittest

spec = importlib.util.spec_from_file_location(
    "icon_tool", Path(__file__).with_name("personalize-windows-icon.py"))
icon_tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(icon_tool)


def fixture(with_group=True):
    """Synthetic NE with a 2x2, 1-bit icon; no original game pixels."""
    data = bytearray(512)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 60, 64)
    data[64:66] = b"NE"
    raw = struct.pack("<I4H", 12, 2, 4, 1, 1) + bytes(6 + 8 + 8)
    group = struct.pack("<3HBBBBHHIH", 0, 1, 1, 2, 2, 2, 0,
                        1, 1, len(raw), 1)
    table = struct.pack("<H", 0)
    table += struct.pack("<HHI6H", 0x8003, 1, 0, 256, len(raw),
                         0, 0x8001, 0, 0)
    if with_group:
        table += struct.pack("<HHI6H", 0x800e, 1, 0, 384, len(group),
                             0, 0x8001, 0, 0)
    table += struct.pack("<H", 0)
    struct.pack_into("<HH", data, 64 + 0x24, 64, 64 + len(table))
    data[128:128 + len(table)] = table
    data[256:256 + len(raw)] = raw
    data[384:384 + len(group)] = group
    return bytes(data), raw


class IconTests(unittest.TestCase):
    def test_group_export_preserves_original_dib_bytes(self):
        ne, raw = fixture()
        entries, source = icon_tool.select_icons(ne)
        self.assertEqual(source, "group 1")
        self.assertEqual(entries[0][1], raw)
        exported = icon_tool.ico_bytes(entries)
        self.assertEqual(struct.unpack_from("<3H", exported), (0, 1, 1))
        size, offset = struct.unpack_from("<II", exported, 14)
        self.assertEqual(exported[offset:offset + size], raw)
        self.assertEqual(struct.unpack_from("<H", icon_tool.group_bytes(entries), 18)[0], 20000)

    def test_fallback_to_numeric_icon(self):
        entries, source = icon_tool.select_icons(fixture(False)[0])
        self.assertEqual(source, "resource 1")
        self.assertEqual(len(entries), 1)

    def test_invalid_input_rejected(self):
        ne, _ = fixture()
        for invalid in (b"not an executable", ne[:130], ne[:270]):
            with self.subTest(data=len(invalid)), self.assertRaises(ValueError):
                icon_tool.select_icons(invalid)

    def test_invalid_dimensions_rejected(self):
        _, raw = fixture()
        invalid = bytearray(raw)
        struct.pack_into("<H", invalid, 4, 0)
        with self.assertRaises(ValueError):
            icon_tool.icon_entry(invalid)


if __name__ == "__main__":
    unittest.main()
