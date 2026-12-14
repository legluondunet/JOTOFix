# Executable size audit

The Windows baseline e7f5ffb measured 247,421,560 bytes unstripped and
91,522,048 bytes stripped; its runtime artifact was 75,236,996 bytes.
The six embedded free engine resources total 14,274,208 bytes in the
pinned source revision a865e9a. Retain them until their use and licensing
are verified; the balance is not yet attributed to particular modules.

First measure the existing Linux build before and after stripping a copy,
including section sizes. The manual workflow already strips Linux and
reports section sizes, with Windows debug artifacts disabled by default.
No fresh build is needed for the baseline measurement. Compare section
sizes before considering size-oriented compiler options, dead-section
elimination or lossless resource packing. Keep codecs, fonts, original
icon, logging and single-executable behavior intact. Any optimization
must pass the existing smoke tests and targeted gameplay regression.

## Linux manual measurement (2026-12-14)

Revision 9a58d7af: 125,858,296 bytes before stripping and 30,456,720
bytes after stripping a copy (75.8% reduction). Section sizes after
stripping: .text 10,677,202 bytes, .rodata 16,080,464 bytes.
The six embedded resources total 14,274,208 bytes, a plausible major
contributor to .rodata, but section attribution still needs confirmation.
The subsequent gameplay log ends with engine_exit=exit status: 0; the
log alone does not distinguish the stripped binary from the original.

The manual workflow now records the 40 largest named read-only symbols
before stripping Linux, asserts that stripping decreases file size, and
can upload the full unstripped executable separately only when
`debug_symbols` is enabled. This symbol list is a partial attribution:
unnamed constants, padding and some other data are not represented.
Ordinary packages remain stripped regardless of the diagnostic option.

## Resource packing audit without a build

At the pinned revision the source files have these sizes (bytes):

| Asset | Bytes |
| --- | ---: |
| classicmacfonts.dat | 626,103 |
| macgui.dat | 65,656 |
| fonts.dat | 6,449,829 |
| translations.dat | 3,722,762 |
| gui-icons.dat | 3,315,855 |
| scummremastered.zip | 94,003 |
| Total | 14,274,208 |

Select `platform: audit` in Build JOTOFix to measure lossless zlib and xz
packing of the six pinned files. No compiler, SDL build or artifact upload
is involved. Results appear in the workflow summary. Each encoding is
round-trip checked; files that do not benefit from compression count at
their original size. The totals exclude decoder and metadata overhead.

Alternatively run `python3 tools/audit-runtime-assets.py` from the repository
with an existing build/director-source checkout, or pass `--fetch` to read
only the six files from the pinned upstream revision.

No runtime packing is implemented yet. Prefer zlib if its savings warrant
packing, since the current engine already uses zlib. Do not remove any
resource or introduce another runtime dependency merely to reduce size.
