#!/usr/bin/env python3
"""Exercise the actual Movie pointer edge path with nested physical buttons."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1]).resolve()
source = (root / "engines/director/events.cpp").read_text(encoding="utf-8")
movie = source.split("bool Movie::processSysEvent(Common::Event &event) {", 1)[1]
routing = movie[movie.index("const bool director4 ="):movie.index("uint16 spriteId = 0;")]
switch = movie.split("Common::Point pos;", 1)[1]
buttons = switch[switch.index("case Common::EVENT_LBUTTONDOWN:"):switch.index("case Common::EVENT_KEYDOWN:")]
assert "processInputEvent(ev, 0, pos, unpairedD4Release)" in buttons
program = r"""
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>
#include "engines/director/d4-drag-release.h"
#define debug(...) ((void)0)
#define debugC(...) ((void)0)
namespace Common {
enum { EVENT_LBUTTONDOWN, EVENT_LBUTTONUP, EVENT_RBUTTONDOWN, EVENT_RBUTTONUP };
enum { kPlatformMacintosh = 1, KBD_CTRL = 2 };
struct Point { int x = 0, y = 0; };
struct Event { int type; Point mouse; };
}
namespace Director {
enum LEvent { kEventMouseDown, kEventMouseUp, kEventRightMouseDown, kEventRightMouseUp,
              kEventMouseUpOutSide, kEventMouseEnter, kEventMouseLeave };
struct Engine {
    int ver = 404, platform = 0, _keyFlags = 0, ticks = 0;
    bool _emulateMultiButtonMouse = false;
    int getVersion() { return ver; }
    int getPlatform() { return platform; }
    int getMacTicks() { return ++ticks; }
};
struct Score {
    bool _waitForClick = false;
    int cursorUpdates = 0;
    void renderCursor(Common::Point, bool = false) { ++cursorUpdates; }
};
struct Edge { LEvent type; int x; bool unpaired; };
struct Movie {
    Engine engine;
    Engine *_vm = &engine, *g_director = &engine;
    Score score;
    PointerReleaseOwner _pointerReleaseOwner, _d4ScriptPressOwner;
    SpriteDragRelease _spriteDragRelease;
    std::vector<unsigned> _dragVisiblePressCopies;
    int _lastClickedSpriteId = 0, _lastClickTime2 = 0, _lastClickTime = 0, _lastEventTime = 0, _lastTimeOut = 0;
    bool _timeOutMouse = true;
    Common::Point _lastClickPos;
    std::vector<Edge> pending;
    bool processInputEvent(LEvent ev, int, Common::Point p, bool orphan = false) {
        pending.push_back({ev,p.x,orphan});
        return true;
    }
    void send(int type, int x) {
        Common::Event e;
        e.type = type; e.mouse.x = x;
        assert(dispatch(e));
    }
    bool dispatch(Common::Event &event) {
        Score *sc = &score;
""" + routing + r"""
        unsigned short spriteId = 0;
        bool result = true;
        Common::Point pos;
        switch (event.type) {
""" + buttons + r"""
        default: return false;
        }
    }
    void checkPair(int from, int to) {
        if (pending.size() != 2) {
            std::fprintf(stderr, "Expected 1 logical pair, got %u Lingo edges\n", (unsigned)pending.size());
            std::exit(1);
        }
        assert(pending[0].type == kEventMouseDown && pending[0].x == from);
        assert(pending[1].type == kEventMouseUp && pending[1].x == to);
        assert(!pending[1].unpaired);
        for (auto b : {PointerReleaseOwner::kLeft, PointerReleaseOwner::kRight}) {
            assert(!_pointerReleaseOwner.owns(b) && !_d4ScriptPressOwner.owns(b));
        }
        // Resolve after all input was queued. A later hit on the background
        // must never replace a hidden source's original press.
        for (auto &e : pending) {
            if (e.type == kEventMouseDown) _spriteDragRelease.begin(e.x == from ? 11 : 0);
            else assert(_spriteDragRelease.finish(12,true,true,1) == 11);
        }
        pending.clear();
    }
};
}
using namespace Director;
int main() {
    using namespace Common;
    const int L = EVENT_LBUTTONDOWN, R = EVENT_RBUTTONDOWN;
    const int l = EVENT_LBUTTONUP, r = EVENT_RBUTTONUP;
    for (int version : {400,404,499}) {
        for (bool rightFirst : {false,true}) {
            const int a = rightFirst ? R : L, b = rightFirst ? L : R;
            const int upA = rightFirst ? r : l, upB = rightFirst ? l : r;
            for (bool releaseFirst : {false,true}) {
                Movie m; m.engine.ver = version;
                m.send(a,10); m.send(b,20);
                assert(m._pointerReleaseOwner.owns(PointerReleaseOwner::kLeft));
                assert(m._pointerReleaseOwner.owns(PointerReleaseOwner::kRight));
                m.send(releaseFirst ? upA : upB,30);
                m.send(releaseFirst ? upB : upA,40);
                m.checkPair(10,40);
                assert(m._lastClickPos.x == 10 && m.score.cursorUpdates == 2);
                // Repeated clicks with the other button during one drag.
                m.send(a,1);
                for (int i=0; i<10; ++i) { m.send(b,2); m.send(upB,3); }
                m.send(upA,4); m.checkPair(1,4);
                // Independent clicks keep their original ordering and count.
                for (int i=0; i<50; ++i) { m.send(a,5); m.send(upA,6); m.send(b,7); m.send(upB,8); }
                assert(m.pending.size() == 200);
                for (unsigned i=0;i<200;++i) {
                    assert(m.pending[i].type == (i%2 ? kEventMouseUp : kEventMouseDown));
                    assert(m.pending[i].x == 5 + int(i%4) && !m.pending[i].unpaired);
                }
            }
        }
    }
    Movie wait;
    wait.score._waitForClick = true;
    wait.send(L,1); wait.send(l,2);
    assert(!wait.score._waitForClick && wait.pending.size()==1 && wait.pending[0].unpaired);
    wait.pending.clear();
    wait.send(L,3); wait._spriteDragRelease.begin(8);
    wait.score._waitForClick = true;
    wait.send(R,4); wait.send(r,5);
    assert(!wait.score._waitForClick && wait._spriteDragRelease.pressed()==8);
    wait.send(l,6); wait.checkPair(3,6);
    // An orphan release on the other button cannot cancel an active press.
    Movie orphan;
    orphan.send(R,7); orphan.send(l,8); orphan.send(r,9); orphan.checkPair(7,9);
    orphan.send(l,10);
    assert(orphan.pending.size()==1 && orphan.pending[0].unpaired);
    // A modal consumed one release. The other button still owns its release.
    Movie modal;
    modal.send(L,1); modal.send(R,2);
    modal._pointerReleaseOwner.reconcile(false,true);
    modal._d4ScriptPressOwner.reconcile(false,true);
    modal.send(r,3); modal.checkPair(1,3);
    // Overlapping buttons in different movies remain independent.
    Movie first, second;
    first.send(L,10); second.send(R,21); first.send(l,11); second.send(r,22);
    first.checkPair(10,11); second.checkPair(21,22);
    for (int version : {300,500,600,700}) {
        Movie m; m.engine.ver=version;
        m.send(L,1); m.send(R,2); m.send(r,3); m.send(l,4);
        assert(m.pending.size()==4 && m.pending[0].type==kEventMouseDown && m.pending[3].type==kEventMouseUp);
        assert(m.pending[1].type==(version>=500 ? kEventRightMouseDown : kEventMouseDown));
        assert(m.pending[2].type==(version>=500 ? kEventRightMouseUp : kEventMouseUp));
    }
}
"""
with tempfile.TemporaryDirectory() as td:
    dst = Path(td) / ("buttons.exe" if os.name == "nt" else "buttons")
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra",
                    "-Werror", "-I", str(root), "-x", "c++", "-", "-o", str(dst)],
                   input=program, text=True, check=True)
    subprocess.run([str(dst)], check=True)
print("Director 4 overlapping buttons, queued drag ownership, score waits, independent windows, and other Director versions passed")
