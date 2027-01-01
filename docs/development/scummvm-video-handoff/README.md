# Director video presentation after a QuickTime move

Local review candidate for [ScummVM d7d3aece](https://github.com/scummvm/scummvm/tree/d7d3aecee928ca91e3fa7f332bc06ef676f27c52), prepared on 2027-01-01. The patch is outside the JOTOFix build series. No upstream submission has been made.

## What the player sees

In the English Windows 2.00 edition of Jewels of the Oracle, the still picture from the start of a move can briefly reappear between the end of a QuickTime clip and the destination view. A useful route is the return from the Connections entrance to the well through the corridor. The two consecutive clips are FRM_PUZZ.MOV and CORREND.MOV. A second route starts with a right turn upon entering the well room (W1WH2.MOV).

The script can remove the movie sprite, refresh the stage several times and only then install the destination bitmap. The window manager composites all windows, so a redraw requested from another window can also show the old scene. The end of an engine iteration does not establish that the destination has been rendered.

## Evidence from JOTOFix

- Windows build 177 had 29 recorded handoffs. 22 released at the main loop boundary and 7 on a replacement bitmap. These counts describe render decisions. The logs do not record the pixels shown to the player.
- In Windows build [179](https://github.com/legluondunet/JOTOFix/commit/19fe0691a657c4829a6d267aa4ff3d8aa00e2c53), the tester saw no flash on the tested route. Of 13 handoffs, 12 ended on a replacement bitmap and one when another video started. Four skipped a main-loop composite. None reached the timeout.
- The transition from FRM_PUZZ to CORREND released at the loop boundary after 4 ms in the first session and on video start after 25 ms in the second. Elapsed times include script work. They are not a fixed delay. The sessions took different routes. The second did not include W1WH2.

## Port to ScummVM

Upstream has different video and window handling from the JOTOFix base. This candidate uses the existing Director quirk table to restrict activation to jewels1, Windows game data, English, v2.00. The host OS is independent of the detected game platform. The French 2.00 and English 2.0.1 editions use CatPlayer and CMV containers. That player draws into the window surface and does not arm this guard.

- Watch a rendered QuickTime channel at natural completion or a script stop. Avoid a zero-rate rewind that could queue a first-frame preview.
- Keep the rendered movie-space rectangle and each channel's last rendered cast ID. A pending assignment, small overlay or foreign window does not qualify as a replacement. A rendered covering bitmap must have changed. A covering video can also resume or replace the old clip.
- Check the normal compositor and the periodic window redraw in Lingo::execute. Keep the pending redraw during the gap. Scripts, event handling and screen updates continue. The patch leaves game scripts and the updateStage handler intact.
- Cancel on an explicit transition in the owner, a movie change, a hidden or closed window, or expiry. Paused frames remain presentable. For a missing image, the fallback starts at the first deferred composite and releases on the first draw attempt at or after 100 ms. There is no sleep.

One pending owner is tracked. Because the window manager composites the entire desktop, an unrelated window can also wait during the gap. A deliberate return to the same backdrop, an in-place bitmap edit or a replacement assembled from smaller sprites can hit the timeout. The time limit is a compatibility heuristic. Other games keep normal presentation.

## Reproduce the isolated test

From this directory, with a clean ScummVM source checkout at the revision above, run

```sh
python3 check.py /path/to/scummvm
```

The check uses Git, Python 3 and a host C++11 compiler (CXX_FOR_BUILD or c++). It copies just the relevant source files to a temporary directory, tests the stock control, applies [the patch](director-video-handoff.patch), checks reverse applicability and runs the same simulated gap plus regression cases. It never writes to the supplied checkout.

The test compiles extracted Director methods and the periodic presentation branch with minimal stand-ins for the decoder, score and display. It covers the opt-in rule, partial overlays, stale cast IDs, pause, stop at EOF, consecutive clips, ownership, hidden video, loop, preview, fallback and unsigned clock rollover. It cannot establish that the symptom occurs on an unmodified ScummVM installation.

## Local checks on 2027-01-01

The control exposed the departure scene in the simulated gap. The candidate passed the regression cases and 666 combinations of redraw source, delivery time (0 through 110 ms) and clock start. The same test passed with AddressSanitizer and UndefinedBehaviorSanitizer on Linux, with leak detection disabled. All six modified translation units compiled with GCC 14.2, C++11 and the reference headers using a minimal local POSIX configuration. A relocatable link resolved the new functions. A full ScummVM application build and gameplay comparison remain pending.

## Before upstream submission

Build and play an unmodified and patched ScummVM from the same revision using locally owned game data. Check both routes above, pause and skip, menu responsiveness and deliberate returns to the same picture. Compare the CMV editions and an unrelated Director game with a visible video. Only the JOTOFix implementation has received a Windows gameplay check. This directory contains no game assets or private logs.
