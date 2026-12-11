#!/usr/bin/env bash
# Build the pinned Director-only baseline. No installed ScummVM is needed.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
source_dir="$root/build/director-source"
mkdir -p "$root/build"
# The lock file is data, not shell code.
repo="$(sed -n 's/^repository=//p' "$root/engine/source.lock")"
revision="$(sed -n 's/^commit=//p' "$root/engine/source.lock")"
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
if [[ ! -d "$source_dir/.git" ]]; then
    git init "$source_dir"
fi
cd "$source_dir"
git fetch --depth=1 "$repo" "$revision"
git checkout --detach FETCH_HEAD
test "$(git rev-parse HEAD)" = "$revision"
# Fix the dangling global backend pointer after normal shutdown. The pinned
# upstream source may still have static strings to destroy after OSystem::destroy.
shutdown_patch() {
    cat <<'PATCH'
diff --git a/common/system.cpp b/common/system.cpp
--- a/common/system.cpp
+++ b/common/system.cpp
@@ -128,6 +128,11 @@
 void OSystem::destroy() {
+	const bool activeSystem = (g_system == this);
 	_backendInitialized = false;
 	Common::String::releaseMemoryPoolMutex();
 	Common::releaseCJKTables();
 	delete this;
+	// Static strings may outlive the backend; do not recreate a mutex
+	// through a destroyed system.
+	if (activeSystem)
+		g_system = nullptr;
 }
PATCH
}
if shutdown_patch | git apply --check; then
    shutdown_patch | git apply
elif ! shutdown_patch | git apply --reverse --check; then
    echo "JOTOFix shutdown patch does not match pinned source" >&2
    exit 1
fi
# Keep debug info in the executable itself (no unpackaged .dwo files).
# The configure probe will reject the deliberately disabled DWARF packer.
DWP=false ./configure --disable-all-engines --enable-engine-static=director \
    --disable-detection-full --enable-gif --disable-mikmod \
    --disable-cloud --disable-libcurl --disable-eventrecorder --disable-tts \
    --disable-mt32emu --disable-lua --disable-nuked-opl --disable-discord \
    --disable-sdlnet --enable-debug --enable-optimizations
case "$(uname -s)" in
    MINGW*|MSYS*|UCRT*) exe=JOTOFixEngine.exe ;;
    *) exe=JOTOFixEngine ;;
esac
make -j"${JOBS:-$(getconf _NPROCESSORS_ONLN)}" EXECUTABLE="$exe"
mkdir -p "$root/build/engine"
cp "$exe" "$root/build/engine/"
cp COPYING COPYRIGHT "$root/build/engine/"
# These upstream resources are required by the retained MacGUI and fallback UI.
mkdir -p "$root/build/engine/runtime-data"
cp dists/engine-data/classicmacfonts.dat dists/engine-data/macgui.dat \
   dists/engine-data/fonts.dat \
   gui/themes/translations.dat gui/themes/gui-icons.dat gui/themes/scummremastered.zip \
   "$root/build/engine/runtime-data/"
# Verify that the development executable still starts after packaging.
"$root/build/engine/$exe" --version
"$root/build/engine/$exe" --list-engines
