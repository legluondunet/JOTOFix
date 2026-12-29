# Director video-only window invalidation trial (0124)

2026-12-29. Follow-up to 0121–0123, diagnostic branch only.

## Observation

French 2.00, slow yellow cursor, fullscreen, no vsync. Build 167
(`cursor-fr-fastblit.log`): steady-state samples ending between 10 and 30 s
show about 88 MacWindowManager draws/s, consuming 78% of elapsed wall time.
Border preparation occurs about 74/s with the border not dirty and force set.
The 0123 fast-composition hit sites were not observed; this is not evidence
that the fast blit itself is ineffective. Keep 0123 disabled for this trial.

## Hypothesis and implementation

Score::updateSprites sets Movie::_videoPlayback based on the presence of a
digital video channel, not whether a frame was actually decoded/drawn.
Window::render marks content dirty even if the dirty-rectangle list is empty
when that flag is true. Both editions contain a paused DUMMY.MOV, and the
French script calls updateStage frequently. Whether this explains the
observed redraws needs measurement.

Opt-in `JOTOFIX_EMPTY_VIDEO_REDRAW_TRIAL=1` skips only that empty
invalidation on the window's own surface, in a normal non-forced render
without debug/IMGUI drawing. RenderChannel records actual drawn damage.
The trial does not clear pending dirty state, skip widgets, change video
decoding, movieTime, input, cursor scripts, palette, timing or the draw call.
The new probe sites are window.render.videoNoDamage (both modes) and
window.render.skipVideoNoDamage (trial only). The original behavior is
retained when the variable is omitted.

## Validation

Patch application checked against the pinned engine and previous patched
window.cpp snapshot. Linux build and runtime testing pending.

Compare the French slow cursor at rest and in motion on the same screen,
with JOTOFIX_CURSOR_PROBE=1, with and without the new variable, and no
JOTOFIX_WINDOW_BLIT_TRIAL. Check video playback including transitions,
menus, and EN 2.01 before acceptance. Do not merge until validated.
