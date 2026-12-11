# JOTOFix

Independent compatibility project for Jewels of the Oracle (original Windows edition).

## Goal

One Windows x86 executable and an original user-supplied ISO, usable on Windows 11 x64 and Linux through Wine. No native Linux release. Preserve the original Win16 Director projector. No ScummVM code and no Apple QuickTime components installed, bundled or executed. Decode the original media independently.

## Runtime architecture

Detect Wine through the wine_get_version export of the already loaded ntdll.dll. On Wine select its Win16 backend; on native Windows select OTVDM. Selection is implemented, but neither backend launches the game yet. Wine's actual Win16 compatibility must be tested with the game. A 32-bit launcher is the initial target to match OTVDM's architecture.

OTVDM integration preference:
1. Static integration into JOTOFix.exe through a C-compatible interface, if feasible.
2. A portable otvdm.dll in game/, loaded only on native Windows, if feasible.
3. An embedded/extracted upstream executable only as a last resort and subject to review of the distribution layout.

No OTVDM source or binary is included yet. Its required modules, resources, process lifecycle, 16/32-bit interfaces and redistribution/license obligations need an upstream audit before selecting an integration method. No claim is made that OTVDM can be reduced to a single library without substantial changes. The multimedia bridge's ABI and implementation are not yet selected.

See [the upstream OTVDM integration audit](docs/development/otvdm-audit.md) for verified module boundaries, lifecycle constraints, licensing review and staged validation. Static integration remains the preferred goal, not an established build configuration.

## Planned portable layout

```text
JOTOFix.exe
JEWELS.iso
JOTOFix.ini
game/
    jewels.exe
    original game data and DLLs
    compatibility DLLs if needed
saves/
state/
docs/
```

All top-level directories are siblings. No jotofix/ subdirectory. DLLs belong in game/. Configuration and optional non-cumulative logs are beside the launcher; logging defaults to off. OTVDM is not loaded or extracted under Wine. This is the intended layout, not an implemented installer.

## Development stage

The prototype inspects ISO9660 images, inventories static NE imports and reports the intended Win16 backend. Extraction, identification by verified hashes, runtime integration and launch are not implemented. The initial reference edition is French Windows v2.00; filenames alone do not authenticate an edition.

Build on Windows with Rust 1.70 or later, Cargo and the MSVC C++ build tools:

```powershell
rustup target add i686-pc-windows-msvc
cargo test --locked --target i686-pc-windows-msvc
cargo build --release --locked --target i686-pc-windows-msvc
.\target\i686-pc-windows-msvc\release\JOTOFix.exe --inspect-runtime
```

On Linux use the Windows artifact through Wine:

```sh
wine JOTOFix.exe --inspect-runtime
wine JOTOFix.exe --inspect-iso JEWELS.iso
wine JOTOFix.exe --inspect-imports JEWELS.iso
```

On Windows use the same commands without the wine prefix. With no arguments, the prototype looks for exactly one ISO beside the executable. The reader uses the ISO9660 primary volume, with 2048-byte logical blocks. Joliet and Rock Ridge alternate names, raw BIN images and multi-extent files are not supported. The inspection is read-only. NE diagnostics skip the original QuickTime distribution and video drivers; static imports do not cover dynamically loaded modules/functions.

## GitHub Actions

Open **Actions → Build JOTOFix → Run workflow**. Manual builds only. The workflow tests and builds the Windows x86 release and checks version, help and native Windows backend selection. Successful builds upload one JOTOFix.exe artifact, retained three days. No native Linux artifact or original game files. Cargo tests and builds use --locked --offline; the runner may download the Rust target toolchain during setup.

## Roadmap

- Validate the original ISO inventory and NE imports.
- Identify editions by verified hashes; extract only needed files, excluding Apple QuickTime.
- Validate Wine Win16 execution and assess upstream OTVDM integration.
- Implement independent media decoding and required compatibility functions.
- Implement portable configuration, saves, optional diagnostics, installation and launch.

No game assets are included. Jewels of the Oracle belongs to its respective rights holders.
