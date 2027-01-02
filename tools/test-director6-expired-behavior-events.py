#!/usr/bin/env python3
"""Verify D6+ dispatch uses live behavior objects, not a phantom score script."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / "engines/director/lingo/lingo-events.cpp").read_text()
start = source.index("static bool resolveLiveSpriteBehavior(")
helper = source[start:source.index("\n}", start)+2]
resolve = source[source.index("case kSpriteHandler:", source.index("void Movie::resolveScriptEvent(")):
                 source.index("// Sprite (score) script", start)]
assert "if (_vm->getVersion() >= 600)" in resolve
assert "if (channel && !resolveLiveSpriteBehavior(event, *channel))" in resolve
assert "return;\n\t\t\t\t}" in resolve[resolve.index("if (channel && !resolveLiveSpriteBehavior"):]
# The unchanged event chain skips unselected scripts. Extract that production
# guard, so this test distinguishes an absent handler from an empty handler.
start = source.index("if (el.scriptType == kNoneScript)", source.index("void Lingo::processEvents("))
guard = source[start:source.index("\n\t\t}", start)+4]
program = r'''
#include <cassert>
#include <vector>
using uint = unsigned;
enum ScriptType { kNoneScript, kScoreScript, kCastScript };
enum DatumType { VOID, OBJECT, INT };
struct Object {};
struct Datum { DatumType type; struct { Object *obj; } u; };
struct Behavior { int memberID; };
struct Sprite { std::vector<Behavior> _behaviors; };
struct Channel {
    Sprite *_sprite;
    std::vector<Datum> _scriptInstanceList;
};
struct LingoEvent {
    int behaviorIndex;
    ScriptType scriptType = kNoneScript;
    int scriptId = 0;
    Object *scriptInstance = nullptr;
    explicit LingoEvent(int i) : behaviorIndex(i) {}
};
#define debugC(...) ((void)0)
''' + helper + r'''
int run(const LingoEvent &el) {
    // Match processEvents: the next handler remains eligible if this
    // sprite handler has no selected script.
    for (int i = 0; i < 1; ++i) {
''' + guard + r'''
        return 1;
    }
    return 0;
}
int main() {
    Object first, second;
    Sprite sprite{{{42}, {88}}};
    Channel ch{&sprite, {{OBJECT, {&first}}, {OBJECT, {&second}}}};
    for (int index = 0; index < 2; ++index) {
        LingoEvent e(index);
        assert(resolveLiveSpriteBehavior(e, ch));
        assert(e.scriptType == kScoreScript && e.scriptId == (index ? 88 : 42));
        assert(e.scriptInstance == (index ? &second : &first));
        assert(run(e) == 1);
    }
    // A queued index may survive a score-frame transition that destroyed
    // both behaviors and instances. This must not dispatch anything.
    ch._scriptInstanceList.clear();
    sprite._behaviors.clear();
    for (int index : {-1, 0, 1, 999}) {
        LingoEvent e(index);
        assert(!resolveLiveSpriteBehavior(e, ch));
        assert(e.scriptType == kNoneScript && !e.scriptInstance && e.scriptId == 0);
        assert(run(e) == 0);
    }
    // Stale score metadata cannot resurrect a script whose object is gone.
    sprite._behaviors.push_back({99});
    LingoEvent stale(0);
    assert(!resolveLiveSpriteBehavior(stale, ch) && run(stale) == 0);
    // Conversely, a valid live puppet object still receives the event
    // even if the score metadata has been replaced or removed.
    sprite._behaviors.clear();
    ch._scriptInstanceList = {{OBJECT, {&second}}};
    LingoEvent puppet(0);
    assert(resolveLiveSpriteBehavior(puppet, ch) && puppet.scriptInstance == &second);
    assert(puppet.scriptType == kScoreScript && run(puppet) == 1);
    for (Datum bad : {Datum{VOID, {nullptr}}, Datum{OBJECT, {nullptr}}, Datum{INT, {nullptr}}}) {
        ch._scriptInstanceList[0] = bad;
        LingoEvent e(0);
        assert(!resolveLiveSpriteBehavior(e, ch) && run(e) == 0);
    }
}
'''
with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / ("expired.exe" if os.name == "nt" else "expired")
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-x", "c++", "-", "-o", str(target)], input=program, text=True, check=True)
    subprocess.run([str(target)], check=True)
print("Director 6+ expired behavior events: live object and handler fallback checks passed")
