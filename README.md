# JOTOFix

A dedicated native Jewels of the Oracle runtime derived from the GPL-3.0-or-later Director engine of ScummVM. The original French Windows v2.00 CD is the first reference edition. No original game assets are distributed.

## Current development baseline

- Linux x86_64: one executable containing the Rust ISO installer, C++ Director/Lingo runtime, MOV/CMV decoders and statically linked SDL 3.4.18.
- No installed ScummVM, Wine, OTVDM or Apple QuickTime required.
- Original JEWELS.EXE and original DLLs are read as game data, not executed.
- Desktop fullscreen with the original 4:3 aspect ratio, with optional windowed mode.
- Native save/load, save confirmation and clean shutdown validated in tested sessions. Native video and sound playback validated in tested sequences.
- Windows x64 remains a target; its build is disabled until integration is ready. Exhaustive puzzle testing and support for other editions are pending.

The Director source revision is pinned in [engine/source.lock](engine/source.lock). The build fetches it into an ignored directory and builds only Director, retaining necessary shared ScummVM infrastructure. The integrated executable uses a separate process of itself for gameplay, preserving main-thread SDL initialization and logging. Six free engine resource files are embedded and restored automatically to a cache when missing or different. Linux still relies on compatible system libraries other than SDL; see linked-libraries.txt in the development artifact.

## Installation and launch (Linux)

Download the **JOTOFix-linux-x86_64-single-dev** artifact from the full **Build JOTOFix** workflow. Artifacts expire after two days. These are development builds, not final releases.

Place JOTOFix beside your original French Windows v2.00 CD ISO:

```sh
chmod +x JOTOFix
./JOTOFix
```

The launcher installs if game/ does not exist, verifies all 187 reference file paths and sizes, restores embedded engine resources, and launches the game. Existing incomplete installations are reported, not overwritten. The inventory is not cryptographic edition authentication. Apple QuickTime, legacy drivers, the demo directory and legacy setup executables are excluded from installation.

Other commands:

```sh
./JOTOFix --version
./JOTOFix --help
./JOTOFix --inspect-iso JEWELS.iso
./JOTOFix --plan-install JEWELS.iso
./JOTOFix --install-only JEWELS.iso
./JOTOFix --verify
./JOTOFix --launch-only
```

The ISO reader supports ISO9660 primary and Joliet volume records (2048-byte blocks), preferring the highest available Joliet level. Exact aliases of the same extent/type/size are deduplicated. Distinct file records with the same path are retained. The installer uses a reference path/size allowlist and rejects ambiguous required nonempty files with multiple matching extents. Rock Ridge alternate names are not yet supported.

The **Build installer only** workflow produces a standalone Rust development tool, not the integrated game executable. Do not replace the full JOTOFix executable with this installer-only artifact.

## Configuration and logging

JOTOFix.ini beside the executable:

```ini
[JOTOFix]
Log=0
Fullscreen=1
```

Fullscreen defaults to 1 if omitted. Set Fullscreen=0 to use windowed mode. Log=1 enables JOTOFix.log, or use `./JOTOFix --log` for one diagnostic session. When enabled the log is truncated at startup and records installer output, engine stdout/stderr and the exit status while retaining terminal output. With logging disabled no new log is written. Engine configuration is stored in state/director.ini; legacy settings are migrated on first launch without overwriting existing state.

## Portable layout

```text
JOTOFix
JEWELS.iso
JOTOFix.ini
game/
saves/
state/
  director.ini
  runtime-data/
```

Only the executable and the original ISO are needed to start a fresh installation. The remaining files and directories are generated. Keep saves/ when updating. The root runtime-data/ directory and separate JOTOFixEngine executable are no longer required in the integrated Linux build.

## Development roadmap

- [x] Linux native runtime, ISO installation and verification.
- [x] Save confirmation, shutdown, tested video/audio playback and desktop fullscreen.
- [x] SDL3 migration.
- [x] Rust/C++ integration and embedded resource cache.
- [ ] Native Windows x64 integrated build.
- [ ] Dedicated game interface and further removal of generic engine infrastructure.
- [ ] Complete puzzle and edition compatibility testing.

See [development validation](docs/development/media-validation.md), [save confirmation](docs/development/message-xlib.md) and [single-executable integration](docs/development/single-executable.md) for the scope of tests and known limitations.

## Director runtime diagnostics

The integrated executable can enter the original engine command path for debugging. After a normal launch has generated the resource cache:

```sh
./JOTOFix --internal-engine --version
./JOTOFix --internal-engine --list-engines
gdb -q -batch -ex 'set pagination off' -ex run -ex 'thread apply all bt' --args ./JOTOFix --internal-engine --path=game --config=state/director.ini --savepath=saves --extrapath=state/runtime-data --themepath=state/runtime-data director:jewels1 > JOTOFix-backtrace.log 2>&1
```

## Licensing

The reused code is GPL-3.0-or-later, with component-specific notices. Preserve upstream copyright and license files. Corresponding source is identified by the immutable revision in engine/source.lock, the pinned SDL revision and the build scripts in this repository. Before a public release, provide complete corresponding source including modifications, build scripts and required license notices for bundled dependencies. The final linked project must comply with applicable GPL terms. Original game data remain the property of their respective rights holders.
