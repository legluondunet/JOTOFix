#!/usr/bin/env python3
"""Check the exact production guard in isolation; pass patched window.cpp."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

source = Path(sys.argv[1]).read_text()
guard = re.search(
    r'#ifndef USE_IMGUI\n(?:(?:\t\t//[^\n]*\n)+)'
    r'\t\tif \(dirtyRects\.size\(\) == 0 && _currentMovie->_videoPlayback &&\n'
    r'\t\t\t\t!g_director->_debugDraw && blitTo == _window->getSurface\(\)\)\n'
    r'\t\t\treturn false;\n#endif', source
)
assert guard, 'The production guard is missing or changed'
harness = r'''
#include <cassert>
#include <vector>
#include <cstdio>
struct Movie { bool _videoPlayback; };
struct Director { bool _debugDraw; };
struct Window { int surface; int *getSurface() { return &surface; } };
bool invalidate(bool forceRedraw, bool damage, bool video, bool debug, bool external) {
    std::vector<int> dirtyRects(damage ? 1 : 0);
    Movie movie{video}; Movie *_currentMovie = &movie;
    Director director{debug}; Director *g_director = &director;
    Window window{}; Window *_window = &window;
    int externalSurface; int *blitTo = external ? &externalSurface : _window->getSurface();
    if (forceRedraw) {
        return true;
    } else {
''' + guard.group(0) + r'''
        // The pre-existing non-video no-damage check.
        if (dirtyRects.size() == 0 && !_currentMovie->_videoPlayback)
            return false;
    }
    return true;
}
int main() {
    for (unsigned i = 0; i < 32; ++i) {
        bool forced = i & 1, damage = i & 2, video = i & 4,
             debug = i & 8, external = i & 16;
        bool expected = forced || damage;
        if (video) {
#ifdef USE_IMGUI
            expected = true;
#else
            expected = expected || debug || external;
#endif
        }
        assert(invalidate(forced, damage, video, debug, external) == expected);
    }
    puts("32 render policy cases passed");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / 'test.cpp'
    path.write_text(harness)
    for defines in ([], ['-DUSE_IMGUI']):
        exe = Path(tmp) / 'test'
        subprocess.run(['c++', '-std=c++11', *defines, str(path), '-o', str(exe)], check=True)
        subprocess.run([str(exe)], check=True)
