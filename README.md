# JOTOFix

Independent compatibility project for Jewels of the Oracle (original Windows edition).

## Goal

One executable and an original user-supplied ISO. The program will identify the edition, extract the required game data and run the original Director projector through a Win16 compatibility layer. No ScummVM code. No Apple QuickTime components may be installed, bundled or executed. QuickTime-format media will be decoded independently.

## Development stage

The initial prototype inspects ISO9660 images; extraction and launch are not implemented yet. The initial reference edition is French Windows v2.00. Filenames alone do not authenticate an edition.

Build with Rust 1.70 or later and Cargo. The inspection prototype has no external Cargo or native library dependencies:

```sh
cargo test --locked
cargo build --release --locked
./target/release/JOTOFix --inspect-iso /path/to/JEWELS.iso
```

With no arguments, the prototype looks for exactly one ISO beside the executable. Use an explicit ISO path otherwise. The reader currently uses the ISO9660 primary volume, with 2048-byte logical blocks. Joliet and Rock Ridge alternate names, raw BIN images and multi-extent files are not supported. It is read-only. The game runtime and its eventual packaging remain separate future work.

## Win16 dependency diagnostics

```sh
./target/release/JOTOFix --inspect-imports /path/to/JEWELS.iso
```

Reads NE module names and named/ordinal imports from segment relocation records. Skips the original QuickTime distribution and video drivers. It does not execute, extract, or modify any CD file. Static imports are not proof that a function is called, and dynamically loaded modules/functions are not covered. The parser is based on the documented NE format (https://msarchive.pcjs.org/mspl13/msdos/encyclopedia/appendix-k/).

## GitHub Actions

Open **Actions → Build JOTOFix → Run workflow** and select the branch. Builds run manually only. Each run tests and builds the release executable for Linux x86_64 and Windows x64, then checks `--version` and `--help`. Successful jobs publish one executable each as a downloadable artifact retained for three days. GitHub wraps each artifact in a ZIP; after extracting it on Linux, use `chmod +x JOTOFix` if needed.

No original game files or ISO images are uploaded. The prototype has no external Cargo dependencies, so Cargo tests and builds use `--locked --offline`.

## Roadmap

- Original ISO inspection, edition identification and safe extraction.
- Investigate original Win16 projector compatibility using Wine on Linux and OTVDM on Windows.
- Inventory actual multimedia imports and implement only required compatibility functions, with independent media decoding.
- Portable configuration, saves, optional diagnostics, single-executable distribution.
- Manual Windows and Linux builds during development.

No game assets are included. Jewels of the Oracle belongs to its respective rights holders.
