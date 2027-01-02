#!/usr/bin/env python3
"""Exercise production Director key queueing, cast dispatch and pointer fallback."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

text = (Path(sys.argv[1]) / "engines/director/lingo/lingo-events.cpp").read_text()
queue = text[text.index("void Movie::queueEvent("):].split("\n}\n", 1)[0] + "\n}\n"
resolve = text[text.index("void Movie::resolveScriptEvent("):text.index("void Movie::queueEvent(")]
cast = resolve[resolve.index("\tcase kCastHandler:"):resolve.index("\tcase kFrameHandler:")]
# Exercise the exact pointer hit-test guard and zero-channel fallback, without
# simulating the unrelated mouse-drag state machine between those statements.
prefix = resolve[resolve.index("\tuint16 spriteId = 0;"):resolve.index("\t\t// Fetch the sprite underneath the mouse cursor.")]
fallback = resolve[resolve.index("\tif (event.channelId == 0) {"):].split("\n\t}\n", 1)[0] + "\n\t}\n"
events = sorted(set(re.findall(r"\bkEvent[A-Z]\w+", queue + cast)) - {"kEventScript"})
deferred = re.search(r"static const int kDeferredBehaviorRelease = -?\d+;", text).group(0)
source = r'''
#include <cassert>
#include <cstdint>
#include <set>
#include <string>
#include <vector>
using uint16 = uint16_t;
using uint = unsigned;
enum LEvent { ''' + ", ".join(events) + r''' };
enum Source { kPrimaryHandler, kSpriteHandler, kCastHandler, kFrameHandler, kMovieHandler };
enum ScriptType { kNoScript, kEventScript, kScoreScript, kCastScript };
const int DEFAULT_CAST_LIB = 1;
''' + deferred + r'''
namespace Common {
struct Point {
    int x, y;
    Point(int x = -1, int y = -1) : x(x), y(y) {}
    bool operator!=(const Point &o) const { return x != o.x || y != o.y; }
};
template<class T> struct Queue {
    std::vector<T> data;
    void push(const T &v) { data.push_back(v); }
    size_t size() const { return data.size(); }
};
}
struct CastMemberID {
    int member, castLib;
    CastMemberID(int n = 0, int l = DEFAULT_CAST_LIB) : member(n), castLib(l) {}
    bool operator==(const CastMemberID &o) const { return member == o.member && castLib == o.castLib; }
    bool operator!=(const CastMemberID &o) const { return !(*this == o); }
};
struct LingoEvent {
    LEvent event;
    int eventId;
    Source eventHandlerSourceType;
    bool pass;
    Common::Point mousePos;
    uint16 channelId;
    int behaviorIndex;
    bool unpairedD4Release;
    ScriptType scriptType = kNoScript;
    CastMemberID scriptId;
    LingoEvent(LEvent ev, int id, Source src, bool p, Common::Point pos, uint16 ch = 0,
        int b = -1, bool u = false) : event(ev), eventId(id), eventHandlerSourceType(src),
        pass(p), mousePos(pos), channelId(ch), behaviorIndex(b), unpairedD4Release(u) {}
    LingoEvent(LEvent ev, int id, ScriptType st, bool p, CastMemberID script, Common::Point pos)
        : LingoEvent(ev,id,kPrimaryHandler,p,pos) { scriptType=st; scriptId=script; }
};
struct Sprite {
    bool _immediate = false;
    CastMemberID _castId, _scriptId;
    std::vector<int> _behaviors;
};
struct Channel { std::vector<int> _scriptInstanceList{1,2}; };
struct Score {
    uint16 hit = 0;
    unsigned hitCalls = 0;
    Sprite sprites[4]{};
    Channel channels[4]{};
    uint16 getMouseSpriteIDFromPos(Common::Point) { ++hitCalls; return hit; }
    Sprite *getSpriteById(uint16 id) { return id < 4 ? &sprites[id] : nullptr; }
    Channel *getChannelById(uint16 id) { return id < 4 ? &channels[id] : nullptr; }
};
struct VM { int version = 404; int getVersion() { return version; } };
VM *g_director;
struct HandlerSet : std::set<LEvent> { using std::set<LEvent>::set; bool contains(LEvent e) { return count(e) != 0; } };
struct ScriptContext { HandlerSet _eventHandlers; };
#define warning(...) ((void)0)
#define debug(...) ((void)0)
#define debugC(...) ((void)0)
struct Movie {
    VM *_vm;
    Score *_score;
    int _nextEventId = 0;
    CastMemberID _currentKeyDownCastID{90}, _currentMouseDownCastID{91};
    ScriptContext keyboard{{kEventKeyDown,kEventKeyUp}};
    ScriptContext mouse{{kEventMouseDown,kEventMouseUp}};
    bool named = false;
    ScriptContext *getScriptContext(ScriptType type, CastMemberID id) {
        if (type == kScoreScript && named) return &mouse;
        if (type == kCastScript && id.member) return &keyboard;
        return nullptr;
    }
    void queueEvent(Common::Queue<LingoEvent> &, LEvent, int, Common::Point, bool = false);
    void castHandler(LingoEvent &event) { switch(event.eventHandlerSourceType) {
''' + cast + r'''
    default: break;
    }}
    void pointerFallback(LingoEvent &event) {
''' + prefix + r'''
        spriteId = _score->getMouseSpriteIDFromPos(event.mousePos);
    }
''' + fallback + r'''
    }
};
''' + queue + r'''
int main(int argc, char **argv) {
    assert(argc == 2);
    VM vm; Score score; g_director = &vm; Movie m{&vm,&score};
    score.sprites[1]._castId = CastMemberID(101,2);
    score.sprites[2]._castId = CastMemberID(202,3);
    std::string mode(argv[1]);
    if (mode == "queue") {
        for (int version : {400,404,500,600,700}) {
            vm.version = version;
            for (LEvent key : {kEventKeyDown,kEventKeyUp}) {
                for (uint16 target : {0,2}) {
                    for (bool immediate : {true,false}) {
                        score.hit=1; score.sprites[1]._immediate=immediate;
                        score.hitCalls=0;
                        Common::Queue<LingoEvent> q;
                        m.queueEvent(q,key,target,Common::Point(-1,-1));
                        // All keyboard events must reach frame/movie. No synthetic mouse
                        // events, and no unfocused D6 behavior targeting.
                        assert(q.size() == (version < 600 ? 5 : target ? 6 : 4));
                        assert(q.data.front().eventHandlerSourceType == kPrimaryHandler);
                        assert(q.data[q.size()-2].eventHandlerSourceType == kFrameHandler);
                        assert(q.data.back().eventHandlerSourceType == kMovieHandler);
                        for (const auto &ev : q.data) {
                            assert(ev.event == key);
                            assert(ev.channelId == 0 || ev.channelId == target);
                        }
                        assert(score.hitCalls == 0);
                    }
                }
            }
        }
        // D7 behavior instances require indexed physical events even on an
        // immediate sprite. A synthetic mouseUp would interrupt the drag.
        vm.version=700; score.hit=1; score.sprites[1]._immediate=true;
        for (unsigned count : {1u,2u}) {
            score.sprites[1]._behaviors.resize(count);
            score.channels[1]._scriptInstanceList.resize(count);
            for (LEvent edge : {kEventMouseDown,kEventMouseUp}) {
                Common::Queue<LingoEvent> q;
                m.queueEvent(q,edge,0,{167,212});
                // Presses retain their indexed behavior targets. Releases
                // carry one marker, expanded only after the press has run.
                assert(q.size()==(edge==kEventMouseUp ? 5 : count+4));
                for (const auto &ev : q.data) {
                    assert(ev.event==edge && ev.eventId==q.data.front().eventId);
                }
                if (edge==kEventMouseUp) {
                    const auto &ev=q.data[1];
                    assert(ev.eventHandlerSourceType==kSpriteHandler && ev.channelId==1);
                    assert(ev.behaviorIndex==kDeferredBehaviorRelease);
                    assert(q.data[2].eventHandlerSourceType==kCastHandler);
                } else for (unsigned i=0; i<count; ++i) {
                    const auto &ev=q.data[i+1];
                    assert(ev.eventHandlerSourceType==kSpriteHandler && ev.channelId==1);
                    assert(ev.behaviorIndex==int(i) && ev.pass==(i+1<count));
                }
            }
        }
        // A release over background still needs the marker: the actual
        // pressed behavior may have hidden its source before release.
        score.hit=0;
        Common::Queue<LingoEvent> background;
        m.queueEvent(background,kEventMouseUp,0,{1,1});
        assert(background.size()==5 && background.data[1].channelId==0);
        assert(background.data[1].behaviorIndex==kDeferredBehaviorRelease);
        score.hit=1;
        // Unscripted immediate sprites still use the legacy pair.
        score.sprites[1]._behaviors.clear();
        score.channels[1]._scriptInstanceList.clear();
        Common::Queue<LingoEvent> plain;
        m.queueEvent(plain,kEventMouseDown,0,{1,1});
        assert(plain.size()==5 && plain.data[3].event==kEventMouseUp);
        // Keep D4 named and anonymous mouse handlers separate.
        vm.version=404; score.hit=1; score.sprites[1]._immediate=true;
        Common::Queue<LingoEvent> down, up, named;
        m.queueEvent(down,kEventMouseDown,0,{1,1});
        m.queueEvent(up,kEventMouseUp,0,{1,1});
        assert(down.size()==5 && up.size()==1);
        assert(down.data[3].event==kEventMouseUp && down.data[3].eventId!=down.data[1].eventId);
        m.named=true;
        m.queueEvent(named,kEventMouseDown,0,{1,1});
        assert(named.size()==5);
        for (const auto &ev : named.data) assert(ev.event==kEventMouseDown);
        vm.version=300;
        Common::Queue<LingoEvent> legacy;
        m.queueEvent(legacy,kEventKeyDown,0,{-1,-1});
        assert(legacy.size()==1 && legacy.data[0].eventHandlerSourceType==kPrimaryHandler);
    } else if (mode == "cast") {
        for (int version : {400,404,500,600,700}) {
            vm.version=version;
            for (LEvent key : {kEventKeyDown,kEventKeyUp}) {
                for (uint16 focus : {1,2,0,99}) {
                    LingoEvent e(key,1,kCastHandler,false,{-1,-1},focus);
                    m.castHandler(e);
                    if (focus==1 || focus==2) {
                        assert(e.scriptType==kCastScript);
                        assert(e.scriptId==score.sprites[focus]._castId);
                    } else assert(e.scriptType==kNoScript);
                }
            }
        }
        vm.version=300;
        LingoEvent legacy(kEventKeyDown,1,kCastHandler,false,{-1,-1},2);
        m.castHandler(legacy);
        assert(legacy.scriptId==m._currentKeyDownCastID);
        LingoEvent mouseUp(kEventMouseUp,1,kCastHandler,false,{1,1},2);
        // Existing mouse cast choice: no key handler may be selected for it.
        m.castHandler(mouseUp);
        assert(mouseUp.scriptType==kNoScript);
    } else if (mode == "fallback") {
        for (int version : {400,500,600,700}) {
            vm.version=version; score.hit=1;
            for (LEvent key : {kEventKeyDown,kEventKeyUp}) {
                LingoEvent e(key,1,kCastHandler,false,{1,1},0);
                m.pointerFallback(e);
                assert(e.channelId==0);
                LingoEvent focused(key,1,kCastHandler,false,{1,1},2);
                m.pointerFallback(focused);
                assert(focused.channelId==2);
            }
            LingoEvent mouseDown(kEventMouseDown,1,kCastHandler,false,{1,1},0);
            m.pointerFallback(mouseDown);
            assert(mouseDown.channelId==1);
        }
    } else assert(false);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "test.cpp"
    exe = Path(tmp) / ("test.exe" if os.name == "nt" else "test")
    src.write_text(source)
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", str(src), "-o", str(exe)], check=True)
    failed = []
    for mode in ("queue", "cast", "fallback"):
        if subprocess.run([str(exe), mode], check=False).returncode:
            failed.append(mode)
    if failed:
        raise SystemExit("Failed Director keyboard focus tests: " + ", ".join(failed))
print("Director keyboard focus: event queue, cast dispatch, pointer fallback, D7 indexed presses and legacy mouse checks passed")
