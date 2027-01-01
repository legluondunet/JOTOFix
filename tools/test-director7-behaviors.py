#!/usr/bin/env python3
"""Exercise the D7 score-to-puppet handoff without retail game data."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

director = Path(sys.argv[1]) / "engines/director"
channel = (director / "channel.cpp").read_text()
events = (director / "lingo/lingo-events.cpp").read_text()

# Use the production fast path, plus the point where a clone joins its channel.
start = channel.index("_sprite->_scriptId = nextSprite->_scriptId;", channel.index("void Channel::setClean("))
handoff = channel[start:channel.index("\n\t\t} else {", start)]
end = events.index("channel->_scriptInstanceList.push_back(instance);", events.index("void Score::createScriptInstances("))
bind = events[events.rindex("\n\t\t\t}\n", 0, end) + len("\n\t\t\t}\n"):end]

start = events.index("bool synthesizeImmediate =", events.index("void Movie::queueEvent("))
policy = events[start:events.index("if (synthesizeImmediate && _vm->getVersion() < 500)", start)]

program = r"""
#include <cassert>
#include <vector>
#include <string>
struct Engine {
    int version = 700;
    int getVersion() const { return version; }
} engine, *g_director = &engine;
enum { kSCBSpriteListIdx = 0x4000, kScriptObj = 1 };
struct SpriteInfo {
    int startFrame, endFrame;
    SpriteInfo(int first=-1, int last=-1) : startFrame(first), endFrame(last) {}
};
struct Sprite {
    int _scriptId = 0, _spriteListIdx = 1, _copyBackMask = kSCBSpriteListIdx;
    SpriteInfo _spriteInfo{13, 13};
    std::vector<int> _behaviors;
    bool _immediate = false;
};
bool legacyPair(Sprite *sprite) {
    Engine *_vm = g_director;
    (void)_vm;
""" + policy + r"""
    return synthesizeImmediate;
}
struct Channel {
    Sprite live, *_sprite = &live;
    int _startFrame = 13, _endFrame = 13;
    std::vector<int> _scriptInstanceList;
    void update(Sprite *nextSprite) {
""" + handoff + r"""
    }
};
using Datum = int;
struct Behavior {
    int number = 0;
    int getObjType() const { return kScriptObj; }
    void setProp(std::string name, int n, bool) { assert(name == "spriteNum"); number = n; }
};
void attach(Behavior &clone, int i) {
    struct { struct { Behavior *obj; } u; } instance = {{&clone}};
""" + bind + r"""
}
int main() {
    Sprite action;
    action._spriteListIdx = 2;
    action._spriteInfo = SpriteInfo(14,15);
    action._behaviors.push_back(8);
    Channel c;
    c.update(&action);
    assert(c._startFrame == 14 && c._endFrame == 15);
    assert(c.live._spriteListIdx == 2 && c.live._behaviors == action._behaviors);
    // A tile sets immediate before the score attaches its behavior.
    // The synthesized pair lacks an index and would never reach that behavior.
    assert(!legacyPair(nullptr));
    assert(!legacyPair(&c.live));
    c.live._immediate = true;
    assert(!legacyPair(&c.live));
    engine.version = 400;
    assert(legacyPair(&c.live));
    engine.version = 700;
    Behavior a, b;
    attach(a, 23);
    attach(b, 26);
    assert(a.number == 23 && b.number == 26);
    Sprite blank;
    blank._spriteListIdx = 0;
    c.update(&blank);
    assert(c.live._behaviors.empty() && c._startFrame == -1 && c._endFrame == -1);
    assert(legacyPair(&c.live));  // no behavior after the span
    engine.version = 400;
    Channel legacy;
    legacy.update(&action);
    assert(legacy.live._behaviors.empty() && legacy._startFrame == 13);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp) / "behaviors.cpp"
    target = source.with_suffix(".exe" if os.name == "nt" else "")
    source.write_text(program)
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra",
                    "-Werror", str(source), "-o", str(target)], check=True)
    subprocess.run([str(target)], check=True)
print("Director 7 puppet behavior, spriteNum and immediate mouse checks passed")
