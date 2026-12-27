# JOTOFix

A dedicated native Jewels of the Oracle runtime derived from the GPL-3.0-or-later Director engine of ScummVM. The original French Windows v2.00 CD is the first reference edition. No original game assets are distributed.

## Current development baseline

- Linux x86_64 and Windows x64: one integrated executable containing the Rust ISO installer, C++ Director/Lingo runtime, MOV/CMV decoders and statically linked SDL 3.4.18.
- No installed ScummVM, Wine, OTVDM or Apple QuickTime required.
- Original JEWELS.EXE and original DLLs are read as game data, not executed.
- Desktop fullscreen with the original 4:3 aspect ratio, with optional windowed mode.
- Native save/load, save confirmation and clean shutdown validated in tested sessions. Native video and sound playback validated in tested sequences.
- Windows 11: all requested functional checks passed on the current optimized build 46 according to the tester, including icon, audio/video, fullscreen, Alt+Tab, save/load and clean exit. Build 46 is also tested under Wine.
- Linux build 47 is tested natively. Both player builds omit the optional graphical ImGui debugger while retaining normal diagnostic logs. Affirmative save and restoration of progression are now tester-confirmed on Linux build 47 as well.
- SDL3 controller reconnection reopens the configured device at its current instance ID. Windows build 106 was tested with an Xbox 360 controller through two disconnect/reconnect cycles during gameplay; Controller input recovered without restarting the game (at that time, verified using the former R2 menu shortcut). Linux hotplug validation is pending.
- Director 4 compatibility: resolve missing bitmap and matte palettes from the active score; dispatch named mouse events and preserve drag releases; and correct Lingo rectangle geometry for constrained drags. Native input admission replaces experimental serialization and anticipation in Windows development build 121 and later. Patches 0064/0073 restore native handling (0084 is the archived isolated-main equivalent); 0085 removes the Correspondences-specific fallback, and 0086 preserves per-button script press/release pairing. Windows development build 131 was tester-confirmed without visual defects, with 58 generic drag captures and no tile disappearance. Windows integration build 132 reproduced the orphaned tile: the script received a second press before receiving the previous release, leaving the previous sprite hidden. Patch 0088 traces pointer edges at the keymapper, event queue, Director routing and movie boundaries to locate the loss. Windows integration build 133 confirmed that four real controller releases (mapped to left mouse releases) reached the event queue and were discarded by purge before Director received them. The generic cause in the pinned ScummVM backend is VirtualMouse calling ModularGraphicsBackend::warpMouse from within event dispatch; that normal engine warp recursively dispatches and purges pending mouse events. Patch 0089 adds a dedicated event-source warp that moves the pointer without purging or redispatching the queue, while leaving the intentional engine warp and coordinate-transition behavior unchanged. The source-level regression test (tools/test-virtual-mouse-warp.py, run against patched ScummVM sources) exercises 1,000 moves, interleaved button edges and keyboard events with and without event recording; it fails with the original virtual-mouse call. No timing changes, level-specific repairs, or upstream submission. Build 134 log (2026-12-26): mouse-only puzzle session, 38 presses and 38 releases reached the movie, 37 drag captures, no purges. A different failure remains: a press outside a tile and release over it caused the original named mouseUp to transfer the empty drag cast (123) into the target sprite, replacing a valid cast (55). The sprite remained logically visible but its bitmap was lost. This is not the previous missing-release failure. Director 4 normally routes mouseUp to the release target (T_EVNT21); the tester chose to correct this destructive interaction regardless of the original behavior. Patch 0091 records the actual dispatch-time source hit and skips a named paired score-script mouseUp only when the original press began on noninteractive background or the previous orphan physical release guard applies. Standalone releases, cross-sprite gestures initiated on an interactive sprite, and frame/movie handling remain eligible. Original-runtime comparison (2026-12-26): the tester subsequently attempted the same background-to-tile gesture and other interactions under the original Windows 3.1 game and could not reproduce a disappearing tile. This supports treating the observed behavior as a compatibility defect rather than an original-game defect. It does not by itself establish the exact native event-routing semantics or prove that 0091 is the right upstream fix; keep the patch as a D4 compatibility candidate pending broader Director validation. Standalone tests cover 1,000 background, interactive, captured and reset gesture sequences and 16 policy combinations. Build 135 (d598b9d, Windows, 2026-12-26): tester confirmed no disappearing tile with the physical mouse. Log JOTOFix(20261226-113612).log shows 73 press and 73 release edges reaching stone_25, 70 generic drag captures, two background-origin paired releases suppressed (event IDs 186 and 1013), and no traced queue purges. This verifies the new guard was exercised, not just an absence of reproduction. Native menu show requests were also logged. Build 135 controller test (2026-12-26, log JOTOFix(20261226-115833).log): tester confirmed no disappearing tiles. 49 controller button presses and 49 releases were logged at input mapping across the session. In stone_25, 41 complete press/release pairs were routed, followed by an exit press whose release reached navigate.dxr; 35 generic drag captures and one background-origin paired release guard (event 345) were logged, with no traced queue purges. All ten tile sprites were visible, the drag proxy hidden, and no placeholder cast 123 assigned to a tile when leaving the puzzle. Clean exit. Controller gameplay validation of the tile fixes 0089 and 0091 is successful. The tester subsequently confirmed that the menu remained accessible during the puzzle. The clean pinned ScummVM comparison remains pending to distinguish a preexisting defect from an interaction with earlier JOTOFix patches. Isolated-main patch replay and standalone release-ownership and palette policy tests pass. Windows integration build 135 completed successfully; wider gameplay, Linux and other-edition validation remain pending.
- Director video and score playback: patches 0065, 0066, 0068 and 0069 reset failed playback requests, register resolved resource directories with their original path prefixes, use consistent millisecond timing and stopped/preview states, and preserve explicit frame holds across interrupted recursive `enterFrame` handlers. These are the previously tested development patches, not puzzle-specific workarounds. On the isolated integration branch, exact pinned-source patch replay matches the development video/score sources, including the subsequently integrated JOTOFix menu cursor guard; standalone time/rate, resource-index and recursive frame-hold tests pass. Windows integration build 135 compiled successfully; additional edition and broader video/score runtime validation remain pending. Bounded Lingo/video/score diagnostics remain in the historical patches and should be separated from behavior changes before an upstream submission.
- Director interface integration: 0076 makes explicitly installed Lingo menus visible in fullscreen (generic candidate). 0070 contains a generic MacWindow draggable-flag fix plus the historical Jewels-specific fixed-layer policy. Validated patch 0092 (Windows integration build 136) replaces the game-ID check with a Director 4 title-visibility policy: the locally inspected original Lingo configuration explicitly sets titleVisible=0 on the puzzle MIAW before opening it. Recalculate user draggability whenever the window's title/border policy changes; the stage stays fixed, titleless D4 windows are not draggable, titled D4 windows and other Director versions keep their normal behavior, and Lingo's scripted movement is unchanged. The MacGUI draggable check remains. The standalone policy test passes 36 version/stage/title cases and 1,000 title-visibility cycles; source patch replay is identical. Build 136 tester-confirmed on 2026-12-26: no involuntary image movement, normal interactions remain. Log JOTOFix(20261226-221143).log records the stage non-draggable, the MIAW initially draggable, then non-draggable after titleVisible=0, with constant window coordinate offsets through navigation, Correspondences and credits, both physical mouse and controller inputs, and clean exit. This is a validated JOTOFix compatibility fix, not yet confirmed native Director semantics for other titles. 0067 established the JOTOFix menu cursor guard; validated patch 0093 (Windows integration build 137) makes menu cursor ownership a generic opt-in for Lingo-installed menus, independent of game identity or appearance. It preserves the configured JOTOFix cursor appearance, selects the existing MacGUI/default arrow according to the original platform for other Director menus, prevents game cursor replacements while the menu owns the cursor, and restores the previous cursor and lock state when ownership ends. Other MacGUI clients remain opted out, and no new input filtering, menu navigation or dialog behavior is introduced. Standalone policy tests pass 48 state cases, 96 transition cases and 2,000 ownership cycles; source patch replay is identical. Tester-confirmed on 2026-12-27 using Windows build 138, which adds only read-only diagnostic patch 0094 to the build 137 engine: menu and dialog cursors behave correctly. The three build 138 logs contain 19 matched menu-cursor acquisitions/restorations, and clean exits. Other Director titles remain unverified. The separate diagnostic branch integration/lingo-load-profile retains patch 0094 and the detailed Compass observations; 0094 is not active on main. Across the three 2026-12-27 logs (081447, 085722, 090203), 13 save restores reached FileIO END FILE, eight to the Compass entrance. Timing from the confirmation input edge to the end of the first Lingo block was approximately 187–228 ms; earlier apparently slow clearLightSwitches measurements included the modal file selector. The tester could not reproduce the rare intermittent black-screen/slow-loading symptom. Keep it open for observation without a speculative code change; no fix for that symptom is claimed. Menu appearance, save-state guard and prior hidden-menu routing are JOTOFix-specific (0033–0035, 0039–0042, 0053, 0057, 0074, 0075, 0081); 0075 also retains bounded diagnostic traces. Patch 0087 removes the controller menu fallback, retained menu, and their synchronization and special selection paths from the compiled engine; the historical patches remain in the replay series for provenance. The game controls installation/removal of its own menu; the original visibility command is restored. Build 133 reported that the menu could not be reopened within the affected puzzle after lost releases, but could be opened after leaving it. Patch 0090 adds bounded, read-only traces of the original menu handlers and distinguishes explicit mouse purges from coordinate synchronization; no additional menu fallback is introduced. Build 134's log confirms native mouse menu installation and access inside the puzzle (including after the reported missing tile); original showMenuBar ran with lightsOff=0, hideCursor=0 and blockKeys=0. Build 135 controller gameplay and menu access were tester-confirmed; longer sessions and other editions still require validation. The installed-menu Save guard and cursor ownership remain. The exact active development patch sequence and historical dependencies are restored; 0084 remains archived rather than active. Source replay for the 33 relevant paths passed previously; patch 0087/0088 replay and the standalone pointer ownership, palette policy and rectangle tests pass. The former retained Save policy test is retired with the cache. The build 135 tile and menu tests are validated; no upstream submission is claimed. The optional runtime font reduction preserves system.ttf, ms_sans_serif.ttf and all required fallback faces; it targets the supported French/English UI and is not a generic Director change.
- Original Windows 3.1 reference (tester observation, 2026-12-26): menus, file dialogs (including Open), and other operating-system controls normally use the system-default pointer instead of the game cursor. The game cursor occasionally appears over these controls in the original runtime as well; this is treated as an intermittent reference defect, not as intended behavior. JOTOFix should keep the interface cursor for the entire lifetime of the active menu/dialog and restore the game cursor on return to gameplay. This observation supports a general Director/MacGUI cursor-ownership investigation; behavior in other Director titles and on the original Macintosh edition has not been verified. No executable change is introduced by this note.
- Director 4 sprite constraints: validated Windows development build 127 clears a stale constraint only on cast-type changes, preserving same-type image substitutions. Diagnostic patches 0078/0079 remain archived; clean patch 0080 is active. The reported repositioning defect is resolved; broader Director 4 and Linux compatibility testing remains pending.
- Hidden-menu keyboard shortcuts: Windows development build 127 validated Ctrl+O and Ctrl+S through the original Lingo handler, including the game's save restriction in puzzles. Patch 0087 now removes the retained-menu fallback altogether on the integration branch. Hidden-menu requests go to original Lingo handlers.
- Director cast member initialization and bitmap duplication: patches 0082/0083 initialize the reload flag and preserve the original bitmap flags. Windows development build 128 passed repeated save restoration and gameplay checks; the intermittent compass restore issue remains under observation. Windows integration build 135 compiled successfully; broader platform/edition testing remains pending.
- Exhaustive puzzle and edition compatibility testing remains pending.

