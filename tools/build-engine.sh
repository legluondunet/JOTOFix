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
# Reuse the already validated build options. Only Director is compiled.
./configure --disable-all-engines --enable-engine-static=director \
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
# Keep DWARF symbols in development builds for reproducible crash backtraces.
"$root/build/engine/$exe" --version
"$root/build/engine/$exe" --list-engines
