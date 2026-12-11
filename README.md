# JOTOFix

A dedicated native Jewels of the Oracle runtime derived from the GPL-3.0-or-later Director engine of ScummVM. The original French Windows v2.00 CD is the first reference edition. No original game assets are distributed.

## Architecture (approved direction)

- Rust installer and ISO reader.
- Dedicated C++ Director/Lingo runtime, preserving our tested MovieIdx and CatPlayr implementations and independent MOV/CMV decoding.
- Native Windows x64 and Linux x86_64; no Wine, OTVDM or original Win16 executable execution.
- No installed ScummVM application, generic game library or Apple QuickTime components.
- Ultimately one executable per platform plus the user's ISO. C++/Rust integration, custom entry point and SDL3 migration are later steps.

## Current development baseline

The exact previously tested Director-only source revision is pinned in [engine/source.lock](engine/source.lock). The build fetches its source into the ignored build directory and compiles only Director. This is intentionally a transitional source bootstrap: other engine sources are still present in the checkout, and shared ScummVM infrastructure and entry point are still used. It is not yet a physically extracted independent engine or a single combined installer/runtime.

The development artifacts contain a Rust ISO inspector and a separate native JOTOFixEngine executable. CI currently builds Linux x86_64 only; Windows x64 remains a future target and its full build job is temporarily disabled. Artifacts expire after two days. This retention applies to uploaded binaries, not workflow run history. These are not final release packages.

### Test the baseline

The full **Build JOTOFix** workflow runs automatically on branch pushes affecting the engine source lock, engine build/package scripts or its workflow configuration. It can also be started manually from Actions → Build JOTOFix → Run workflow. Extract the matching development artifact. Point the engine at a directory containing your own original CD files:

Linux:
```sh
chmod +x JOTOFix JOTOFixEngine
./JOTOFix --inspect-iso JEWELS.iso
./JOTOFixEngine --list-engines
./JOTOFixEngine --path="/path/to/original/CD" --detect
./JOTOFixEngine --path="/path/to/original/CD"
```

Windows:
```powershell
.\JOTOFix.exe --inspect-iso JEWELS.iso
.\JOTOFixEngine.exe --list-engines
.\JOTOFixEngine.exe --path="D:\\" --detect
.\JOTOFixEngine.exe --path="D:\\"
```

The experimental installer accepts an explicit ISO. `--plan-install JEWELS.iso` checks the French Windows v2.00 reference inventory without writing anything; `--install-only JEWELS.iso` extracts the selected files into game/ beside the installer, through a fresh staging directory. Existing installations are not overwritten. The inventory is based on the original CD file paths and sizes (not cryptographic edition authentication). Original JEWELS.EXE and original game DLLs remain data for the Director engine and are never executed. Apple QuickTime, legacy drivers, the demo directory and legacy setup executables are excluded. The extracted directory has not yet been validated in gameplay. Use `JOTOFixEngine --path=game --detect` and `JOTOFixEngine --path=game` for the next tests. The Rust inspector reads ISO9660 primary and Joliet volume records (2048-byte blocks), preferring the highest available Joliet level. Exact aliases of the same extent/type/size are deduplicated. Distinct file records with the same path are retained. The installer ignores paths outside its allowlist and selects a unique reference-size match; ambiguous required nonempty files with multiple matching extents are rejected. Directory conflicts remain errors. The full ISO inventory reports byte offsets. Rock Ridge alternate names are not yet supported. It does not execute original binaries. The prior NE import diagnostic is retained as a development tool. Win16 runtime selection is removed from the launcher because it is no longer the intended architecture.

The **Build installer only** workflow runs automatically on branch pushes affecting Rust sources, reference data, Cargo configuration or its own workflow configuration. Manual runs remain available from Actions → Build installer only → Run workflow. Documentation-only changes trigger neither build. Each workflow cancels its own superseded runs on the same branch. This produces the current Rust executable without rebuilding the C++ engine. Use `--version` to confirm the build revision and `--help` to verify available options.

## Automatic development launch

Place both Linux executables from the full development artifact next to the original ISO. Replace the Rust launcher with the latest installer-only artifact when testing newer installer commits. `./JOTOFix` installs if game/ does not exist, verifies all 187 reference file sizes, and starts the dedicated native engine. An existing incomplete installation is reported, not overwritten. `--verify` checks installed data without starting the game; `--launch-only` starts only an already installed and verified game. Saves and state directories are created at the root; the native engine receives an absolute configuration path, game path and save path. The current two-executable layout is transitional; linking them into a single executable is still outstanding. Runtime behaviour with the extracted data remains to be tested.

## Diagnostic logging

`JOTOFix.ini` beside the executable contains `[JOTOFix]` and `Log=0` by default. Change it to `Log=1` to enable `JOTOFix.log`, or use `./JOTOFix --log` (the option precedes other commands) for a single diagnostic session. When enabled the log is truncated at startup and records installer output, engine stdout/stderr and the exit status while retaining terminal output. With logging disabled no new log is written; an existing log is left intact. Engine configuration is now stored in `state/director.ini`, with legacy settings copied from the old root INI on first launch without overwriting existing state. The original root INI is preserved.

## Planned portable layout

```text
JOTOFix[.exe]
JEWELS.iso
JOTOFix.ini
game/
saves/
state/
docs/
```

All top-level directories are siblings. Required runtime DLLs, if any, belong in game/. Configuration and optional logs sit beside the launcher. No jotofix/ subdirectory.

## Development roadmap

1. Reproduce the pinned Director-only engine on Windows and Linux.
2. Install original data from ISO, verify supported editions and exclude the Apple QuickTime installers/runtime.
3. Replace the generic startup path with a dedicated Jewels entry point.
4. Extract only necessary source modules and preserve required shared support code.
5. Establish a C ABI between Rust and C++; integrate the runtime into the launcher, then evaluate SDL3 and static linking.
6. Validate all puzzles, video/audio, save/load, rendering and portable configuration.

## Licensing

The reused code is GPL-3.0-or-later, with component-specific notices. Preserve upstream copyright and license files. Corresponding source for the transitional engine is identified by the immutable revision in engine/source.lock, together with the build scripts in this repository. Before a public release, provide complete corresponding source including any modifications, build scripts and required license notices for bundled dependencies. The final linked project must comply with the applicable GPL terms. The original game data remain the property of their respective rights holders.

## Director runtime diagnostics

The full development artifact includes `runtime-data/` with the original free engine resources (`classicmacfonts.dat`, `macgui.dat`, `translations.dat`, `gui-icons.dat`, `scummremastered.zip`). Keep it beside both executables. The launcher passes it as both extra and theme path. The current build retains debug symbols. If a pure virtual call aborts the engine, capture a backtrace using GDB from the portable directory:

```sh
gdb -q -batch -ex 'set pagination off' -ex 'break __cxa_pure_virtual' -ex run -ex 'thread apply all bt' --args ./JOTOFixEngine --path=game --config=state/director.ini --savepath=saves --extrapath=runtime-data --themepath=runtime-data director:jewels1 > JOTOFix-backtrace.log 2>&1
```

Reproduce the exit problem in the game window. The known missing `Message` XObject affects the save confirmation/quit scripts; its implementation and the cause of the C++ abort are not resolved by packaging resources.