The Director source revision is pinned in [engine/source.lock](engine/source.lock). The build fetches it into an ignored directory and builds only Director, retaining necessary shared ScummVM infrastructure. The integrated executable uses a separate process of itself for gameplay, preserving main-thread SDL initialization and logging. Three free engine resource files (Director/MacGUI and game-rendering fonts) are embedded and restored automatically to a cache when missing or different. External ScummVM launcher themes and its icon catalog are no longer shipped or loaded; the compiled classic theme remains available for exceptional diagnostics. Generic ScummVM translation support is disabled; the JOTOFix panels follow the detected game edition. The panels load an installed system sans-serif font (Segoe UI or the realized Windows system UI font through GDI, including Wine substitutions; Fontconfig on Linux) through the existing FreeType rasterizer, with a built-in diagnostic fallback if no suitable font is available. The retained font archives are for legacy Director/MacGUI rendering, not the new panels. Old cache files are left untouched. Linux still relies on compatible system libraries other than SDL. The current Windows x64 static development package has no third-party runtime DLLs; CI checks that only Windows system libraries are imported. See docs/linked-libraries.txt in the development artifact.

## Installation and launch

Download **JOTOFix-linux-x86_64-single-dev** or **JOTOFix-windows-x64-static-dev** from the full **Build JOTOFix** workflow. Artifacts expire after one day. Select Windows, Linux or both on manual dispatch; audit measures resource sizes without compiling. Builds run only on manual dispatch to conserve CI minutes and storage. Both Linux and Windows runtime executables are stripped before upload. Full debug executables are opt-in via the debug_symbols input. A successful build removes older archives of the same kind on its branch. Download any reference version you need to keep locally. These are development builds, not final releases.

