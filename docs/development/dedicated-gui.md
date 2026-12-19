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
