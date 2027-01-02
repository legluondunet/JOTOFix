# Director: skip empty video window invalidation (0124)

2026-12-29. Generic Director candidate; retain for upstream review when
JOTOFix is complete, as requested by the tester. No ScummVM submission now.

## Root cause and evidence

Score::updateSprites treats the presence of a digital video cast member as
Movie::_videoPlayback, even when paused, invisible or between decoded frames.
Window::render then marks the whole window content dirty even if no channel
has actually drawn and the damage list is empty. The French 2.00 game invokes
updateStage frequently. Repeated MacGUI compositing consumes CPU and delays
the scripted slow yellow cursor. Do not change the Lingo script, pointer
events, engine timing, or video decoding.

Build 167 attempted fast window composition (0123). The fast-hit sites were
not observed; it is not established whether the fast blit itself would help.
Build 168 (a63fe45114eb868d1b72ce6b2355b550ea4e591b) tested 0124 with the
fast blit disabled; Linux, French 2.00, fullscreen, no vsync. The tester
explicitly validated the yellow cursor speed. The supplied
cursor-fr-empty-redraw.log contains 5,436 skipped redundant invalidations
in eight complete counter samples, native inputs/navigation and normal quit.

Sample weighted comparison (complete intervals ending at 10–30 s and
shorter than 2.5 s, using all completed intervals for sparse border samples):
- draw.windows: 78.08% -> 14.03% of elapsed wall time, 8.863 -> 0.345 ms/call.
- macwindow.border.forceOnly: 73.92 -> 1.04 calls/s.
- window.render.skipVideoNoDamage: 396.28 calls/s in the selected intervals.
The sessions are not identical or an exhaustive benchmark; these are
inclusive timings and not GPU frame rates.

## Clean patch

The permanent patch retains the validated no-damage guard for video
presence, normal non-forced rendering, the window's own surface, and no
debug drawing or IMGUI. No environment variable or profiling counters.
Actual channel drawing records damage in renderChannel. Forced refreshes,
actual damaged regions, external targets, debug/IMGUI rendering,
video widget updates, playback/decoding and the outer draw call are unchanged.
Pending window dirty state is not cleared. Generic code; no title/version
condition. No 0121–0123 diagnostics or fast-blit experiment in the active
patch series: their original branch/build commits remain available.

Patch application verified against pinned engine and previous patched
window.cpp snapshot. Extracted-production guard test:
tools/test-empty-video-redraw.py passes 32 Boolean cases in each of
non-IMGUI and IMGUI builds; original source lacks the guard. This tests
the branch policy only, not the complete rendering implementation.
English v2.01, Windows and other Director games still need regression testing.
Full clean build and save-directory regression validation pending.
