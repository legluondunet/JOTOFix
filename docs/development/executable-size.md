# Executable size audit

The Windows baseline e7f5ffb measured 247,421,560 bytes unstripped and
91,522,048 bytes stripped; its runtime artifact was 75,236,996 bytes.
The six embedded free engine resources total 14,274,208 bytes in the
pinned source revision a865e9a. Retain them until their use and licensing
are verified; the balance is not yet attributed to particular modules.

First measure the existing Linux build before and after stripping a copy,
including section sizes. The manual workflow already strips Linux and
reports section sizes, with Windows debug artifacts disabled by default.
No fresh build is needed for the baseline measurement. Compare section
sizes before considering size-oriented compiler options, dead-section
elimination or lossless resource packing. Keep codecs, fonts, original
icon, logging and single-executable behavior intact. Any optimization
must pass the existing smoke tests and targeted gameplay regression.

## Linux manual measurement (2026-12-14)

Revision 9a58d7af: 125,858,296 bytes before stripping and 30,456,720
bytes after stripping a copy (75.8% reduction). Section sizes after
stripping: .text 10,677,202 bytes, .rodata 16,080,464 bytes.
The six embedded resources total 14,274,208 bytes, a plausible major
contributor to .rodata, but section attribution still needs confirmation.
The subsequent gameplay log ends with engine_exit=exit status: 0; the
log alone does not distinguish the stripped binary from the original.

The manual workflow now records the 40 largest named read-only symbols
before stripping Linux, asserts that stripping decreases file size, and
can upload the full unstripped executable separately only when
`debug_symbols` is enabled. This symbol list is a partial attribution:
unnamed constants, padding and some other data are not represented.
Ordinary packages remain stripped regardless of the diagnostic option.

## Resource packing audit without a build

At the pinned revision the source files have these sizes (bytes):

| Asset | Bytes |
| --- | ---: |
| classicmacfonts.dat | 626,103 |
| macgui.dat | 65,656 |
| fonts.dat | 6,449,829 |
| translations.dat | 3,722,762 |
| gui-icons.dat | 3,315,855 |
| scummremastered.zip | 94,003 |
| Total | 14,274,208 |

Select `platform: audit` in Build JOTOFix to measure lossless zlib and xz
packing of the six pinned files. No compiler, SDL build or artifact upload
is involved. Results appear in the workflow summary. Each encoding is
round-trip checked; files that do not benefit from compression count at
their original size. The totals exclude decoder and metadata overhead.

Alternatively run `python3 tools/audit-runtime-assets.py` from the repository
with an existing build/director-source checkout, or pass `--fetch` to read
only the six files from the pinned upstream revision.

No runtime packing is implemented yet. Prefer zlib if its savings warrant
packing, since the current engine already uses zlib. Do not remove any
resource or introduce another runtime dependency merely to reduce size.

## Targeted translation packing prototype

Inspection of the pinned bytes confirmed that five of the six assets are
ZIP containers. Only translations.dat is not a ZIP. A greedy LZ77 estimate
using fixed DEFLATE Huffman code lengths gave 1,470,681 bytes for a zlib
stream, compared with 3,722,762 bytes originally. This is an estimate,
not a measured zlib output or final executable size.

The prototype packs only translations.dat with Python zlib level 9 at
build time, prepends its little-endian 32-bit original length, and decodes
using the existing zlib dependency. The other five assets are unchanged.
The cache file remains byte-identical to the pinned source. Integrated
Rust tests check exact restoration, repeat startup, repair of damaged
cache files, and rejection of truncated, corrupt or invalid-size streams.
The original uncompressed translation resource is included only in tests.
Linux and Windows CI builds and gameplay validation remain pending.


## Linux packed-resource baseline (build 29)

