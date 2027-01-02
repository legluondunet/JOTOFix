#!/usr/bin/env python3
"""Exercise shared classic/behavior drag ownership and deferred release without game data."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / "engines/director/lingo/lingo-events.cpp").read_text()
start = source.index("static void snapshotDragVisuals(")
helpers = source[start:source.index("// A D7 release's indexed behaviors", start)]
start = source.index("if (el.event == kEventMouseUp && el.eventHandlerSourceType == kSpriteHandler &&")
expand = source[start:source.index("// fetch the sprite ID", start)]
assert "pointedSpriteId, kDeferredBehaviorRelease" in source
assert "event.channelId = capturedSource;" in source
assert "(director4 || behaviorRelease) ? _spriteDragRelease.target(event.eventId)" in source
# Extract both production classic adapters, not a separate simulation.
start = source.index("_dragVisiblePressCopies.clear();", source.index("if (_vm->getVersion() >= 400 && _vm->getVersion() < 500) {", source.index("void Movie::resolveScriptEvent(")))
classic_begin = source[start:source.index("\n\t\t\t}", start)]
start = source.index("if (event.unpairedD4Release)", source.index("if (director4 && event.eventHandlerSourceType == kPrimaryHandler) {"))
classic_end = source[start:source.index("_dragVisiblePressCopies.clear();", start)+len("_dragVisiblePressCopies.clear();")]
assert "snapshotDragVisuals" in classic_begin and "countNewDragVisuals" in classic_end
assert source.index("rememberBehaviorDrag(*movie, el, *sc);") < source.index(
    "bool completed = processEvent(el.event")
program = r'''
#include <cassert>
#include <deque>
#include <string>
#include <vector>
#include "engines/director/d4-drag-release.h"
namespace Common { template<class T> using Array = std::vector<T>; }
using uint8 = unsigned char;
using uint = unsigned;
using uint16 = unsigned short;
enum { VOIDSYM, METHOD, OBJECT, kNoneScript, kScoreScript, kMouseUp, kMouseDown, kSpriteHandler, kCastHandler };
constexpr int kEventMouseUp = kMouseUp, kEventMouseDown = kMouseDown;
constexpr int kDeferredBehaviorRelease = -2;
struct Symbol { int type; };
struct Obj {
    bool down = true, up = true;
    Symbol getMethod(const char *name) {
        return {std::string(name) == "mouseDown" ? (down ? METHOD : VOIDSYM) : (up ? METHOD : VOIDSYM)};
    }
};
struct CastMemberID {
    int member = 0, lib = 0;
    CastMemberID(int m = 0, int l = 0):member(m),lib(l){}
    bool operator==(const CastMemberID &o) const { return member == o.member && lib == o.lib; }
    bool operator!=(const CastMemberID &o) const { return !(*this == o); }
};
struct Datum { int type; struct { Obj *obj; } u; };
struct Sprite {
    CastMemberID _castId{77, 3}, _scriptId{11, 3};
    bool interactive = false;
    bool respondsToMouse() const { return interactive; }
};
struct Channel {
    Sprite image, *_sprite = &image;
    bool _visible = false;
    std::vector<Datum> _scriptInstanceList;
};
struct Score {
    std::vector<Channel*> _channels;
    Channel *getChannelById(uint16 i) { return i < _channels.size() ? _channels[i] : nullptr; }
};
struct LingoEvent;
struct ScriptContext {
    bool down = true, up = true;
    const ScriptContext &_eventHandlers = *this;
    bool contains(int ev) const { return ev == kEventMouseDown ? down : up; }
};
struct Movie {
    Director::SpriteDragRelease _spriteDragRelease;
    Common::Array<uint8> _dragVisiblePressCopies;
    CastMemberID _behaviorDragMember, _currentMouseDownCastID, _currentMouseDownSpriteScriptID;
    Obj *_behaviorDragOwner = nullptr;
    Score *_score = nullptr;
    ScriptContext classic;
    ScriptContext *getScriptContext(int, CastMemberID id) { return id.member ? &classic : nullptr; }
    void classicBegin(LingoEvent &event);
    unsigned classicEnd(LingoEvent &event, uint16 spriteId);
};
#define debug(...) ((void)0)
struct LingoEvent {
    int event, eventId, eventHandlerSourceType;
    bool pass;
    int mousePos;
    uint16 channelId;
    int behaviorIndex;
    bool unpairedD4Release = false;
    int scriptType = kNoneScript;
    Obj *scriptInstance = nullptr;
    LingoEvent(int e,int id,int handler,bool p,int pos,uint16 ch,int index):
        event(e),eventId(id),eventHandlerSourceType(handler),pass(p),mousePos(pos),channelId(ch),behaviorIndex(index){}
};
struct Queue {
    std::deque<LingoEvent> items;
    bool empty() const { return items.empty(); }
    int size() const { return items.size(); }
    void push(LingoEvent e) { items.push_back(e); }
    LingoEvent pop() { auto e=items.front(); items.pop_front(); return e; }
};
''' + helpers + r'''
void Movie::classicBegin(LingoEvent &event) {
''' + classic_begin + r'''
}
unsigned Movie::classicEnd(LingoEvent &event, uint16 spriteId) {
''' + classic_end + r'''
    return _spriteDragRelease.target(event.eventId);
}
std::vector<LingoEvent> dispatch(Movie *movie, Score *sc, Queue &queue) {
    std::vector<LingoEvent> result;
    while (!queue.empty()) {
        auto el = queue.pop();
''' + expand + r'''
        result.push_back(el);
    }
    return result;
}

int main() {
    Obj owner, other;
    Channel src, proxy, existing, target;
    src._visible=true; src.image.interactive=true;
    src._scriptInstanceList={{OBJECT,{&owner}}};
    target._visible=true; target.image.interactive=true;
    target._scriptInstanceList={{OBJECT,{&other}}};
    existing._visible=true;
    Score score{{nullptr,&src,&proxy,&existing,&target}};
    Movie m; m._score=&score;
    LingoEvent down(kEventMouseDown,1,kSpriteHandler,false,0,1,0);
    down.scriptType=kScoreScript; down.scriptInstance=&owner;
    auto press=[&]() { src._visible=true; proxy._visible=false; proxy.image.interactive=false;
        proxy.image._castId=src.image._castId; rememberBehaviorDrag(m,down,score); };
    auto transfer=[&]() { src._visible=false; proxy._visible=true; };
    press(); transfer();
    assert(finishBehaviorDrag(m,score,8)==1);
    assert(!m._spriteDragRelease.pressed() && !m._behaviorDragOwner);
    assert(finishBehaviorDrag(m,score,8)==0); // never capture twice
    press(); assert(finishBehaviorDrag(m,score,8)==0); // ordinary click
    press(); src._visible=false; assert(finishBehaviorDrag(m,score,8)==0); // no new copy
    press(); transfer(); proxy.image.interactive=true;
    assert(finishBehaviorDrag(m,score,8)==0); // real drop target
    press(); transfer(); proxy.image._castId=CastMemberID(77,4);
    assert(finishBehaviorDrag(m,score,8)==0); // wrong cast library
    press(); transfer(); src._scriptInstanceList={{OBJECT,{&other}}};
    assert(finishBehaviorDrag(m,score,8)==0); // expired behavior
    src._scriptInstanceList={{OBJECT,{&owner}},{OBJECT,{&other}}};
    press(); transfer(); owner.up=false;
    assert(finishBehaviorDrag(m,score,8)==0); // no longer has release method
    owner.up=true;
    press(); transfer();
    Channel duplicate; duplicate._visible=true; score._channels.push_back(&duplicate);
    assert(finishBehaviorDrag(m,score,8)==0); // ambiguous transfer
    score._channels.pop_back();
    press(); transfer();
    assert(finishBehaviorDrag(m,score,8)==1);
    // Release originally hit a different interactive sprite, then a later
    // press was already queued. Both original indexed behaviors must run
    // before the cast handler and the following input.
    Queue q;
    q.push({kEventMouseUp,8,kSpriteHandler,false,12,4,kDeferredBehaviorRelease});
    q.push({kEventMouseUp,8,kCastHandler,false,12,0,-1});
    q.push({kEventMouseDown,9,kSpriteHandler,false,30,4,0});
    auto got=dispatch(&m,&score,q);
    assert(got.size()==4 && got[0].channelId==1 && got[0].behaviorIndex==0 && got[0].pass);
    assert(got[1].channelId==1 && got[1].behaviorIndex==1 && !got[1].pass);
    assert(got[2].eventHandlerSourceType==kCastHandler && got[3].eventId==9);
    q.push({kEventMouseUp,10,kSpriteHandler,false,12,4,kDeferredBehaviorRelease});
    got=dispatch(&m,&score,q);
    assert(got.size()==1 && got[0].channelId==4 && got[0].behaviorIndex==0);
    q.push({kEventMouseUp,11,kSpriteHandler,false,12,0,kDeferredBehaviorRelease});
    assert(dispatch(&m,&score,q).empty());

    // Same visual transfer and guard cases through the actual classic
    // score-script adapter used by D4 and the 2.x retail editions.
    LingoEvent up(kEventMouseUp, 20, kSpriteHandler, false, 0, 4, 0);
    auto classicPress=[&](uint16 ch=1) {
        src._visible=true; proxy._visible=false; proxy.image.interactive=false;
        proxy.image._castId=src.image._castId;
        src.image._scriptId=CastMemberID(11,3);
        m._currentMouseDownCastID=src.image._castId;
        m._currentMouseDownSpriteScriptID=ch ? src.image._scriptId : CastMemberID();
        down.channelId=ch;
        up.unpairedD4Release=false;
        ++up.eventId;
        m.classicBegin(down);
    };
    classicPress(); transfer();
    assert(m.classicEnd(up,4)==1 && m._spriteDragRelease.target(up.eventId)==1);
    assert(m._spriteDragRelease.target(up.eventId+1)==0);
    classicPress(); assert(m.classicEnd(up,4)==0);
    classicPress(); src._visible=false; assert(m.classicEnd(up,0)==0);
    classicPress(); transfer(); proxy.image.interactive=true;
    assert(m.classicEnd(up,4)==0);
    classicPress(); transfer(); proxy.image._castId=CastMemberID(77,4);
    assert(m.classicEnd(up,4)==0);
    classicPress(); transfer(); src.image._scriptId=CastMemberID(12,3);
    assert(m.classicEnd(up,4)==0);
    classicPress(); transfer();
    score._channels.push_back(&duplicate);
    assert(m.classicEnd(up,4)==0);
    score._channels.pop_back();
    classicPress(); transfer(); up.unpairedD4Release=true;
    assert(m.classicEnd(up,4)==0);
    classicPress(0); transfer();
    assert(m.classicEnd(up,4)==0 && m._spriteDragRelease.beganOnBackground(up.eventId));
    m.classic.up=false;
    classicPress(); transfer();
    assert(m.classicEnd(up,4)==0); // a mouseDown-only script
    assert(!Director::skipUnpairedD4SpriteRelease(true,false,true));
    assert(Director::skipUnpairedD4SpriteRelease(true,true,true));
    assert(Director::skipUnpairedD4SpriteRelease(false,true,true,true));
}
'''
with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / ("drag.exe" if os.name == "nt" else "drag")
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra",
                    "-Werror", "-I", str(Path(sys.argv[1]).resolve()), "-x", "c++", "-", "-o", str(target)],
                   input=program, text=True, check=True)
    subprocess.run([str(target)], check=True)
print("Director 4 and 7 drag: shared ownership, visual transfer guards, classic pairing and deferred behavior order passed")
