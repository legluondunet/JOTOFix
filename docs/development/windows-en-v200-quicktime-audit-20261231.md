# English Windows v2.00 QuickTime CD import trial — 2026-12-31

Based on clean Director redraw candidate build 169 (c4b0ebff120205e0272513300c1738513b3e039d).
No public release or stable merge. English v2.01 clean regression remains pending.

## Evidence and selection

Tester supplied cd3-inventory(1).txt and cd3-layout.txt for the 649132032-byte
hybrid Discis 1995 ISO. All 700 unique MOV paths have precisely one extent
with complete top-level moov and mdat atoms and one Mac resource fork candidate.
Each of 29 unique AIFF paths has precisely one FORM AIFF extent; 23 have an
additional resource fork candidate. Structural classification only, not a
guarantee of supported codec, self-contained data references or playback.

The exact measured tail MD5s match the established Windows EN v2.00 Director
4.04 detector: JEWELS.EXE 712515 bytes, 342a30a28575249a6f18ce409e15fc26;
CIPHER/NAVLOAD.DXR 765030 bytes, 8c11e4282c40a82107e6638112d7b495.
No original executables, media, scripts or other assets in Git.

The 775-entry path/size inventory selects 700 MOV, 29 AIFF, 27 DXR, 8 DIR,
4 DLL, 4 zero-length XOB data-fork aliases, 1 EXE, 1 INI and the Oracle IDX
(614116954 bytes). This leaves all nonempty Mac forks and legacy setup/QuickTime
programs out; no "take the largest file" heuristic. Each selected real
extent is present, unique by required size and physical offset, and within
actual image bounds. The two Oracle MOV records beyond the declared ISO
volume are handled by the existing physical extent rule. The data fork spans
the declared boundary, but is wholly contained in the image. No new bounds
exceptions.

Independent path/size replay against the four supplied inventories matches
exactly their expected profiles (FR 2.00, EN 2.01, EN 2.00; zero matches for
the deferred Director 7 edition). The manifest does not prove authenticity
and runtime still verifies both detector signatures.

## Implementation and tests

New edition en-v200. Same saves/ directory in its separate installation;
private state/en-v200/director.ini only. The installer uses the existing
safe staged extraction and verify, with no overwrite, original NE binaries
retained as data only, and the same exact inventory/ambiguity checks.
inspect-iso now reports a candidate only if a complete supported profile
matches, not just CMV/MovieIdx/CatPlayer presence.

0125 adds only the dedicated runtime detector row, with the established
truecolor and Director 4.04 flags. Patch check against the replayed 0118
detector passed. No change to generic Director playback, callbacks, input,
or scripts. The CD lacks CatPlayer, MovieIdx, MapNav and Message DLLs present
in later releases, and includes a different FileIO/ScrnPal and DIR files.
Any new XObject/media issues must be identified from actual runtime logs
before adding further changes. No emulation of a missing XObject assumed.

Rust tests now cover all three profiles, the recorded hybrid duplicates
and missing data-fork rejection, separate config paths and universal saves.
CI Rust compilation and Linux full build pending. Test first in a new
directory with the original ISO and no existing game/. Inspect --plan-install,
then use --log for automatic installation and launch. Verify game starts,
intro and room videos, normal and fast cursor, menu, save/reload and exit.
Do not alter either other installed edition.