CI run 49887995760, revision 91c17679c5d5a9de433aa49ed428f5d7a3f0d327:
unstripped 123,388,232 bytes; stripped 27,986,832 bytes; archive
18,036,790 bytes. Translation packing reduced 3,722,762 bytes to
1,250,551 bytes. All 22 integrated tests and 20 standalone tests passed.
A Linux game session with this revision reported six embedded runtime
assets, zero restored assets (existing cache), and a clean engine exit.
Full gameplay and Windows regression coverage are not implied by this log.

## ELF dead-section elimination experiment

The opt-in JOTOFIX_GC_SECTIONS=1 mode appends -ffunction-sections and
-fdata-sections to the configured engine CXXFLAGS and -Wl,--gc-sections
to LDFLAGS. It is restricted to integrated Linux builds. It leaves the
configured optimization level, features, SDL build, resources and Rust
profile unchanged. Use a clean engine build directory for comparisons.
Compare stripped size with build 29; require all automated tests and
gameplay regression checks, including video, sound, navigation, puzzles,
save/load and clean exit. Do not enable by default until validated.


### Measured results (build 30)

CI run 49908771714, revision 940762e77ee2e7424c679b3bb47ca29cbcf4af36:
unstripped 122,858,448 bytes; stripped 27,101,584 bytes; archive
17,678,084 bytes. Compared with build 29, the stripped executable is
885,248 bytes smaller (3.16%) and the archive is 358,706 bytes smaller
(1.99%). All 20 standalone and 22 integrated tests passed. CI logged
the experimental flags and passed the stripped executable smoke tests.

The submitted Linux gameplay log for this revision shows successful
startup, navigation and exit status 0. Three Unknown the sprite id type:
VOID warnings appear in this session but not in the submitted build 29
session. Different gameplay paths prevent attributing them to the
linker flags. No visual or audio regression assessment is available
from the log alone. Keep the experiment opt-in pending gameplay feedback.


### Linux gameplay validation

The tester reported no visual or audio malfunction with build 30.
Retain build 30 as the Linux gameplay-validated comparison baseline.
This does not constitute exhaustive coverage of every puzzle or Windows.

## C++ size optimization experiment

JOTOFIX_OPTIMIZE_SIZE=1 appends -Os to the configured engine CXXFLAGS
after configure, restricted to integrated Linux builds. Keep the
GC sections experiment, zlib packing, Rust profile, dependencies,
features and strip packaging unchanged for a controlled comparison.
This is opt-in: compare with build 30 (27,101,584 bytes stripped).
Require automated tests and gameplay checks, especially responsiveness,
video playback, audio and navigation, before adopting the new setting.


### Measured results (build 31)

CI run 49984554376, revision 85c6b7437b7bb557561aad7799416e54c67bd182:
unstripped 105,903,608 bytes; stripped 24,796,304 bytes; archive
16,732,647 bytes. The stripped executable is 2,305,280 bytes smaller
than build 30 (8.51%). All 20 standalone and 22 integrated tests passed.
The tester reported no slowdown, stutter or other malfunction.
Retain build 31 as the Linux gameplay-validated comparison baseline.
Windows and exhaustive puzzle coverage remain pending.

## C++ link-time optimization experiment

JOTOFIX_CPP_LTO=1 appends -flto=2 to the configured engine CXXFLAGS
and -Os -flto=2 to LDFLAGS. This is restricted to integrated Linux
builds with the C++ size optimization enabled. Keep the existing
GC sections, zlib packing, Rust profile and SDL configuration unchanged.
Compare against build 31 using a clean build directory. Require successful
automated tests, executable smoke checks and gameplay regression checks.
LTO can increase linker memory use or build time, and its size benefit
must be measured rather than assumed. Do not enable by default until
validated.


### Measured results (build 32)

CI run 50065093619, revision 02402a591109f6321caf8a42a32e91ea12427d16:
unstripped 96,118,240 bytes; stripped 23,983,600 bytes; archive
16,485,259 bytes. Compared with build 31, the stripped executable is
812,704 bytes smaller (3.28%) and the archive is 247,388 bytes smaller
(1.48%). CI logged the LTO, -Os and GC sections settings. All 20
standalone and 22 integrated tests passed, including packaged runtime
smoke checks. Gameplay validation is pending. The total reduction
relative to the original 125,858,296-byte Linux executable is 80.94%.
Keep build 31 as the validated reference until gameplay feedback.


