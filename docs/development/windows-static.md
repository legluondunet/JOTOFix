# Windows static dependency experiment

Based on the validated Windows 11 baseline (6ef77ef / main fb7dd92).
SDL3 and Rust were already linked statically; other MinGW libraries
could still require DLLs. Configure logs confirm FreeType2, JPEG, PNG,
zlib and SDL3 in the working Windows build. The actual dependency
inventory was not printed in the prior CI log.

The experiment sets -static for Windows compiler/linker probes and the
final executable and uses pkgconf --static to include private library
dependencies. It refuses to lose FreeType2, JPEG, PNG or zlib, lists the
PE imports, checks system-library availability, rejects packaged MinGW
DLLs and common redistributable imports, and smoke-tests the executable
outside the MSYS2 environment. It preserves package versions and license
notices. Complete corresponding source and license compliance remain
required for public release.

The goal is no application-specific DLLs in the distribution; ordinary
Windows system DLLs still provide OS services. Linux main is unchanged.
Windows game regression testing is required even if CI passes.

## First static build and distribution size

Workflow 49258231358 succeeded for both platforms. Windows retained all
required features and passed the system-DLL-only import and clean PATH smoke
tests. Its archive was 119,998,247 bytes (approximately 114.4 MiB), with debug
information still present. The next build keeps an unstripped executable in
a separate debugging artifact and strips the user-facing PE after linking.
It records before/after sizes and verifies that the DLL import list is
unchanged, then smoke-tests the stripped executable outside MSYS2. License
notices remain with the runtime. Actual size savings and gameplay are pending.

## Distribution layout

All supplied documentation, copyright notices, dependency licenses and build
reports are in docs/ on both platforms. Debug archive revision metadata is
also in docs/. CI rejects unexpected top-level runtime archive entries.
This packaging change does not move generated game configuration or saves.
