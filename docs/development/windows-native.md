# Windows native integration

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

Windows compilation, launch and the functional checklist below have passed.
Non-ASCII path handling and exhaustive puzzle/edition coverage remain open.

## Windows 11 validation (2026-12-14)

Revision 86f5d9d: user confirmed successful installation on Windows 11;
log verifies 187 original files, six restored embedded assets, integrated
launch, original icon resource 1 (32x32), Director startup and exit code 0.
Audio was inaudible. Revision 6ef77ef preserves signed 16-bit stereo mixer
input independently of the hardware format, lets SDL3 convert it, checks
stream opening/resume and corrects stream ownership on shutdown.
The user confirmed audio works. The log shows WASAPI, mixer 0x8010 at
44100 Hz stereo, hardware 0x8120 at 48000 Hz stereo, buffer 1024,
stream started and exit code 0. Asset cache reuse (restored=0) and icon
loading also succeeded. Save write calls appear in the log. The user subsequently confirmed actual
save restoration and all ten functional checks on Windows 11.

### User-confirmed functional checklist

- [x] ISO installation
- [x] Native startup
- [x] Original game icon
- [x] Music and sound effects
- [x] Video playback
- [x] 4:3 fullscreen
- [x] Alt+Tab and return to gameplay
- [x] Save progression
- [x] Restore saved progression
- [x] Clean shutdown

All ten checks passed on revision 6ef77ef. Both Linux and Windows CI builds
passed (workflow 49249625138). Linux in-game regression testing of the new
SDL3 audio and icon changes remains pending; Windows tests do not establish
complete puzzle compatibility or that all non-system DLLs can be eliminated.
