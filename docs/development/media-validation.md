# Native media validation

## QuickTime / CMV — Linux, 2026-12-11

Runtime revision a932def. The French Windows v2.00 original CD is the only
reference edition. MovieIdx loads 736 entries and CatPlayr plays sequences
from the original CMV archives without Apple's QuickTime runtime.
The user confirmed that navigation movies and Oracle videos display correctly
with their sound. The log shows completed 640x320 and 108x60 sequences.
OPEN1 was interrupted during playback, not a reported decoder failure.
This validates the tested paths, not every sequence on the disc.

## Director cast sounds — investigation and fix

The separate Director sound subsystem reported missing members and members
whose type is not SoundCastMember during puzzle 18 and navigation. This is
not a QuickTime decoding failure. Movie::getCastMember resolves the local
cast first, and falls back to the shared cast only if no local member exists.
A wrong cast or an overlapping member number is a hypothesis, not a
confirmed cause. Do not select alternative sound resources by guesswork.

Use the current executable; no new build is necessary:

```sh
./JOTOFixEngine --path="$PWD/game" --config="$PWD/state/director.ini" \
  --savepath="$PWD/saves" --extrapath="$PWD/runtime-data" \
  --themepath="$PWD/runtime-data" --debuglevel=5 \
  --debugflags=loading,sound,saving --debug-channels-only \
  director:jewels1 2>&1 | \
  grep --line-buffered -E 'Loading (movie|shared cast)|Switching to movie|openArchive|Cast::loadCastData|Returned castmember|Score::playSoundChannel|DirectorSound::|WARNING:.*[Ss]ound' \
  > sound.log
```

Reproduce a few actions in puzzle 18, then exit. Compare the sound member
IDs requested by the score and Lingo with the loaded cast member types and
the local/shared cast. Confirm audible missing effects before changing
playback semantics. Keep the original CD data and private diagnostic logs
out of the repository.

## Sound context fix — validated on Linux, 2026-12-12

The 5da3121 diagnostic identified 30 failed lookups, all in scrnsz1.dxr:
4 absent members and 26 palette members instead of sounds. Shared mixer
channels were incorrectly resolving cast IDs in the stage movie instead
of the issuing movie. Commit 5423ebd preserves the shared channels but
tracks the originating window and movie for queued sounds and playback,
invalidating references when their source changes or is forgotten.

The subsequent filtered runtime log shows 26 successful playback requests
(jewels.exe: 1; navigate.dxr: 4; stone_18.dxr: 20; credits.dxr: 1), with
no failed lookup or DirectorSound warning. The user confirmed hearing
previously missing effects. The tested paths are validated; other puzzles
and long-running playback remain to be tested. No substitute audio is used.

## Next investigation: original navigation cursors

The reference log maps hotspots to member IDs 2341, 2342 and 2343.
CastMember::setField reports missing metadata for those IDs; that warning
can arise when assigning fileName, name or scriptText, and does not by
itself prove that the bitmap is absent. Director 4 Lingo also supports
bitmap-based cursor arrays, standard cursor IDs and game-specific sprite
cursors. Do not replace original art with generic cursors.

The pinned Lingo::setTheCast media setter calls duplicateCastMember with
null metadata, making runtime media replacement a plausible cause of the
warnings. First establish the actual property assignments and cursor paths.

Use the already validated 5423ebd Linux runtime, with existing saves intact:

```sh
./JOTOFixEngine --path="$PWD/game" --config="$PWD/state/director.ini" \\
  --savepath="$PWD/saves" --extrapath="$PWD/runtime-data" \\
  --themepath="$PWD/runtime-data" --debuglevel=3 \\
  --debugflags=lingoexec,images --dump-scripts director:jewels1 2>&1 | \\
  grep --line-buffered -iE '234[1-3]|Cursor::|call:cursor\\(|ColorCursor|CastMember::setField|updateCursor|cursorDir' \\
  > cursor.log
```

Hover over the left/right/forward hotspots, a clickable object and a neutral
area. Compare actual appearance and behaviour; include the script dumps
containing the cursor handlers if needed. No engine change was made during
this audit. Keep original game script dumps out of the public repository.

## Cursor and display validation — 2026-12-12

The cursor trace shows original bitmap/mask pairs being resolved. The user
reported no visible cursor or interaction defect. Missing metadata warnings
remain an investigation note, not a confirmed gameplay bug; no cursor patch.

Launcher revision 074df93 defaults to SDL desktop fullscreen with fit
scaling, preserving the original 4:3 layout. Fullscreen=0 in the JOTOFix
INI section selects windowed mode. Linux user validation passed all six
checks: borderless fullscreen, 4:3 proportions, cursor positioning,
Alt+Tab, return to gameplay, and clean exit. Windows is not yet validated.

## SDL3 migration — validated on Linux, 2026-12-12

Workflow 48953133261 built SDL 3.4.18 statically, verified that ldd did
not list a shared SDL library, and passed startup checks under Xvfb.
User confirmed using SDL3 and passed all eight regression checks: startup,
4:3 fullscreen, Alt+Tab, cursors/interactions, videos, music/sound effects,
save/load, and clean exit. Revision 3d08a5f log records exit status 0 and
Message dialog response 0; no new audio lookup error. The Linux workflow
now produces only SDL3 (80b3906). Windows remains untested and disabled.
