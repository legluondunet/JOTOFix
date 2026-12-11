# Native media validation

## QuickTime / CMV — Linux, 2026-12-11

Runtime revision a932def. The French Windows v2.00 original CD is the only
reference edition. MovieIdx loads 736 entries and CatPlayr plays sequences
from the original CMV archives without Apple's QuickTime runtime.
The user confirmed that navigation movies and Oracle videos display correctly
with their sound. The log shows completed 640x320 and 108x60 sequences.
OPEN1 was interrupted during playback, not a reported decoder failure.
This validates the tested paths, not every sequence on the disc.

## Outstanding: Director cast sounds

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