### Linux validation and consolidation

The tester explicitly validated build 32 (no reported regression).
Its gameplay log records normal startup, navigation and exit status 0.
The validated Linux CI configuration retains strip, zlib packing,
GC sections, -Os and C++ LTO. This validation is not exhaustive
coverage of every puzzle or hardware configuration.

## Windows size optimization experiment

Windows CI run 49531712682 with translation packing produced an
89,047,040-byte stripped executable (244,948,240 bytes unstripped),
compared with the previous 91,522,048-byte stripped reference.
All 22 integrated tests passed. Windows gameplay validation of that
packed build is not recorded.

Extend the opt-in GC sections and -Os flags to integrated static MinGW
builds, retaining required codecs, dependency checks, original icon,
zlib packing and strip. Enable both flags in the Windows CI job for
this experiment, but keep C++ LTO disabled on Windows pending separate
validation. Compare against the packed Windows baseline above.
Do not treat Linux gameplay results as Windows validation.


### Measured results (build 33)

CI run 50074209142, revision 31b2600fb71949bbb2bf34da73cacbe4891fced4:
unstripped 234,680,133 bytes; stripped 85,752,320 bytes; archive
73,861,547 bytes. Compared with the packed Windows baseline, the
stripped executable is 3,294,720 bytes smaller (3.70%). All 22 integrated
tests passed, as did the packaged executable smoke tests and system DLL
import checks. The tester independently measured 85,752,320 bytes.
A Wine session with this revision reports normal startup, WASAPI audio
initialization, Xbox 360 controller detection, navigation and exit code 0.
Subjective audiovisual/gameplay validation and native Windows regression
testing are still pending. Inspect the PE section report before attempting
further size reduction; the Linux/Windows size difference is not yet
attributed to individual components.


## Windows PE resource trimming experiment

Build 33 PE inspection: .rsrc 58,077,240 bytes (67.73% of the
85,752,320-byte stripped executable), .text 11,341,696 bytes,
.rdata 15,155,520 bytes. The large size is primarily resource data.
The integrated launcher restores six Rust-embedded assets and passes
the cache as --extrapath and --themepath. Remove their duplicate
Win32 FILE declarations and fonts-cjk.dat (not embedded on Linux)
only in opt-in integrated static Windows builds. Leave all source
asset files, font rendering, the six embedded assets, manifest,
version metadata, icons, and unrelated PE resources unchanged.
Report the individual omitted resource sizes and post-strip PE
resource directory. Compare against build 33. Require clean cache
restoration and gameplay checks, especially text and dialogs.
This is experimental, not native Windows gameplay validation.


### Measured results (build 34) and gameplay blocker

CI run 50088175900, revision 79b3987f341bb2e14c77bf0732f0c7dba9cb3a04:
unstripped 182,127,941 bytes; stripped 33,200,128 bytes; archive
23,890,596 bytes. CJK fonts alone accounted for 38,277,312 bytes.
All 22 integrated tests passed. Wine gameplay reported a fatal Lingo
error in cipher/stone_29.dxr: b_getAt index 0 of 38, called from
spriteToObj -> moveTilePos -> moveTileVert -> doYourThing -> pressArrow
-> mouseDown (listed here from callee to caller). Three warnings
"Can't thaw a Lingo state in mid-execution, ignoring!" preceded it.
Exit code 1. Earlier warnings about missing cast members also occurred.
The causal relationship with resource trimming is unknown. Reproduce
the same puzzle and action with build 33 or Linux build 32 before
attributing it to the resource change. Do not mask the invalid index
or merge the trimming experiment before investigating the regression.


### Cross-platform reproduction of stone_29

