#!/usr/bin/env python3
"""Exercise a hidden behavior drag source and deferred release queue without game data."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / "engines/director/lingo/lingo-events.cpp").read_text()
start = source.index("static void rememberBehaviorDrag(")
helpers = source[start:source.index("// A D7 release's indexed behaviors", start)]
start = source.index("if (el.event == kEventMouseUp && el.eventHandlerSourceType == kSpriteHandler &&")
expand = source[start:source.index("// fetch the sprite ID", start)]
assert "pointedSpriteId, kDeferredBehaviorRelease" in source
assert "event.channelId = spriteId; // clickOn must name the original channel" in source
assert source.index("rememberBehaviorDrag(*movie, el, *sc);") < source.index(
    "bool completed = processEvent(el.event")
program = r'''
#include <cassert>
#include <deque>
#include <string>
#include <vector>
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
    CastMemberID _castId{77, 3};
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
struct Movie {
    uint16 _behaviorDragSource = 0;
    CastMemberID _behaviorDragMember;
    Obj *_behaviorDragOwner = nullptr;
    std::vector<unsigned char> _behaviorDragVisibleCopies;
    int _behaviorDragReleaseId = -1;
    uint16 _behaviorDragReleaseTarget = 0;
};
struct LingoEvent {
    int event, eventId, eventHandlerSourceType;
    bool pass;
    int mousePos;
    uint16 channelId;
    int behaviorIndex;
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
    Movie m;
    LingoEvent down(kEventMouseDown,1,kSpriteHandler,false,0,1,0);
    down.scriptType=kScoreScript; down.scriptInstance=&owner;
    auto press=[&]() { src._visible=true; proxy._visible=false; proxy.image.interactive=false;
        proxy.image._castId=src.image._castId; rememberBehaviorDrag(m,down,score); };
    auto transfer=[&]() { src._visible=false; proxy._visible=true; };
    press(); transfer();
    assert(finishBehaviorDrag(m,score)==1);
    assert(!m._behaviorDragSource && !m._behaviorDragOwner);
    assert(finishBehaviorDrag(m,score)==0); // never capture twice
    press(); assert(finishBehaviorDrag(m,score)==0); // ordinary click
    press(); src._visible=false; assert(finishBehaviorDrag(m,score)==0); // no new copy
    press(); transfer(); proxy.image.interactive=true;
    assert(finishBehaviorDrag(m,score)==0); // real drop target
    press(); transfer(); proxy.image._castId=CastMemberID(77,4);
    assert(finishBehaviorDrag(m,score)==0); // wrong cast library
    press(); transfer(); src._scriptInstanceList={{OBJECT,{&other}}};
    assert(finishBehaviorDrag(m,score)==0); // expired behavior
    src._scriptInstanceList={{OBJECT,{&owner}},{OBJECT,{&other}}};
    press(); transfer(); owner.up=false;
    assert(finishBehaviorDrag(m,score)==0); // no longer has release method
    owner.up=true;
    press(); transfer();
    Channel duplicate; duplicate._visible=true; score._channels.push_back(&duplicate);
    assert(finishBehaviorDrag(m,score)==0); // ambiguous transfer
    score._channels.pop_back();
    press(); transfer();
    m._behaviorDragReleaseId=8; m._behaviorDragReleaseTarget=finishBehaviorDrag(m,score);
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
}
'''
with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / ("drag.exe" if os.name == "nt" else "drag")
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra",
                    "-Werror", "-x", "c++", "-", "-o", str(target)],
                   input=program, text=True, check=True)
    subprocess.run([str(target)], check=True)
print("Director 7 behavior drag: ownership, copy guards and deferred release order passed")
