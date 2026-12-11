# JOTOFix

Independent compatibility project for Jewels of the Oracle (original Windows edition).

## Goal

One executable and an original user-supplied ISO. The program will identify the edition, extract the required game data and run the original Director projector through a Win16 compatibility layer. No ScummVM code. No Apple QuickTime components may be installed, bundled or executed. QuickTime-format media will be decoded independently.

## Development stage

The initial prototype inspects ISO9660 images; extraction and launch are not implemented yet. The initial reference edition is French Windows v2.00. Filenames alone do not authenticate an edition.

Build with a C++17 compiler, CMake and libarchive development headers:

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
./build/JOTOFix --inspect-iso /path/to/JEWELS.iso
```

With no arguments, the prototype looks for exactly one ISO beside the executable. Use an explicit ISO path otherwise. The developer build may use shared libarchive; a self-contained release is a future goal.

## Roadmap

- Original ISO inspection, edition identification and safe extraction.
- Investigate original Win16 projector compatibility using Wine on Linux and OTVDM on Windows.
- Inventory actual multimedia imports and implement only required compatibility functions, with independent media decoding.
- Portable configuration, saves, optional diagnostics, single-executable distribution.
- Manual Windows and Linux builds during development.

No game assets are included. Jewels of the Oracle belongs to its respective rights holders.
