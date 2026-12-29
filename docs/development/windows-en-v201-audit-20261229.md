# Windows English v2.0.1 CD trial — 2026-12-29

Baseline: integrated HD-overlay-output branch, 93f27b57355307a12df63bd757d148e4c8fe7b9a (validated runtime build 159; 0115–0117 backports).
No original game files are distributed or executed by the installer.

## Edition evidence

- Jewels.iso: all 187 French reference path/size records match.
- JEWELSCD.ISO: 140/187 exact French records; distinct English Windows release. VERSION.TXT identifies v2.0.1, 1995-09-14.
- English profile: 182 selected Windows retail resources, 632778645 bytes; no QuickTime, demo or Mac resource forks. DLLs are retained as data. Each required nonempty resource has one matching extent.
- Both profiles are path/size inventories, not cryptographic authentication. Partial or ambiguous inventories are rejected, and an existing game/ is never overwritten.
- Upstream Director detection lists English Windows v2.0.1, Director 4.04: JEWELS.EXE 800395 bytes (tail MD5 a3c4be6eb9803f577ed1d80d51e236e1), CIPHER/NAVLOAD.DXR 405042 bytes (head MD5 ff8446121236a1cbfb1fe431fea5bc09). These are upstream signatures; the user's actual disc hashes are not independently verified yet. The same detector pair exists for the demo, so the retail inventory is mandatory in the launcher.
- Static NE import inspection: 24 binaries in the English inventory and 11 in the French inventory were parsed without import parser errors. The English disc has Cursor and MemCheck XObjects. The pinned engine already registers them, but their behavior, including Cursor and purge stubs, must be tested in-game.
- Inspected English Message.dll NE dialog resource 128: Yes/No save confirmation. Patch 0118 accepts that same resource for English and preserves French, affirmative/negative return values, and the non-cancel policy. It also adds the upstream English detector, with the dedicated runtime's truecolor setting.
- French saves/ and state/director.ini remain unchanged. English uses saves-en-v201/ and state/en-v201/director.ini. No save format conversion or settings migration from French. The shared user JOTOFix.ini remains shared. Separate executable directories are recommended to retain both installations.
- Other CD reported: ISO9660 extent outside volume. The error now names the path, selected directory tree, LBA, file length, extent end, declared volume size and actual image size. No relaxation of strict extent checks. Need evidence from that specific image before deciding whether the image is malformed or an older layout needs special handling.

## Validation

The FR inventory is unchanged, and the native Message/detection patch replay was checked against the pinned source and the active MessagePanel patch. Rust regression tests cover unique complete inventory selection, incomplete/ambiguous records, installed-file verification, edition-specific save/config paths and detailed bounds diagnostics. Compile and runtime validation pending: Linux first, French regression plus English fresh installation; inspect both before any launch. No upstream Director submission or stable merge.

## Third CD follow-up: physical versus declared extent bounds

The tester reported a primary ISO9660 volume (Apple Computer, Inc. Type:0001, no Joliet or Rock Ridge), block size 2048, 301527 declared sectors (617527296 bytes) in a 649132032-byte image (316959 sectors). Build 160 pinpointed VIDEO/ORACLE/ORACLE.MOV at LBA 316798, length 286, exclusive end 648802590. This is outside the declared volume but fully within the actual image. The report does not by itself establish the validity of the file contents or exact hybrid format.

Generic reader trial: accept ordinary file records whose complete byte range is present in the image; emit a path-specific warning for records extending beyond the declared volume. Keep directory records and volume descriptors subject to the existing declared-volume checks, physical bounds mandatory for every extent, all record/path/cycle/alias checks unchanged, and require a complete supported retail inventory for installation. No game-specific path, language or ISO filename exception. New synthetic tests verify reading a trailing extent at its original offset, crossing the declared boundary, exact physical EOF versus truncation, and rejection of an out-of-volume directory. Neither the third CD's retail edition nor actual game behavior is validated yet.

## Primary directory names with legacy byte encodings

Tester reported `Jewels_3.0.iso` stops at "Non-UTF8 primary ISO identifier" and noted that some original CDs are hybrid PC/Mac with a separate Apple-only partition. The error concerns the ISO9660 primary tree, not the contents of the Apple partition. It does not identify a particular legacy code page.

Generic reader trial: valid UTF-8 primary names stay readable; invalid UTF-8 names retain each original non-ASCII byte as a %HH escape, and literal percent characters in all primary names are represented as %25. This avoids conflating distinct names through U+FFFD or guessed encodings. Existing ISO version-suffix, trailing-dot and ASCII case normalization still apply. Warnings identify escaped names and LBA. Raw ASCII separators/controls remain subject to the same path validation; physical extent bounds and directory validation remain unchanged. Joliet decoding is unchanged. The installer only writes manifest-selected Windows paths, not arbitrary escaped ISO names. Tests cover distinct byte values and literal percent strings, traversal/controls, and a synthetic primary tree with legacy directory names and DLL aliases. This is not HFS partition parsing or validation of the 3.0 edition.
