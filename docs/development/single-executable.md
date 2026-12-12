# Single executable experiment (Linux)

The single-executable branch links the Rust installer static library into the
existing C++ link target. The original C++ main dispatches to Rust by default;
Rust starts the same executable with --internal-engine for gameplay. This
retains SDL main-thread initialization, independent process exit reporting,
and stdout/stderr capture. No separate engine executable is extracted or used.
The internal engine command is also available for development diagnostics.

This first stage still packages runtime-data separately. The original ISO,
game/, saves/, state/, and JOTOFix.ini layout is unchanged. Windows is not yet
integrated. The standalone Cargo binary remains a development fallback.

CI checks the Rust and Director command paths under Xvfb, verifies the absence
of a second executable and checks the shared library dependencies. Gameplay
must still be validated. The main branch retains the previous layout.
