# Windows native integration experiment

The Windows x64 GNU Rust target is linked into the same MinGW C++ executable
as the Director engine. The Win32 Unicode entry point dispatches to Rust or
to the existing Director backend; the latter retains its original argument
allocation and cleanup. SDL 3.4.18 is built from the same pinned revision as
Linux and linked statically. The six free runtime assets remain embedded.

The initial development artifact may include non-SDL native dependency DLLs
from MinGW. These are packaged beside the executable and must be kept there
for tests; no MSYS2 installation should be required on the user's machine.
CI runs the packaged program with only Windows system paths. The original
ISO, JOTOFix.ini, game/, saves/ and state/ layout is unchanged.

This is an experimental branch: Windows compilation, launch, gameplay and
non-ASCII path handling require validation. Linux main is unchanged.
