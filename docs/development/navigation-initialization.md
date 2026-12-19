# Director 4 navigation initialization investigation

Windows 11 revision e7f5ffb completed two sessions with exit code 0, but one
logged an undefined initNavigation handler in cipher/navload.dxr, score
script 4, enterFrame, PC 5. Earlier revision 004ebaa had a count() type
failure (integer instead of list), which has not yet been reproduced with
the new diagnostic. These issues are not proven to have a shared cause.

The user's local decompilation (168 Lingo scripts) confirms that NAVLOAD's
movie script 1 initializes global state, builds puzzle/oracle lists and
requests NAVIGATE when starting a new game. Both NAVLOAD and NAVIGATE have
a frame script 4 calling initNavigation; only NAVIGATE defines the handler
in its movie script 1 in the supplied scripts. This suggests an event or
movie-transition ordering issue, not a missing implementation of the
handler. The correct ordering needs verification, particularly with saved
games and intro interruption. No original scripts or game data are
redistributed.

Add targeted diagnostics to normal warning output: navigation startMovie
dispatch begin/return and, on failed initNavigation lookup, current movie,
cast scope, current/next frame, frozen script and recursion counts, pending
movie switch and play state. Preserve the existing count argument/stack
probe. Do not inject a handler, coerce integer values into lists or skip
game events before confirming the cause.

## Linux gameplay regression, 2026-12-14

Revision 9a58d7a: fresh ISO installation, all 187 files verified, six
embedded resources restored, PipeWire stream and original icon initialized.
Navigation startMovie dispatch returned for NAVLOAD (0 frozen states) and
NAVIGATE (1 and later 2 frozen states); neither investigated error was
reproduced. Engine exit status 0. The tester reported no observable
malfunction. These results validate the tested Linux session, not an
exhaustive puzzle or saved-game compatibility claim. Retain the probes;
do not change Lingo semantics without a reproducible failure.
