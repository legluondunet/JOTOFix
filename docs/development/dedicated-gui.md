# Dedicated JOTOFix player interface

The goal is to remove generic ScummVM user-facing GUI and its unused linked
code, not the Director implementation or the game's original interfaces.

## Dependency inventory (pinned Director source)

- The player already starts the single game directly; a multi-game launcher
  is unnecessary.
- The generic global menu is reachable through Ctrl+F5 or controller Start
  and constructs MainMenuDialog with generic settings, help, launcher and
  save/load interfaces.
- The internal --dump-all-dialogs diagnostic references about, launcher,
  global options, file browser, themes, mass add and other generic GUI
  classes even in a dedicated player. Retaining those references can prevent
  the linker's existing dead section elimination.
- Director's graphics/macgui window, menu, text and cursor infrastructure is
  part of the actual game runtime; it must not be deleted with gui/.
- The validated Message XObject currently uses GUI::MessageDialog for the
  French game's save confirmation. Director also uses it for exit lock
  and AskUser. Core error and configuration dialogs remain necessary until
  equivalent dedicated behavior is implemented. Keep fonts, themes and
  resources until those consumers are individually replaced.

## Trial 1: generic menu and dialog dumper removal

Branch ci/jotofix-gui-trim starts from the validated integration candidate.
Patch 0006 suppresses the generic global menu, removes its two default
mappings and allocation, and consumes any residual EVENT_MAINMENU without
opening the GUI. No new action is assigned to these inputs yet. The obsolete
internal dialog dumper and its build object are removed; the old config key
cannot prevent the game from starting. Original game menus, exit behavior,
save/load, message dialog and ordinary logging remain unchanged.

Patch applied and reverse-checkable against the exact locked source.
Measure stripped binary and compressed archive against native Linux
build 47 (23,188,336 bytes executable, 16,053,998 bytes archive).
CI additionally records remaining GUI-related symbols before stripping:
presence of a generic class is evidence for further call-graph inspection,
not by itself a gameplay failure. This trial compiles Linux only.

### Native gameplay regression

- Start game and make sure no generic launcher or menu appears.
- Press Ctrl+F5 and controller Start: generic ScummVM main menu must not
  open. Test original game menus, cursor and regular controller input after
  these actions.
- Confirm fullscreen, Alt+Tab, audio/video and puzzle interaction.
- Quit through the original in-game menu: verify Yes saves and reload
  restores progression; verify No closes without a save. Test this existing
  save dialog before changing its implementation.
- Confirm clean exit; check log revision and error status.

## Next stages (not implemented)

1. Replace the remaining game-specific and necessary error dialogs with
   a small accessible JOTOFix-owned interface. Preserve the existing
   two-choice save contract and avoid translating an interrupted modal
   into a silent negative response.
2. Detach generic options/launcher/save chooser and theme consumers in
   measured increments. Keep the existing Director MacGUI/window and
   text rendering facilities, as well as GPL notices.
3. Remove theme/translation/icon assets only after their last consumer
   is gone and the original game menus, dialogs and fonts are retested.

## Build 48: Linux CI results

Revision 980294dfeffe0d2ecd38e5393539f3030b74efa7, run 50514891985:
20 standalone and 22 integrated tests passed. Stripped executable
22,663,792 bytes, down 524,544 bytes (2.26%) from build 47. Archive
15,840,144 bytes, down 213,854 bytes (1.33%). Symbol audit: no
dumpAllDialogs, MainMenuDialog, GUI::Launcher, GUI::GlobalOptionsDialog
or GUI::SaveLoadChooser symbols survived; 15 GUI::MessageDialog and
53 GUI::ThemeEngine symbols remain. Native gameplay test is still pending.

## Trial 2: startup identity and original icon

Remove the generic splash, delay and logo bitmap rather than covering
them with a new image. Preserve Director, game assets, backend and sound
mixing, SDL3 output and native game startup movies. Attribution remains in
README, COPYRIGHT and COPYING; no upstream copyright notices are removed.

The existing SDL3 window icon loader reads the installed user's
game/jewels.exe, resource 1, 32x32 in the validated French edition.
It does not execute the legacy binary. Remove the generic ScummVM icon
fallback and initial window caption. Windows PE version metadata describes
JOTOFix and retains legacy copyright notices, but the public artifact
contains no copied original game art or ScummVM icon resource.

For Windows file icons, use the local Python 3 standard-library tool
personalize-windows-icon.py (included under docs/ in Windows artifacts):
from the portable directory after installation, run

    py -3 docs/personalize-windows-icon.py --player JOTOFix.exe --output JOTOFix-icon.exe

It reads the original Win16 NE icon resource group from game/jewels.exe
and changes resources only in a new copy, never overwriting the player.
The original file remains available and the copy shares game/, saves/
and state/. If desired, with the player closed, rename the original
as a backup and the personalized copy to JOTOFix.exe. To export ICO
alone on either OS, use --ico jewels.ico. The output must remain beside
the original player. The game icon is sourced locally; no original
art is committed or included in the public CI artifact. The test
fixtures are synthetic, not original game images. Python is required
only for the optional local file-icon personalization.

SDL3 is the platform backend (display/presentation, sound output,
input/controller support). Retain the proven Director playback,
audio mixer and original MOV/CMV decoders; SDL3 is not a replacement
for those media-format decoders.

Acceptance: no orange ScummVM screen or ScummVM window caption, original
game movies/audio/menus unaffected, existing save confirmation unchanged,
game icon loaded for the window. Verify the optional local personalized
EXE has the correct icon and still runs, without changing the original.
