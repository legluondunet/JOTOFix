# ScummVM upstream audit: virtual mouse input loss

Date: 2026-12-29. Upstream: scummvm/scummvm `c80d90ce493dcb82255807d5e61d9742dfe40b1c` (master at inspection time). JOTOFix patch 0089 was originally validated in Windows integration builds 134–135, with input edge traces. This audit is independent of Director and has no JOTOFix or original-game dependencies.

## Cause

- `VirtualMouse::pollEvent()` calls `g_system->warpMouse()` while the `EventDispatcher::dispatch()` loop is polling the source.
- `ModularGraphicsBackend::warpMouse()` calls `DefaultEventManager::purgeMouseEvents()` (except the existing EventRecorder direct-warp branch).
- `purgeMouseEvents()` dispatches again, then removes pending mouse movement, wheel and button events, updating left/right button state but not delivering the button edges to the engine.
- Consequently an earlier queued release can vanish before the generated virtual mouse movement is delivered. This is separate from Lingo/Director's own input queue, including ticket #17547.

## Candidate

`0089-scummvm-master-virtual-mouse.patch` is the unchanged semantic patch 0089 re-based onto the above upstream tree (4 files, 18 insertions, 1 deletion). `git apply --check`/apply succeeded. It introduces an event-source warp method in OSystem, with a default forwarding implementation for backends that do not purge, and an override in ModularGraphicsBackend that calls its graphics manager directly. Existing engine-initiated warp and EventRecorder handling are unchanged. Other OSystem implementations have not been comprehensively audited; the default forwards to their existing behavior.

## Source-level reproduction

Use an unmodified ScummVM checkout at the pinned revision, with Python 3 and a C++17 compiler:

```sh
python3 test-upstream-virtual-mouse.py /path/to/scummvm
cd /path/to/scummvm
git apply --check /path/to/0089-scummvm-master-virtual-mouse.patch
git apply /path/to/0089-scummvm-master-virtual-mouse.patch
python3 /path/to/test-upstream-virtual-mouse.py .
```

The harness extracts the production VirtualMouse poll, modular warp, default purge, queued observer and dispatcher functions. Minimal stand-ins model the graphics manager, input sources, event queue/containers, controller mapping, timing and recorder state; neither SDL nor a full ScummVM engine is linked. A generated mouse movement is identified by its event type, not a stale serial in the reused Event structure.

| Configuration | Official baseline | With candidate |
| --- | --- | --- |
| Controller release after a consumed press | Lost; only virtual move queued | Release followed by move |
| 1000 mixed input batches, standard configuration | 1000 lost/reordered; 1000 nested dispatches | 0 lost/reordered; 0 nested dispatches |
| 1000 mixed input batches, EventRecorder compiled | 1000 lost/reordered; 1000 nested dispatches | 0 lost/reordered; 0 nested dispatches |
| Stationary joystick, engine warp purge and button state, recorder's direct-warp branch | Pass | Pass |

Baseline exits 1; patched exits 0. No full official engine build or actual-device SDL test has been done on this revision. Do not claim support for all backends or upstream acceptance. Recommend an upstream-oriented native SDL/game test and review of the public interface addition before opening a PR. No changes to the active JOTOFix patch series, workflow, runtime or game files; no upstream issue/PR submitted.
