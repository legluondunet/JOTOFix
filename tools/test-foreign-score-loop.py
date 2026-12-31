#!/usr/bin/env python3
"""Exercise the actual Director foreign score-loop predicate using synthetic state."""
import os
import pathlib
import re
import subprocess
import sys
import tempfile

source = (pathlib.Path(sys.argv[1]) / "engines/director/sound.cpp").read_text()
helper = re.search(r"static bool isForeignScoreLoop\([^\n]*\) \{\n.*?\n\}", source, re.S)
live = re.search(r"static Movie \*liveSoundMovie\([^\n]*\) \{\n.*?\n\}", source, re.S)
assert helper and live, "sound ownership helper is missing"
# Check the production branch protects only zero score requests, D4+, and a
# genuinely active mixer handle (not isChannelActive, which excludes loops
# after their first iteration).
assert re.search(r"if \(memberID\.member == 0\) \{\s*SoundChannel \*channel = _channels\[soundChannel\];.*?if \(g_director->getVersion\(\) >= 400 &&\s*isForeignScoreLoop\(\*channel, sourceWindow, forPuppet\) &&\s*_mixer->isSoundHandleActive\(channel->handle\)\) \{[^}]*return;", source, re.S)

program = r'''
#include <cassert>
struct Movie {};
struct Window {
    Movie *movie;
    bool registered;
    Movie *getCurrentMovie() { return movie; }
};
struct Director {
    bool isWindowRegistered(Window *w) { return w->registered; }
};
Director director;
Director *g_director = &director;
struct SoundChannel {
    Window *castWindow;
    Movie *castMovie;
    int *loopPtr;
    bool stopOnZero;
};
''' + live.group(0) + "\n" + helper.group(0) + r'''
int main() {
    Movie a, b;
    Window owner{&a, true}, other{&b, true};
    int loop = 1;
    SoundChannel ch{&owner, &a, &loop, false};
    for (int i = 0; i < 170; ++i)
        assert(isForeignScoreLoop(ch, &other, false));
    assert(!isForeignScoreLoop(ch, &owner, false)); // owner may release
    assert(!isForeignScoreLoop(ch, nullptr, false)); // explicit/no score source
    assert(!isForeignScoreLoop(ch, &other, true)); // puppet commands
    ch.stopOnZero = true;
    assert(!isForeignScoreLoop(ch, &other, false));
    ch.stopOnZero = false;
    ch.loopPtr = nullptr;
    assert(!isForeignScoreLoop(ch, &other, false));
    ch.loopPtr = &loop;
    owner.registered = false;
    assert(!isForeignScoreLoop(ch, &other, false));
    owner.registered = true;
    owner.movie = &b;
    assert(!isForeignScoreLoop(ch, &other, false)); // replaced movie
    owner.movie = &a;
    ch.castWindow = nullptr;
    assert(!isForeignScoreLoop(ch, &other, false));
}
'''
with tempfile.TemporaryDirectory() as tmp:
    target = pathlib.Path(tmp) / "test"
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-x", "c++", "-", "-o", str(target)], input=program, text=True, check=True)
    subprocess.run([str(target)], check=True)
print("Director foreign score-loop ownership policy: PASS")
