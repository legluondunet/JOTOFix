# Single executable experiment (Linux)

The single-executable branch links the Rust installer static library into the
existing C++ link target. The original C++ main dispatches to Rust by default;
Rust starts the same executable with --internal-engine for gameplay. This
retains SDL main-thread initialization, independent process exit reporting,
and stdout/stderr capture. No separate engine executable is extracted or used.
The internal engine command is also available for development diagnostics.

The original ISO, game/, saves/, state/, and JOTOFix.ini layout is unchanged.
Windows is not yet integrated. The standalone Cargo binary remains a
development fallback.

CI checks the Rust and Director command paths under Xvfb, verifies the absence
of a second executable and checks the shared library dependencies. Gameplay
must still be validated. The main branch retains the previous layout.

## First integrated Linux run (2026-12-12)

Workflow 48957121361 completed successfully. User log ef606e0 confirms the
single-executable launch path, verification of all 187 files, desktop fit
fullscreen, Director startup, Message response 0 and clean exit status 0.
Other gameplay paths have not all been separately validated on this build.

## Embedded runtime assets

The integrated Linux executable now embeds the six previously packaged free
engine resource files from the pinned source checkout, using include_bytes!.
The launcher automatically restores missing or different cache files under
state/runtime-data/ and supplies that directory to the engine. Unchanged
files are not rewritten. A root runtime-data/ directory is no longer needed
or shipped. Only those six cache files are managed; original game data and
saves are unchanged. This approach preserves existing filesystem-based
Director/GUI lookups; it is not an in-memory archive. CI tests exact bytes,
cache repair and verifies that the package has no external resource directory.

## First embedded-resource gameplay validation (2026-12-12)

Workflow 48958557643 completed successfully, including integrated Rust
asset restoration/repair tests and the single-executable packaging checks.
User log JOTOFix(9).log, revision b393c46, confirms all six embedded assets
restored (runtime_assets=embedded files=6 restored=6), 187 verified game
files, single_executable launch mode, Director startup, Message response 0,
and exit status 0. No new blocking warning was reported in this session.
A second user launch (JOTOFix(10).log, same revision) confirms restored=0,
187 verified files, single_executable mode, Message response 0 and clean
exit status 0. Both first and subsequent launches are validated on Linux.
Windows integration and exhaustive gameplay validation remain pending.
