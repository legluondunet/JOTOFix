#!/usr/bin/env bash
# Copy the actual MinGW runtime dependencies of this development build.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
dest="$root/build/engine"
declare -a pending=("$dest/JOTOFixEngine.exe")
declare -A seen=()
while (( ${#pending[@]} )); do
    binary="${pending[0]}"
    pending=("${pending[@]:1}")
    while IFS= read -r dll; do
        key="${dll,,}"
        [[ -z "${seen[$key]+x}" ]] || continue
        seen["$key"]=1
        # Windows system DLLs are supplied by Windows, not redistributed.
        candidate="$(find /mingw64/bin -maxdepth 1 -iname "$dll" -print -quit)"
        if [[ -n "$candidate" ]]; then
            cp "$candidate" "$dest/"
            pending+=("$dest/$(basename "$candidate")")
        fi
    done < <(objdump -p "$binary" | awk '/DLL Name:/ {print $3}' | tr -d '\r')
done
