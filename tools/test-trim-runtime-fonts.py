#!/usr/bin/env python3
"""Regression tests for the optional font archive builder."""

import importlib.util
from pathlib import Path
import tempfile
import unittest
import zipfile

spec = importlib.util.spec_from_file_location(
    "trim_runtime_fonts", Path(__file__).with_name("trim-runtime-fonts.py"))
trim_fonts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trim_fonts)


class FontArchiveTests(unittest.TestCase):
    def test_exact_omissions_and_preserve_every_other_member(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fonts.dat"
            names = sorted(trim_fonts.REQUIRED | trim_fonts.OMIT |
                           {"future-font.ttf", "extra-license.txt"})
            payloads = {name: (name + "\n").encode() * 20 for name in names}
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.comment = b"test archive metadata"
                for name, payload in payloads.items():
                    archive.writestr(name, payload)

            before, after, removed = trim_fonts.trim(path)
            self.assertLess(after, before)
            self.assertEqual(removed, len(trim_fonts.OMIT))
            with zipfile.ZipFile(path) as archive:
                self.assertEqual(archive.comment, b"test archive metadata")
                self.assertIsNone(archive.testzip())
                self.assertEqual(archive.namelist(), [name for name in names
                                                      if name not in trim_fonts.OMIT])
                for name in archive.namelist():
                    self.assertEqual(archive.read(name), payloads[name])
            unchanged = path.read_bytes()
            self.assertEqual(trim_fonts.trim(path), (after, after, 0))
            self.assertEqual(path.read_bytes(), unchanged)

    def test_missing_required_members_do_not_replace_input(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fonts.dat"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("NotoSerif-Regular.ttf", b"not a real font")
            before = path.read_bytes()
            with self.assertRaisesRegex(ValueError, "Missing required"):
                trim_fonts.trim(path)
            self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
