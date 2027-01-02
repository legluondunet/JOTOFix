#!/usr/bin/env python3
"""Exercise the actual time-based Lingo polling path alongside opcode polling."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1]) / "engines/director/lingo"
lingo = (root / "lingo.cpp").read_text()
header = (root / "lingo.h").read_text()
builtins = (root / "lingo-builtins.cpp").read_text()
stage = builtins.split("void LB::b_updateStage(int nargs)", 1)[1].split("\n}\n", 1)[0]
assert stage.index("g_director->drawStageUpdate(window);") < stage.index("_stageUpdatedForInput = true;")
assert "bool _stageUpdatedForInput = false;" in header
body = lingo.split("\t\t// A scripted drag can redraw", 1)[1].split("\t\tif (instructionPoll) {", 1)[0]
body = "// A scripted drag can redraw" + body
assert body.count("_vm->processSysEvents();") == 1
assert "updateWidgets" not in body and "updateScreen" not in body
assert "getVersion" not in body and "getGame" not in body
source = r'''
#include <cassert>
#include <cstdint>
#include <algorithm>
using uint = unsigned;
using uint32 = uint32_t;
#define MAX(a,b) std::max(a,b)
namespace Common { struct EventManager {
    static const int LBUTTON = 1;
    int buttons = LBUTTON;
    bool quit = false;
    int getButtonState() { return buttons; }
}; }
struct Sys {
    uint32 now = 0;
    uint32 getMillis() { return now; }
} sys;
Sys *g_system = &sys;
struct Name { const char *c_str() { return "test"; } };
struct Movie { Name getMacName() { return Name(); } };
struct VM {
    unsigned polls = 0;
    Common::EventManager *events;
    bool quitOnPoll = false;
    void processSysEvents() { ++polls; if (quitOnPoll) events->quit = true; }
    Movie *getCurrentMovie() { return nullptr; }
};
unsigned traces = 0;
template <class... Args> void debug(const char *, Args...) { ++traces; }
struct Test {
    Common::EventManager eventState;
    Common::EventManager *events = &eventState;
    VM vm{0, &eventState, false};
    VM *_vm = &vm;
    uint32 lastEventPoll = 0;
    uint32 dragTraceStart = 0;
    uint dragUpdates = 0, dragExtraPolls = 0;
    uint32 dragMaxPollGap = 0;
    bool _stageUpdatedForInput = false;
    unsigned housekeeping = 0;
    void tick(uint localCounter, uint32 time, bool stage) {
        sys.now = time;
        if (stage) _stageUpdatedForInput = true;
        const auto exitRequested = [this]() { return events->quit; };
        while (true) {
''' + body + r'''
            if (instructionPoll) ++housekeeping;
            break;
        }
    }
};
int main() {
    Test t;
    // Unchanged normal cadence for long scripts without updateStage.
    t.tick(0, 0, false);
    t.tick(99, 99, false);
    assert(t.vm.polls == 0 && t.housekeeping == 0);
    t.tick(100, 100, false);
    assert(t.vm.polls == 1 && t.housekeeping == 1);
    // Expensive stage updates get extra input without widget or screen work.
    t.tick(101, 107, true);
    assert(!t._stageUpdatedForInput && t.vm.polls == 1);
    t.tick(102, 108, true);
    assert(t.vm.polls == 2 && t.housekeeping == 1);
    t.tick(103, 116, false);
    assert(t.vm.polls == 2);
    t.tick(104, 124, true);
    assert(t.vm.polls == 3 && t.housekeeping == 1);
    // Overlapping triggers should poll once, not twice.
    t.tick(200, 140, true);
    assert(t.vm.polls == 4 && t.housekeeping == 2);
    // A held-button release is not a prerequisite for polling or vice versa.
    t.events->buttons = 0;
    t.tick(201, 148, true);
    assert(t.vm.polls == 5 && t.housekeeping == 2 && t.dragUpdates == 0);
    // Clock wrap-around and a quit consumed by the ordinary event path.
    t.lastEventPoll = 0xfffffffcU;
    t.tick(202, 4, true);
    assert(t.vm.polls == 6);
    t.vm.quitOnPoll = true;
    t.tick(300, 12, true);
    assert(t.events->quit && t.vm.polls == 7 && t.housekeeping == 2);
    // A simple sustained scripted drag: one poll per rendered update.
    Test slow;
    for (uint i = 1; i <= 200; ++i) slow.tick(i * 5, i * 17, true);
    assert(slow.vm.polls == 200 && slow.housekeeping == 10);
    assert(traces >= 3 && traces <= 4);
}
'''
with tempfile.TemporaryDirectory() as td:
    path = Path(td)
    (path / "test.cpp").write_text(source)
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++14", str(path / "test.cpp"), "-o", str(path / "test")], check=True)
    subprocess.run([str(path / "test")], check=True)
print("Director stage input cadence: opcode fallback, staged input, release, quit, clock wrap, bounded tracing and presentation isolation pass")