Extract the full artifact and place the original French Windows v2.00 CD ISO beside JOTOFix. No MSYS2 installation is needed. Older development builds may include required runtime DLLs; keep any supplied DLLs beside their executable.

Linux:

```sh
chmod +x JOTOFix
./JOTOFix
```

Windows (PowerShell):

```powershell
.\JOTOFix.exe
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

Fullscreen defaults to 1 if omitted. Set Fullscreen=0 to use windowed mode. Log=1 enables JOTOFix.log, or use `./JOTOFix --log` for one diagnostic session. When enabled the log is truncated at startup and records installer output, engine stdout/stderr and the exit status while retaining full diagnostics in the file. The terminal omits only known routine diagnostic lines; warnings about unimplemented operations and unexpected errors remain visible, even with Log=0. With logging disabled no new log is written. Engine configuration is stored in state/director.ini; legacy settings are migrated on first launch without overwriting existing state.

## Portable layout

```text
JOTOFix
JEWELS.iso
JOTOFix.ini
docs/
  README.md
  COPYING
  COPYRIGHT
  SDL3-LICENSE.txt
  third-party-licenses/  (Windows)
game/
saves/
state/
  director.ini
  JOTOFix.png
  JOTOFix.ico
  oracle-icon.rgba
  runtime-data/
