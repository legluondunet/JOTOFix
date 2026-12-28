#!/usr/bin/env python3
"""Compile extracted Director thaw/caller logic against minimal state stand-ins."""
import argparse
import pathlib
import subprocess
import sys
import tempfile

p = argparse.ArgumentParser()
p.add_argument('source', type=pathlib.Path)
a = p.parse_args()

def function(file, signature):
    s = (a.source / file).read_text()
    return s[s.index(signature):].split('\n}\n', 1)[0] + '\n}\n'

window = (a.source / 'engines/director/window.cpp').read_text()
ret = 'bool' if 'bool Window::thawLingoState()' in window else 'void'
thaw = function('engines/director/window.cpp', ret + ' Window::thawLingoState()')
score = function('engines/director/score.cpp', 'bool Score::processFrozenScripts(')
play = function('engines/director/lingo/lingo-code.cpp', 'void Lingo::requeuePlayState()')
source = r'''
#include <cassert>
#include <cstdint>
#include <vector>
using uint32 = uint32_t;
struct Symbol { int id = 0; bool operator==(const Symbol &other) const { return id == other.id; } };
struct CFrame { Symbol sp; };
struct LingoState { std::vector<CFrame *> callstack; };
struct Profiler { unsigned thaw = 0; void onThaw() { ++thaw; } };
struct Director { Profiler *_lingoProfiler; };
Profiler profile;
Director director{&profile};
Director *g_director = &director;
void warning(const char *, ...) {}
void debug(const char *, ...) {}
#define debugC(...) ((void)0)
struct Window {
    LingoState *_lingoState = new LingoState;
    std::vector<LingoState *> _frozenLingoStates;
    LingoState *_lingoPlayState = nullptr;
    ~Window() { delete _lingoState; for (auto *s : _frozenLingoStates) delete s; delete _lingoPlayState; }
    LingoState *getLingoState() { return _lingoState; }
    LingoState *getLingoPlayState() { return _lingoPlayState; }
    uint32 frozenLingoStateCount() { return _frozenLingoStates.size(); }
    uint32 frozenLingoRecursionCount() { return frozenLingoStateCount(); }
    ''' + ret + r''' thawLingoState();
    bool requeueLingoPlayState() {
        if (!_lingoPlayState) return false;
        _frozenLingoStates.insert(_frozenLingoStates.begin(), _lingoPlayState);
        _lingoPlayState = nullptr;
        return true;
    }
};
struct VM { Window *window; Window *getCurrentWindow() { return window; } };
struct Lingo {
    VM *_vm;
    LingoState *_state = nullptr;
    Symbol _currentInputEvent;
    unsigned switchCalls = 0, executeCalls = 0;
    bool refreeze = false;
    void switchStateFromWindow() { ++switchCalls; _state = _vm->window->getLingoState(); }
    bool execute() {
        ++executeCalls;
        if (refreeze) {
            _vm->window->_frozenLingoStates.push_back(_state);
            _vm->window->_lingoState = new LingoState;
            _state = _vm->window->_lingoState;
            return false;
        }
        _state->callstack.clear();
        return true;
    }
    void requeuePlayState();
};
Lingo *g_lingo;
struct Score { Window *_window; bool _haveInteractivity = true; bool processFrozenScripts(bool recursion = false, int count = 0); };
''' + thaw + score + play + r'''
int main() {
    Window w;
    VM vm{&w};
    Lingo l{}; l._vm = &vm; g_lingo = &l;
    Score score{&w};
    CFrame active{{10}}, suspended{{20}};
    auto *current = w._lingoState;
    current->callstack.push_back(&active);
    auto *pending = new LingoState;
    pending->callstack.push_back(&suspended);
    w._frozenLingoStates.push_back(pending);
    l._state = current;
    l._currentInputEvent = suspended.sp;
    assert(!score.processFrozenScripts());
    assert(l.executeCalls == 0 && l.switchCalls == 0); // regression: old code executes active state
    assert(w._lingoState == current && current->callstack.size() == 1 && w._frozenLingoStates.back() == pending);
    assert(l._currentInputEvent == suspended.sp && profile.thaw == 0);
    current->callstack.clear(); // active handler has returned; next score cycle can resume the pending one
    assert(score.processFrozenScripts(false, 1));
    assert(l.executeCalls == 1 && l.switchCalls == 1 && w._lingoState == pending && w._frozenLingoStates.empty());
    assert(l._currentInputEvent == Symbol() && profile.thaw == 1);
    assert(score.processFrozenScripts() && l.executeCalls == 1); // empty queue
    auto *again = new LingoState;
    again->callstack.push_back(&suspended);
    w._frozenLingoStates.push_back(again);
    l.refreeze = true;
    l._currentInputEvent = suspended.sp;
    assert(!score.processFrozenScripts(true));
    assert(l.executeCalls == 2 && w._frozenLingoStates.back() == again && l._currentInputEvent == suspended.sp);
    l.refreeze = false;
    assert(score.processFrozenScripts() && l.executeCalls == 3 && w._frozenLingoStates.empty());
    // playDone diagnostic must not alter existing play-state requeue/switch semantics.
    w._lingoState->callstack.push_back(&active);
    current = w._lingoState;
    auto *playState = new LingoState;
    w._lingoPlayState = playState;
    unsigned oldSwitchCalls = l.switchCalls;
    l.requeuePlayState();
    assert(w._lingoState == current && w._frozenLingoStates.back() == playState && !w._lingoPlayState);
    assert(l.switchCalls == oldSwitchCalls + 1 && l.executeCalls == 3);
    return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    cpp = pathlib.Path(tmp) / 'test.cpp'
    exe = pathlib.Path(tmp) / ('test.exe' if sys.platform == 'win32' else 'test')
    cpp.write_text(source)
    subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', str(cpp), '-o', str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print('Lingo thaw refusal and deferred continuation regression checks passed')
