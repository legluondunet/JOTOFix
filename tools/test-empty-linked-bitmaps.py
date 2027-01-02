#!/usr/bin/env python3
"""Check the empty bitmap fallback after the external-file attempt."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / "engines/director/castmember/bitmap.cpp").read_text()
start = source.index("} else if (_initialRect.width() != 0 || _initialRect.height() != 0)", source.index("void BitmapCastMember::load()"))
end = source.index("\n\t} else {\n\t\trealId", start)
fallback = source[start:end]
program = r'''
#include <cassert>
struct Rect { int w, h; int width() const { return w; } int height() const { return h; } };
struct Surface {
	bool empty = false;
	void create(int w, int h, int) { assert(w == 0 && h == 0); empty = true; }
};
struct Picture { Surface _surface; } picture, *_picture = &picture;
struct WM { int _pixelformat = 0; } wm;
struct Engine { WM *_wm = &wm; } engine, *g_director = &engine;
struct Stream { int size() const { return 1; } ~Stream() { ++destroyed; } static int destroyed; };
int Stream::destroyed = 0;
int warnings = 0;
#define warning(...) (++warnings)
bool _loaded = false;
void load(Rect _initialRect, bool linked, bool file, bool decoded, bool embedded) {
	Stream *pic = embedded ? new Stream : nullptr;
	if (linked && !embedded) {
		if (file) {
			if (decoded) { delete pic; _loaded = true; return; }
			++warnings;
''' + fallback + r'''
	delete pic;
}
void check(Rect r, bool linked, bool file, bool decoded, bool embedded,
		bool loaded, bool empty, int warn) {
	warnings = 0;
	_loaded = false;
	picture._surface.empty = false;
	int before = Stream::destroyed;
	load(r, linked, file, decoded, embedded);
	assert(_loaded == loaded && picture._surface.empty == empty && warnings == warn);
	assert(Stream::destroyed == before + int(embedded));
}
int main() {
	check({0,0}, true,false,false,false, true,true,0);
	check({0,0}, true,true,true,false, true,false,0);
	check({0,0}, true,true,false,false, true,true,1);
	check({0,0}, false,false,false,false, true,true,0);
	check({0,0}, true,false,false,true, false,false,0);
	check({1,1}, true,false,false,false, false,false,1);
	check({0,1}, true,false,false,false, false,false,1);
	check({1,0}, true,false,false,false, false,false,1);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / ("empty.exe" if os.name == "nt" else "empty")
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-x", "c++", "-", "-o", str(target)], input=program, text=True, check=True)
    subprocess.run([str(target)], check=True)
print("Director: unresolved empty linked bitmap fallback passed")