```

The executable and original ISO are needed to start a fresh installation. The current Windows package is standalone apart from Windows system DLLs. All distributed documentation, license notices and build reports are grouped under docs/. The configuration, game files, saves and state directories are generated. Keep saves/ when updating. The root runtime-data/ directory and separate JOTOFixEngine executable are no longer required in either integrated build.

Save and load retain the integrated file chooser and existing portable save format. The desktop file-dialog experiment was abandoned to preserve the goal of complete controller-only gameplay. The dedicated translucent panels support keyboard, mouse and controller navigation, automatic save names, and confirmation before overwrite or deletion. New names use the active puzzle title or navigation map location and local date/time (e.g. `Beetle Moves_2026-12-22_15-30-14`), with a numeric suffix on collisions. The 24 puzzle IDs are mapped to meaningful titles rather than technical stage names. The original map verifies all 169 navigation nodes, including puzzle entrances and exits, the well and altar, the epilogue and the credits. A navigation node takes precedence over a merely preloaded puzzle movie. Existing user-named saves remain compatible. The Open panel verifies the original Jewels save header and end-of-file marker before restoring; incomplete or unreadable files are reported without deleting or modifying the save. New saves and overwrites validate the complete serialized save envelope before writing a sibling temporary file. The temporary file is flushed and verified byte-for-byte before an atomic replacement on Windows or Linux; failures before replacement preserve the original save. An interrupted process can leave an unlisted temporary file, and full durability still depends on the underlying storage. In the Open panel, hovering never selects a save. Click a row (mouse or Cross/A) to select it, then use an explicit Open, Delete or Cancel button. With directional navigation, up/down selects a row and left/right focuses the action buttons. Square/X has no assigned action in the save/load panels; deletion requires confirmation and leaves the list open. A native quit request interrupts an active Lingo handler instead of repeatedly reopening an interrupted modal dialog. The D-pad and right stick both emit arrow keys immediately and repeat while held (300 ms delay, then every 80 ms) in every puzzle, including Beetle Moves (Stone 29). The left stick moves the pointer. Use the original menu navigation via the pointer (physical mouse or controller left stick and Cross/A) or the original Space key handler. R2/RT is no longer a JOTOFix menu shortcut; the original game script controls menu installation and removal. Cross/A is the left mouse button in the game and activates the selected item or clicks at the controller pointer in the dedicated panels; B/Circle cancels. The in-game JOTOFix menu opens an About panel with the version and commit, author, attribution to ScummVM's Director engine and Lingo interpreter, the GPL-3.0-or-later license, and the project's GitHub URL. The URL opens in the default browser only after clicking it with the mouse or pointing at it with the game cursor and pressing Cross/A; keyboard navigation, hovering and cancellation never open it. Physical keyboard input is unchanged. JOTOFix > Options opens a translucent full-screen preferences panel with an interface cursor and white system-font text. Its Menu style section offers three mutually exclusive choices: Macintosh (default), Windows 3.1-inspired (pale cool gray, light blue selection with dark text, thin dividers and aligned Ctrl+ shortcut labels), and Windows 95-inspired (neutral gray, dark blue selection with white text, raised edges, embossed disabled labels and aligned Ctrl+ shortcuts). Options precedes About. Select using the cursor, keyboard arrows or D-pad, then explicitly Apply or Cancel. The game menu fonts and original actions are unchanged; these are JOTOFix appearances, not native OS menus. All three styles only display accelerator labels for enabled commands with an explicit Lingo handler that the existing key dispatcher resolves to that exact menu item. Disabled commands lose their shortcut label until re-enabled, without changing menu width. No new keyboard shortcuts are assigned. The original Hide/Show Menubar entry and divider are restored, with its shortcut subject to the existing accelerator-display rules. Physical keyboard and mouse requests for the hidden menu are passed through to the original Lingo handlers, including the Space key; no cached menu is resurrected. Installed menu shortcuts retain their native dispatcher. The inherited ScummVM SDL mouse-capture and resizable-window keymap actions are not registered in JOTOFix so Ctrl+M and Ctrl+R reach the game's Music and Reset Puzzle commands instead. SDL control characters fall back to their letter/digit keycode for Ctrl shortcuts. Apply updates the installed menu and persists `joto_menu_style` in the private `state/director.ini` configuration; Cancel leaves it unchanged. Indexed-color surfaces retain the original rendering to avoid palette transparency artifacts. The menu and dedicated panels use the appropriate interface cursor while active; leaving them restores the game cursor. Switching between game and overlay synchronizes the cached cursor coordinates with its physical drawable position, including after display-area changes.


## Oracle icon

No original game bitmap is shipped inside the public executable or in the repository. During installation and subsequent launch, JOTOFix extracts the 73 × 42 pixel gold Oracle face from `game/cipher/shared.dxr` (Director cast member 1000, "About BOX", palette 999) and centers it on a transparent 80 × 80 canvas. SDL3 uses this local artwork as the window icon. The portable state directory contains `JOTOFix.png` (for desktop launchers), `JOTOFix.ico` (16, 24, 32, 48, 64, 128 and 256 pixel sizes), and the native RGBA cache. It never stretches the source image or ships original artwork in CI.

Use `JOTOFix --extract-icon` (Windows: `.\\JOTOFix.exe --extract-icon`) to regenerate the icon files without starting the game.

**Windows Explorer:** once the original game has been installed, run `.\\JOTOFix.exe --personalize-icon` from PowerShell in the portable folder. It creates a sibling `JOTOFix-Oracle.exe` with the original Oracle icon embedded in its local PE resources, using only Windows system APIs. It does not need Python, never overwrites an existing destination, and leaves the running public executable unchanged. Test the new executable, then you can replace the original by renaming it after closing both processes. For a future update, copy the new public executable over your old player and repeat personalization. On Linux an ELF executable has no equivalent Windows icon resource; set the desktop launcher icon to `state/JOTOFix.png`.

## Development roadmap

- [x] Linux native runtime, ISO installation and verification.
- [x] Save confirmation, shutdown, tested video/audio playback and desktop fullscreen.
- [x] SDL3 migration.
- [x] Rust/C++ integration and embedded resource cache.
- [x] Native Windows x64 integrated build and ten-point Windows 11 validation.
- [x] Linux native SDL3 regression check in tested sessions.
- [x] Eliminate bundled third-party Windows runtime DLLs in the current static build.
- [x] Reduce player executable size, including disabling the optional graphical ImGui debugger in CI builds.
- [x] Native Windows 11 retest of optimized build 46, including user-confirmed save/restore.
- [x] Affirmative save/restore on Linux build 47 (tester-confirmed).
- [ ] Dedicated game interface and further removal of generic engine infrastructure.
- [ ] Complete puzzle and edition compatibility testing.

See [development validation](docs/development/media-validation.md), [save confirmation](docs/development/message-xlib.md) and [single-executable integration](docs/development/single-executable.md) and [Windows validation](docs/development/windows-native.md) for the scope of tests and known limitations. See [executable size measurements](docs/development/executable-size.md) for current player builds.

## Director runtime diagnostics

The integrated executable can enter the original engine command path for debugging. After a normal launch has generated the resource cache:

```sh
./JOTOFix --internal-engine --version
./JOTOFix --internal-engine --list-engines
gdb -q -batch -ex 'set pagination off' -ex run -ex 'thread apply all bt' --args ./JOTOFix --internal-engine --path=game --config=state/director.ini --savepath=saves --extrapath=state/runtime-data --themepath=state/runtime-data director:jewels1 > JOTOFix-backtrace.log 2>&1
```

## Licensing

The reused code is GPL-3.0-or-later, with component-specific notices. Preserve upstream copyright and license files. Corresponding source is identified by the immutable revision in engine/source.lock, the pinned SDL revision and the build scripts in this repository. Before a public release, provide complete corresponding source including modifications, build scripts and required license notices for bundled dependencies. The final linked project must comply with applicable GPL terms. Original game data remain the property of their respective rights holders.




