# DIRECTOR: Jewels of the Oracle - cross-window input can interrupt active Lingo execution

Draft for upstream review; not submitted. The tester has now independently
reproduced the same failure using ScummVM. The tester reports a current Git build, ScummVM 2026.4.1git with SDL 2.32.74.
Affected upstream commit: c4026929ceee6f85949b30eae9bd992c3275ee1f.
Local working-tree status has not been reported.

## Environment

- Jewels of the Oracle v2.00, Windows/French, Director v404.
- Reproduced on native Linux and Windows executable under Wine using JOTOFix
  0.1.6 (pinned ScummVM fork commit
  a865e9ab8567bdc551d7a21ee263c367430b2a71, with JOTOFix runtime modifications).
- Original game file: cipher/stone_29.dxr.
- The relevant event-dispatch mechanisms were also inspected in upstream master.
  The tester has since reproduced the identical failure in ScummVM
  2026.4.1git with SDL 2.32.74, commit
  c4026929ceee6f85949b30eae9bd992c3275ee1f. JOTOFix uses SDL3, so the
  failure is not exclusive to SDL3.

## Reproduction

Enter the stone_29 puzzle and move the tiles repeatedly using its on-screen
arrows, including quick consecutive clicks. The failure is intermittent.
A save and exact reproduction instructions are still needed. Expected: the animation and logical grid remain synchronized.
Observed: the movement script is interrupted and later attempts a list
lookup with index zero.

```
b_getAt: index out of bounds (0 of 38)
Movie: cipher\\stone_29.dxr
Builtin 'getAt' did not return value!
spriteToObj -> moveTilePos -> moveTileVert -> doYourThing -> pressArrow -> mouseDown
```

The horizontal movement path also reproduced the failure.

## Independent ScummVM reproduction (2026-12-17)

The tester reports using the current Git version and supplied this output
from `./scummvm --version`:

```
ScummVM 2026.4.1git
Using SDL backend with SDL 2.32.74
Features compiled in: TAINTED Vorbis FLAC MP3 ALSA SEQ sndio TiMidity RGB zLib MPEG2 FluidSynth OpenMPT Theora VPX AAC A/52 FreeType2 FriBiDi JPEG PNG GIF TTS cloud libcurl SDL_net ENet SDL2 TinyGL OpenGL (with shaders)
```

The `TAINTED` build feature is recorded as reported; it does not establish
whether the Director sources have local modifications. The tester also
reported the following console output:

```
WARNING: DirectorSound::playCastMember: attempted to play a non-SoundCastMember member 127!
WARNING: BUILDBOT: Uncaught Lingo error: b_getAt: index out of bounds (0 of 38)!
Movie: cipher/stone_29.dxr
Call stack:
#0 4:spriteToObj at [   10]
#1 4:moveTilePos at [  107]
#2 3:moveTileVert at [  900]
#3 2:doYourThing at [  124]
#4 2:pressArrow at [  147]
#5 8:mouseDown at [   20]
Builtin 'getAt' did not return value!
ERROR: Builtin 'getAt' did not return value!
```

This matches the original JOTOFix vertical movement failure, including all
six bytecode positions. The preceding sound warning is recorded as an
observation, not a demonstrated cause. The upstream commit exists in scummvm/scummvm, dated 2026-12-17 16:14:24 UTC.
Local source status has not been reported.

## Investigation

The original movement script updates its coordinate before committing the
corresponding logical grid changes. A diagnostic build recorded a change
of active Lingo state during periodic system event polling, PC 671 -> 0,
call depth 7 -> 0, without abort/freeze/playdone flags. Two subsequent
sessions recorded 3 and 6 poll transitions associated with cross-window
left-button-down dispatch. An interpreter-wide input dispatch guard
prevented the crash in a subsequent gameplay session, but one unexpected
state transition and 17 window/state ownership mismatches remained.
Adding paired state synchronization for eligible cross-window movie
events yielded a session with no observed ownership mismatches,
unexpected poll transitions, refused thaws or fatal errors. The tester
confirmed normal animation and responsiveness.

## Standalone ScummVM patched retest (2026-12-17)

The tester applied both patches to a local test branch based on upstream
commit c4026929ceee6f85949b30eae9bd992c3275ee1f. The reported `git diff --stat`
was 3 files changed, 33 insertions(+), 4 deletions(-), matching the two
patches. After recompilation, the tester reported that they could no longer
reproduce the crash with the new build. This is a positive independent
before/after test of the combined patches, outside JOTOFix and using SDL2.
The failure was intermittent before the fixes; the result does not prove
that all possible reentrancy paths are resolved. Test duration, exact number
of movements and subjective animation responsiveness were not reported for
this standalone retest. Individual patch isolation and broader Director
regression testing remain open.

## Candidate patches

The three files modified by the patches (`lingo.h`, `lingo.cpp`, and
`lingo-events.cpp`) are byte-for-byte identical in upstream commit
[c4026929](https://github.com/scummvm/scummvm/commit/c4026929ceee6f85949b30eae9bd992c3275ee1f)
and the pinned JOTOFix ScummVM fork. Both patches were applied successfully to this upstream revision without
rebasing. The resulting standalone ScummVM build was compiled locally and
retested by the tester.

1. [Defer reentrant input dispatch](../../engine/patches/0001-director-defer-reentrant-input.patch):
   track scoped Lingo execution depth so an empty call stack in a temporarily
   selected window does not permit immediate nested input dispatch.
2. [Synchronize window and state for movie events](../../engine/patches/0002-director-sync-event-window-state.patch):
   pair window selection/restoration with state synchronization for
   cross-window dispatch when the current state belongs to the saved
   window and the target stack is empty.

Both are generic Director changes, with no puzzle-specific condition,
no modification to original game data and no deliberate changes to
event polling cadence. They remain candidates for upstream review:
broader Director regression testing, confirmation of the local working-tree
status and review of nested event semantics are still needed.