The same fatal error was reproduced on native Linux build 32
(02402a591109f6321caf8a42a32e91ea12427d16), without Windows PE trimming.
This time moveTileHoriz called moveTilePos -> spriteToObj -> getAt
(index 0 of 38); one thaw-in-mid-execution warning preceded the error.
Exit status 1. PE trimming is therefore not a prerequisite for this
failure; the root cause remains unknown. Investigate sprite/object
lookup, missing cast members, and Lingo state scheduling separately.
Do not globally change invalid list index handling. The resource
optimization is not independently gameplay-validated yet.
Diagnostic: use the existing Director debugger commands
backtrace, scriptframe, var, disasm 4:spriteToObj,
disasm 4:moveTilePos and disasm 3:moveTileHoriz, or inspect the
user's original stone_29.dxr locally; do not commit original game data.


### Original stone_29 bytecode analysis

Local inspection of the supplied 848,686-byte RIFX/MV93 movie confirmed
that spriteToObj indexes spriteObjList directly using the supplied sprite
number. moveTilePos reads the source cell via setTilePos(point, "Get"),
clears that cell to zero, writes the stored value at the destination,
and uses spriteToObj(storedValue) to update the object's grid location.
The movement planning functions explicitly treat zero as an empty cell.
The failing index therefore comes from an empty source cell at commit
time; the underlying cause (stale planned coordinates, reentrant input,
or another grid/state inconsistency) remains unproven.
An opt-in Linux-only CI experiment traces movement handlers, grid reads
and writes and sprite lookup arguments in stone_29.dxr. No gameplay
logic or game assets are changed. Do not commit the original DXR file.


### Build 35 trace: first grid/object divergence

The native Linux build 35 trace (8cea5b6) contains 119 movement
handler calls. In call 117 (one-based numbering, log line 15674),
sprite 4 at (11,7) requests a positive vertical move. Planning reads
sprite 7 at (11,8), then an empty (11,9). No moveTilePos is called.
The next input starts from an internal location of (11,8), although
sprite 4 is still stored at (11,7) and sprite 7 at (11,8) in the grid.
Call 118 moves sprite 7 from (11,8) to (11,9). Call 119 moves it
again to (11,10), then attempts to move the now empty (11,8).
The resulting spriteToObj(0) triggers the original fatal getAt error.
The first divergence is consistent with the script's early assignment
of myGridLocation before animation and its late grid commit, but the
cause of the incomplete movement is not yet established. No nested
movement is visible in the existing trace.

The next diagnostic build suppresses repetitive full grid dumps,
records moveList/pointList counts and final locals at movement frame
disposal, and records interpreter interruptions and nested execute
calls during movement. It does not change script semantics or silently
ignore the invalid list index.


### Build 36: interpreter state changes during periodic event poll

The Linux trace for revision 95b71bd (6516 lines) captures the actual
state change at line 6397: periodic system event processing changes
the active Lingo state, pc 671 -> 0 and stack depth 7 -> 0, without
abort, freeze or playdone flags. Three thaw-in-mid-execution warnings
follow. The resumed horizontal movement plans [point(10,11),
point(11,11)] but reads zero from (11,11) at commit, then crashes at
spriteToObj(0). This establishes an event-poll related interruption,
but the specific event and state transition mechanism remain unknown.

Trial 3 defers periodic system event dispatch in Lingo::execute only
when stone_29.dxr is active and moveTileVert or moveTileHoriz is on
the current call stack. Events are not explicitly drained or dropped;
the existing screen refresh, widget update and timing are preserved.
The original event polling resumes outside the movement. Existing
diagnostics remain active. This is a targeted scheduling experiment,
not a verified general Director fix. Test rapid and slow moves,
held controls, blocked moves, leaving/reentering and completing the
puzzle. No original DXR is modified.


### Build 37: successful native Linux event-deferral session

