#!/usr/bin/env python3
"""Exercise the actual handoff presentation methods with a synthetic renderer."""
import os
import pathlib
import re
import subprocess
import sys
import tempfile

root = pathlib.Path(sys.argv[1]) / "engines/director"
graphics = (root / "graphics.cpp").read_text()
director = (root / "director.cpp").read_text()
lingo = (root / "lingo/lingo-builtins.cpp").read_text()
video = (root / "castmember/digitalvideo.cpp").read_text()
methods = []
for name in ("beginVideoHandoff", "finishVideoHandoff", "drawStageUpdate"):
    m = re.search(r"void DirectorEngine::" + name + r"\([^\n]*\) \{\n.*?\n\}", graphics, re.S)
    assert m, name
    methods.append(m.group(0))
assert re.search(r'finishVideoHandoff\("frame"\);\s*draw\(\);', director)
assert re.search(r'finishVideoHandoff\("transition"\);\s*window->playTransition', lingo)
stage = lingo.split("void LB::b_updateStage(int nargs)", 1)[1].split("////////////////////", 1)[0]
assert "g_director->drawStageUpdate();" in stage
assert "score->updateWidgets(movie->_videoPlayback);" in stage
assert "movie->getWindow()->render();" in stage
assert re.search(r'if \(_looping\) \{\s*rewindVideo\(\);\s*\} else \{[^}]*?beginVideoHandoff\(\);\s*stopVideo\(\);', video, re.S)
assert re.search(r'if \(!_pausedAtStart && _video->isPlaying\(\)\)\s*g_director->finishVideoHandoff\("new-video"\);', video)
assert re.search(r'if \(rate > 0\.0 && _video->isPlaying\(\)\)\s*g_director->finishVideoHandoff\("new-video"\);', video)

program = r'''
#include <cassert>
#include <cstring>
static unsigned lastDeferred = 0;
static const char *lastReason = nullptr;
void debug(const char *, unsigned count, const char *reason) {
    lastDeferred = count;
    lastReason = reason;
}
struct DirectorEngine {
    bool _videoHandoffPending = false;
    unsigned _videoHandoffDeferredDraws = 0;
    int surface = 0;
    int displayed = -1;
    unsigned presentations = 0;
    void draw() { displayed = surface; ++presentations; }
    void beginVideoHandoff();
    void finishVideoHandoff(const char *);
    void drawStageUpdate();
};
''' + "\n".join(methods) + r'''
int main() {
    DirectorEngine e;
    e.surface = 10;
    e.drawStageUpdate();
    assert(e.displayed == 10 && e.presentations == 1);

    // Natural end: several logical stage updates expose old state before
    // the final destination. None of those intermediate states may reach
    // the display, and the final loop boundary presents the destination.
    e.beginVideoHandoff();
    e.surface = 0;
    e.drawStageUpdate();
    e.beginVideoHandoff();
    e.drawStageUpdate();
    e.surface = 20;
    e.drawStageUpdate();
    assert(e.displayed == 10 && e.presentations == 1);
    e.finishVideoHandoff("frame");
    e.draw();
    assert(e.displayed == 20 && e.presentations == 2);
    assert(lastDeferred == 3 && !strcmp(lastReason, "frame"));
    assert(!e._videoHandoffPending && e._videoHandoffDeferredDraws == 0);

    // A clip that starts within the same handler must display its frames.
    e.beginVideoHandoff();
    e.surface = 0;
    e.drawStageUpdate();
    e.finishVideoHandoff("new-video");
    e.surface = 30;
    e.drawStageUpdate();
    assert(e.displayed == 30 && lastDeferred == 1);

    // Explicit transitions also resume immediate presentation.
    e.beginVideoHandoff();
    e.finishVideoHandoff("transition");
    e.surface = 40;
    e.drawStageUpdate();
    assert(e.displayed == 40 && !e._videoHandoffPending);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    target = pathlib.Path(tmp) / "test"
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-x", "c++", "-", "-o", str(target)], input=program, text=True, check=True)
    subprocess.run([str(target)], check=True)
print("Director video handoff presentation policy: PASS")
