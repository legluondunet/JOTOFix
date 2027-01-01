#!/usr/bin/env bash
# Copy the actual MinGW runtime dependencies of this development build.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
dest="$root/build/engine"
binary="${1:-JOTOFixEngine.exe}"
declare -a pending=("$dest/$binary")
test -f "${pending[0]}"
declare -A seen=()
while (( ${#pending[@]} )); do
    binary="${pending[0]}"
    pending=("${pending[@]:1}")
    while IFS= read -r dll; do
        key="${dll,,}"
        [[ -z "${seen[$key]+x}" ]] || continue
        seen["$key"]=1
        # Windows system DLLs are supplied by Windows, not redistributed.
        candidate="$(find "${MINGW_PREFIX:-/mingw64}/bin" -maxdepth 1 -iname "$dll" -print -quit)"
        if [[ -n "$candidate" ]]; then
            cp "$candidate" "$dest/"
            pending+=("$dest/$(basename "$candidate")")
        fi
    done < <(objdump -p "$binary" | awk '/DLL Name:/ {print $3}' | tr -d '\r')
done