Revision 2c70fad1e06eb3ccc04b30d2ec6f0df29450063a, run 50115001090.
The 9,161,447-byte gameplay log contains 188,630 lines:
1,696 horizontal and 1,651 vertical movement handler entries, 3,347
normal movement frame pops, zero aborting pops, 419 moveTilePos calls,
274 periodic event deferral messages, zero poll-changed, interrupted
interpreter, nested execute, invalid list index or fatal ERROR messages.
The game returned to navigate.dxr and exited with status 0.
Ten existing thaw-in-mid-execution warnings remain; this trial does
not establish a general fix for Lingo state scheduling. Counts include
blocked movement attempts and do not imply puzzle completion.
Await tester confirmation of puzzle completion, controls and animation
quality before removing diagnostics or merging the targeted trial.


### Build 38: generic state ownership investigation

Tester reports visible changes to animation cadence, responsiveness and
occasional stutter with build 37. The deferral is therefore a temporary
workaround, not a release fix. The corresponding upstream master
implementations of Lingo::execute, Window::processSysEvent,
Window::moveLingoState and Score::processFrozenScripts have the same
relevant code paths. Stock ScummVM reproduction remains unconfirmed.

Mode 4 restores ordinary periodic event processing and replaces verbose
stone-specific movement logs with generic state ownership diagnostics:
poll entry owner consistency, poll state/PC/depth transitions, window
event routing/restoration, state switches, moves, freezes and refused
thaws. Pointer values are diagnostic identities only; former state
pointers are not dereferenced. This should distinguish a preexisting
window/state mismatch from an actual state transition during dispatch.
No change to the original game data or Lingo execution policy is intended.
Only Linux CI is requested. Compare the next failure with build 36
and the visible behavior with build 37 before proposing an upstream fix.


### Build 38: cross-window input reentrancy

Both Linux test sessions (90f1bb2) reproduced the fatal spriteToObj(0)
failure and exited with status 1. They recorded respectively 3 and 6
unexpected poll transitions, each paired with an event restoration
mismatch on event type 4 (Common::EVENT_LBUTTONDOWN). The previous
window was restored but its current Lingo state had changed and
the observed stack depth fell to zero. Eight pre-poll ownership
mismatches were also recorded in each session. No refused thaw was
recorded in either session. This points to cross-window synchronous
input dispatch while an outer interpreter invocation is active.

Trial 5 keeps regular event polling, display updates and timing.
A scoped interpreter-wide execution depth prevents synchronous
input-handler dispatch while any Lingo::execute invocation is
active, even when an event temporarily selects a different window
with an empty stack. Movie::processInputEvent still queues input;
Lingo::processEvents also guards input dispatch at its entry.
Normal score processing can consume queued events afterwards.
Non-input event dispatch is unchanged. No game-specific test,
timing change, or original data modification is used. Retain
anomaly logging and report when cross-context input is queued;
reduce ordinary state-operation log verbosity. This is a generic
experimental fix; verify the puzzle, responsiveness, transitions,
saves and other Director behavior before merging or proposing upstream.


### Build 39: cross-context input guard first gameplay result

Native Linux revision 3df98425f36187a561d7d9f34ad191b0c001249d
(run 50125422503). Log JOTOFix(20261217-183358).log, 287 lines:
106 cross-context input deferral messages (LEvent 25: 84; 23: 14;
22: 6; 24: 2), no fatal ERROR or invalid list index, navigation
resumed and engine exit status 0. No mouse-down restoration failure
like those in build 38 was recorded. However, 17 pre-poll owner
mismatches, one refused thaw and one poll transition remain.
At lines 270-272, while leaving the puzzle, EVENT_MOUSEMOVE (3)
restored a different Lingo state, pc 122 -> 0, depth 4 -> 0,
matchedBefore=0, matchedAfter=1. This indicates a preexisting
window/state ownership mismatch distinct from the guarded immediate
input dispatch path. Do not claim a complete generic fix or upstream
reproduction yet. Await tester feedback on animation/controls and
puzzle completion. Keep the trial unmerged.

Tester confirms build 39 was fluid and everything appeared normal. No
visible side effects were reported. Puzzle completion was not explicitly
confirmed. Keep the cross-context input guard as the validated candidate;
continue investigating the residual ownership mismatch separately.


