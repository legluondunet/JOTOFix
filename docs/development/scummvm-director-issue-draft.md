# DIRECTOR: Jewels of the Oracle - cross-window input can interrupt active Lingo execution

Draft for upstream review; not submitted. Reproduction on an unmodified current
ScummVM build is still required.

## Environment

- Jewels of the Oracle v2.00, Windows/French, Director v404.
- Reproduced on native Linux and Windows executable under Wine using JOTOFix
  0.1.6 (pinned ScummVM fork commit
  a865e9ab8567bdc551d7a21ee263c367430b2a71, with JOTOFix runtime modifications).
- Original game file: cipher/stone_29.dxr.
- The relevant event-dispatch mechanisms were also inspected in upstream master.
  Their presence is not by itself proof that the upstream build reproduces the bug.

## Reproduction

Enter the stone_29 puzzle and move the tiles repeatedly using its on-screen
arrows, including quick consecutive clicks. The failure is intermittent.
A save and exact reproduction instructions for the official build are still
needed. Expected: the animation and logical grid remain synchronized.
Observed: the movement script is interrupted and later attempts a list
lookup with index zero.

```
b_getAt: index out of bounds (0 of 38)
Movie: cipher\\stone_29.dxr
Builtin 'getAt' did not return value!
spriteToObj -> moveTilePos -> moveTileVert -> doYourThing -> pressArrow -> mouseDown
```

The horizontal movement path also reproduced the failure.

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

## Candidate patches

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
broader Director regression testing, official-build reproduction and
review of nested event semantics are still needed.
