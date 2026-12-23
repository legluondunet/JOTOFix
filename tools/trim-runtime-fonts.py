#!/usr/bin/env python3
"""Optional JOTOFix font archive trim, preserving the Director fallbacks.

Keep the legacy menu fonts, every Liberation and Go Mono face, regular Noto
Sans, Source Code Variable, and all metadata. Remove only the explicitly
listed Noto faces not needed by the supported French/English player UI.
Unknown/new entries are always preserved.
"""

import argparse
import copy
import os
from pathlib import Path
import tempfile
import zipfile


OMIT = frozenset({
    "NotoNaskhArabic-Bold.ttf", "NotoNaskhArabic-Regular.ttf",
    "NotoSansGeorgian-Bold.ttf", "NotoSansGeorgian-Regular.ttf",
    "NotoSansHebrew-Bold.ttf", "NotoSansHebrew-Regular.ttf",
    "NotoSansRunic-Regular.ttf",
    "NotoSans-Bold.ttf", "NotoSans-BoldItalic.ttf", "NotoSans-Italic.ttf",
    "NotoSerif-Bold-Italic.ttf", "NotoSerif-Bold.ttf",
    "NotoSerif-Italic.ttf", "NotoSerif-Regular.ttf",
})

REQUIRED = frozenset({
    "ms_sans_serif.ttf", "system.ttf", "NotoSans-Regular.ttf",
    "GoMono-Bold-Italic.ttf", "GoMono-Bold.ttf", "GoMono-Italic.ttf",
    "GoMono-Regular.ttf", "SourceCodeVariable-Roman.ttf", "README", "version.txt",
    *(f"Liberation{family}-{style}.ttf"
      for family in ("Mono", "Sans", "Serif")
      for style in ("Regular", "Bold", "Italic", "BoldItalic")),
})


def trim(path: Path) -> tuple[int, int, int]:
    before = path.stat().st_size
    temp = None
    try:
        with zipfile.ZipFile(path, "r") as original:
            infos = original.infolist()
            names = [entry.filename for entry in infos]
            if len(names) != len(set(names)):
                raise ValueError("Duplicate font archive members")
            missing = REQUIRED - set(names)
            if missing:
                raise ValueError(f"Missing required font archive members: {sorted(missing)}")
            bad = original.testzip()
            if bad is not None:
                raise ValueError(f"Unreadable source archive member: {bad}")
            omitted = [name for name in names if name in OMIT]
            if not omitted:
                return before, before, 0
            # Do not mutate classicmacfonts.dat or macgui.dat, and never write
            # the input until each retained file has been compared byte-for-byte.
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
                temp = Path(handle.name)
            with zipfile.ZipFile(temp, "w", allowZip64=False) as output:
                output.comment = original.comment
                for entry in infos:
                    if entry.filename not in OMIT:
                        output.writestr(copy.copy(entry), original.read(entry), compresslevel=9)
            with zipfile.ZipFile(temp, "r") as result:
                if result.namelist() != [name for name in names if name not in OMIT]:
                    raise ValueError("Unexpected font archive member changes")
                if result.testzip() is not None:
                    raise ValueError("Failed font archive CRC check")
                for name in result.namelist():
                    if original.read(name) != result.read(name):
                        raise ValueError(f"Font archive round-trip failed: {name}")
        after = temp.stat().st_size
        if after >= before:
            raise ValueError("Trimmed font archive did not reduce size")
        os.chmod(temp, path.stat().st_mode & 0o777)
        os.replace(temp, path)
        return before, after, len(omitted)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="The cloned engine's fonts.dat")
    args = parser.parse_args()
    before, after, removed = trim(args.archive)
    print(f"JOTOFix fonts.dat: {before} -> {after} bytes, "
          f"{removed} omitted faces, {before - after} bytes saved")


if __name__ == "__main__":
    main()