### Build 40: paired cross-window event context selection

Retain the build 39 input guard unchanged. Trial 6 tests a separate
hypothesis in Movie::processEvent and Movie::broadcastEvent: selection
of the target window and restoration of the previous window previously
did not explicitly synchronize Lingo's active state. For cross-window
dispatch only, when the entry state matches the saved window's current
state and the target has an empty call stack, synchronize on entry
and again after restoring the saved window. Do not copy, overwrite
or move a busy target state; leave other cases unchanged and record
a skipped-sync diagnostic. No raw saved state pointer is restored.
Log synchronized events, skipped cases and the existing owner/poll
anomaly diagnostics. The validated mode 5 remains available as an
independent baseline. This is a conservative experimental change,
not yet a complete fix for nested event scheduling; test startup,
navigation, puzzle movement, leaving/reentering and save/restore.


### Build 40: clean cross-window context trace

Native Linux revision 01c1adaee02d4d312e27c1a8c6d103b3f380be41
(run 50128881230). Log JOTOFix(20261217-185309).log, 304 lines,
20,504 bytes. 177 cross-context input deferral messages (LEvent
25: 169; 24: 7; 22: 1), ten successful event context synchronizations
(LEvent 3: 4; 11: 2; 13: 2; 9: 2), no skipped synchronizations,
no pre-poll ownership mismatches, unexpected poll transitions, event
restore mismatches, refused thaws, invalid list indices or fatal
ERROR messages. Navigation resumed and engine exit status was 0.
This supports the paired-context-selection hypothesis in the tested
session. Session lengths and event counts differ, so this is not a
proof of complete correctness. Subjective build 40 gameplay
validation, puzzle completion, save/restore and stock ScummVM
reproduction remain unconfirmed. Keep the two changes separately
reviewable before removing diagnostics or proposing upstream.


Tester confirms build 40 is as fluid and stable as build 39, with
no reported visible regression. Both changes are accepted for JOTOFix
gameplay in the tested Linux session.

### Build 41: clean integration candidate

Extract the tested behavioral changes as two independent patches under
engine/patches. Apply both by default to the pinned Director checkout
on all platforms. Remove the stone29 trial modes and their temporary
diagnostic instrumentation; retain the existing unrelated JOTOFix
logging and runtime changes. The first patch queues input while any
interpreter execution is active; the second pairs cross-window event
selection with state synchronization only when the caller state matches
and the target call stack is empty. The clean build must be retested
before merging. Windows and unmodified upstream ScummVM reproduction
remain outstanding; the issue draft is not a submitted upstream report.


### Build 41: clean Linux integration test

Revision 2b443f5116ce54050aca780f64e9c0023d3531b1, run 50133088508.
Linux CI succeeded, both Director patches confirmed active, 20
standalone and 22 integrated tests passed. Stripped executable size
23,983,600 bytes (unchanged from build 32); unstripped 96,122,832 bytes.
Native Linux log JOTOFix(20261217-191314).log: 117 lines, 7,964 bytes,
187 verified game files, six embedded assets, normal audio startup,
navigation resumed after the puzzle, no fatal error, invalid list
index or refused thaw, and exit status 0. Temporary traces are absent
as intended, so their absence does not itself prove state consistency.
Proceed to a single Windows build with both patches and existing
resource trimming/size optimizations. No upstream submission or merge.


### Builds 42–43: Windows clean integration

Build 42 (run 50135598338) failed before compilation when the external
Lingo patch did not apply on Windows. Build 43 normalizes patch line
endings and disables automatic CRLF conversion for the pinned source
checkout. Revision 4f0593ce84743a7da0cf4fe474ffcbd6d975e6d5,
run 50180789107: Windows CI succeeded, both Lingo patches confirmed
active, 22 integrated tests passed. Stripped executable 33,200,640
bytes (+512 versus build 34); unstripped 182,137,629 bytes; compressed
artifact 23,890,295 bytes. Linux and audit jobs were skipped.

