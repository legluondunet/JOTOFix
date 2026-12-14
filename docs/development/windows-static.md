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