Wine test log JOTOFix(20261217-233213).log (155 lines): correct revision,
187 verified game files, six embedded assets, PS4 controller, WASAPI
audio stream started, navigation resumed after puzzle-related warnings,
two negative Message dialog responses, exit status 0. No out-of-bounds
getAt, missing builtin return, refused thaw, non-SoundCastMember or
fatal Lingo error recorded. This confirms a successful runtime smoke
session under Wine, not full-game validation or native Windows testing.
The tester subsequently confirmed no graphical or audio malfunction and
no slowdown during the build 43 Wine session. Accept build 43 for the
tested Wine gameplay conditions. Native Windows validation, affirmative
save/restore on this build and full-game coverage remain outstanding.
No merge or additional build.


### Build 44: Windows C++ LTO trial (failed)

Revision 34808b6afb2b8000d784b453b899614887e81e9a, run 50188385635.
Both Director patches applied and all 22 integrated tests passed. GCC
16.2.0 (MinGW) reported multiple definitions of C++ virtual tables and
thunks during the LTO link, followed by an internal compiler error in
binds_to_current_def_p (symtab.cc:2611, GIMPLE dse pass) while compiling
TextCastMember::importStxt. No executable/artifact produced. Do not mask
the duplicate definitions or change Director code solely to work around
the compiler. Retain build 43 as the tested Windows reference and disable
Windows C++ LTO in the next trial; Linux LTO remains unchanged.

### Next trial: size-oriented static SDL3

Use CMake MinSizeRel for the pinned Windows SDL3 static library instead
of Release. Keep all SDL subsystems, runtime assets, Director flags,
Rust configuration and system DLL checks unchanged; measure the SDL3
static archive and final executable. This is a separate experiment,
not a validated improvement. Preserve build 43 until acceptance, subject
to the existing artifact expiration policy.


### Build 45: Windows SDL3 MinSizeRel trial

Revision 174d0f6decb2a5f8353bb0992126429e459b322a, run 50190115291.
Windows CI succeeded; both Director patches applied and 22 integrated
tests passed. SDL3 static archive: 4,601,812 bytes. Final executable:
180,755,489 bytes unstripped and 31,696,384 bytes stripped, saving
1,504,256 bytes (4.53%) versus build 43. Compressed artifact: 23,231,637
bytes, saving 658,658 bytes (2.76%). Windows C++ LTO remains disabled.
Wine log JOTOFix(20261218-002950).log: correct revision, 187 verified
files, six embedded assets, PS4 controller, WASAPI stream started,
return to navigation, negative Message dialog response, exit status 0.
No fatal Lingo errors or refused thaw recorded. The tester subsequently
confirmed no difference in fluidity, responsiveness, sound or video
playback compared with build 43. Accept SDL3 MinSizeRel for the tested
Wine gameplay conditions and use build 45 as the new Windows reference.
Native Windows behavior, full-game coverage and affirmative save/restore
remain outstanding. No merge or additional compilation.


### Next trial: optional graphical debugger omission

Build 45's PE resource directory lists FONTS-IMGUI.DAT at 4,000,965
bytes, SHADERS.DAT at 657,234 bytes, ACHIEVEMENTS.DAT at 249,239 bytes,
and HELPDIALOG.ZIP at 207,764 bytes. Its configure and compiler logs
confirm the Dear ImGui graphical debugger is enabled and compiled.
The pinned configure supports --disable-imgui, and fonts-imgui.dat is
conditional on USE_IMGUI. Trial JOTOFIX_DISABLE_IMGUI=1 for Windows
player builds only, preserving ordinary --enable-debug, logs, SDL3
MinSizeRel, codecs and other resources. This deliberately omits an
optional development interface; it is not a lossless change in all
features. Keep the default build-script setting unchanged so the
graphical debugger can be enabled in future diagnostic builds. Verify
PE resources, executable size, clean startup and gameplay before
accepting. Protect build 45 as the current tested Windows reference
until validation, subject to normal artifact expiration.


### Build 46: Windows player without the ImGui graphical debugger

Revision f44d6de0cd32b76fe32d9f863fd9f6583b9711bb, run 50194010116.
Windows CI succeeded; 22 integrated tests passed. The PE resource
check confirmed the absence of FONTS-IMGUI.DAT. Unstripped executable:
161,541,864 bytes; stripped: 26,701,312 bytes, saving 4,995,072 bytes
(15.76%) versus build 45. Compressed artifact: 18,728,953 bytes,
saving 4,502,684 bytes (19.38%). Normal debug logging is retained.
Wine log JOTOFix(20261218-070807).log confirms the correct revision,
187 verified game files, six embedded assets, PS4 controller, WASAPI
audio stream, return to navigation, negative Message dialog responses
and exit status 0. The tester confirmed everything works. Accept this
as the tested Windows/Wine player reference. Native Windows and a
positive save/restore test on this specific build are not separately
confirmed by the supplied log. No merge.

### Next trial: Linux player without the ImGui graphical debugger

Build 41 (run 50133088508) also compiled the Dear ImGui graphical
debugger. Its stripped Linux executable was 23,983,600 bytes; its
compressed artifact was 16,485,519 bytes. Apply the same existing
JOTOFIX_DISABLE_IMGUI=1 configuration to Linux alone for the next CI
run. Keep static SDL3 Release, C++ LTO, -Os, section GC, codecs, assets
and ordinary debug logging unchanged. Linux ELF does not use the
Windows PE resource layout, so do not assume the same size reduction.
Measure the final executable and archive and validate native gameplay
before accepting; do not rebuild the tested Windows configuration
during this experiment.


### Build 47: Linux player without the ImGui graphical debugger

Revision 3507bc18c80429e277b319702f8a776f2129f720, run 50246255957.
Linux CI succeeded; 20 standalone and 22 integrated tests passed.
Configure and the explicit config.h check confirmed ImGui disabled,
with normal debug logging retained. SDL3 remained statically linked
and packaged startup checks passed. Unstripped executable: 88,006,136
bytes; stripped: 23,188,336 bytes, saving 795,264 bytes (3.32%)
versus build 41. Compressed artifact: 16,053,998 bytes, saving 431,521
bytes (2.62%). The native Linux gameplay log
JOTOFix(20261218-072403).log confirms the correct revision, 187
verified game files, six embedded assets, PS4 controller, PipeWire
audio startup, navigation resumed, negative Message dialog responses,
no fatal error and exit status 0. The tester confirmed everything
works. Accept builds 46 (Windows/Wine) and 47 (native Linux) as the
tested player references; the optional graphical debugger is omitted
on both CI player targets. Full-game coverage, current native Windows
validation and positive save/restore specifically on these builds
remain unconfirmed by the supplied logs. No merge or additional
compilation.

### Build 46: native Windows follow-up (2026-12-19)

The expired artifact was regenerated by rerunning only Windows job
154798260940 (new job 155814269329) in workflow 50194010116. The
revision is unchanged; replacement archive 17314195186 is
18,729,197 bytes. No additional Linux compilation or source modification.
Native Windows gameplay and the requested save/reload checklist were
confirmed by the tester. The supplied final session log
JOTOFix(20261219-144710).log confirms WASAPI startup, navigation, Message
answer 0 and exit code 0; the affirmative save/reload is user-reported.
Builds 46 (native Windows and Wine) and 47 (native Linux) are the
accepted platform references, subject to the remaining specific Linux
save/reload regression test and exhaustive puzzle/edition coverage.

### Build 47: native Linux save/reload follow-up

The tester confirmed that affirmative saving and restoration of actual
progression had already been tested successfully on native Linux. This
closes the remaining platform-specific regression check for the size
optimization phase. The affirmative test is user-confirmed; a separate
positive-answer log was not supplied. Builds 46 (Windows native and Wine)
and 47 (native Linux) are accepted for the tested reference edition and
scenarios. Complete puzzle and other-edition coverage remains open.
