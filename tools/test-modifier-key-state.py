#!/usr/bin/env python3
"""Exercise the actual Director key-event cases and modifier classification."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

text = (Path(sys.argv[1]) / "engines/director/events.cpp").read_text()
movie = text[text.index("bool Movie::processSysEvent("):]
cases = movie[movie.index("\tcase Common::EVENT_KEYDOWN:"):].split("\n\tdefault:\n", 1)[0]
helper = ""
if "static bool isLingoModifierKey(" in text:
    helper = text[text.index("static bool isLingoModifierKey("):].split("\n}\n", 1)[0] + "\n}\n"
source = r'''
#include <cassert>
#include <string>
#include <vector>
#include <map>
#include <cstdint>
namespace Common {
using String = std::string;
enum KeyCode {
    KEYCODE_A=97, KEYCODE_B=98, KEYCODE_SPACE=32,
    KEYCODE_LEFT=276, KEYCODE_RIGHT=275, KEYCODE_UP=273, KEYCODE_DOWN=274,
    KEYCODE_CAPSLOCK=301,
    KEYCODE_RSHIFT=303, KEYCODE_LSHIFT=304, KEYCODE_RCTRL=305, KEYCODE_LCTRL=306,
    KEYCODE_RALT=307, KEYCODE_LALT=308, KEYCODE_RMETA=309, KEYCODE_LMETA=310,
    KEYCODE_LSUPER=311, KEYCODE_RSUPER=312, KEYCODE_MODE=313
};
enum EventType { EVENT_KEYDOWN, EVENT_KEYUP };
enum { KBD_CTRL=1, KBD_ALT=2, KBD_SHIFT=4, KBD_META=8 };
struct Event {
    EventType type;
    struct { KeyCode keycode; int ascii; int flags; } kbd;
    bool kbdRepeat = false;
};
}
enum LEvent { kEventKeyDown,kEventKeyUp };
struct VM {
    struct Codes : std::map<Common::KeyCode,int> {
        bool contains(Common::KeyCode k) { return count(k)!=0; }
    } _KeyCodes;
    int _key=65, _keyCode=12, _keyFlags=0, ticks=1, cooloffs=0;
    int getMacTicks() { return ticks++; }
    void loadSlowdownCooloff() { ++cooloffs; }
    const char *getGameId() { return "test"; }
};
VM *g_director;
struct Score {
    int getSpriteIDOfActiveWidget() { return 7; }
};
#define debug(...) ((void)0)
#define debugC(...) ((void)0)
#define warning(...) ((void)0)
''' + helper + r'''
struct Movie {
    VM *_vm;
    Score score;
    unsigned _lastEventTime=0, _lastKeyTime=0, _lastTimeOut=0;
    bool _timeOutKeyDown=true, mutateDuringHandler=false, handlerResult=false;
    struct Edge { LEvent type; int target,key,code,flags; };
    std::vector<Edge> edges;
    bool processInputEvent(LEvent ev,int target) {
        edges.push_back({ev,target,_vm->_key,_vm->_keyCode,_vm->_keyFlags});
        if (mutateDuringHandler) _vm->_keyFlags=Common::KBD_SHIFT;
        return handlerResult;
    }
    bool processSysEvent(Common::Event &event) {
        Score *sc=&score;
        bool result=true;
        switch(event.type) {
''' + cases + r'''
        default: break;
        }
        return false;
    }
};
int main(int argc,char **argv) {
    assert(argc==2);
    using namespace Common;
    VM vm; g_director=&vm; Movie m{&vm};
    vm._KeyCodes[KEYCODE_A]=1; vm._KeyCodes[KEYCODE_B]=2;
    const KeyCode modifiers[] = {
        KEYCODE_LSHIFT,KEYCODE_RSHIFT,KEYCODE_LCTRL,KEYCODE_RCTRL,
        KEYCODE_LALT,KEYCODE_RALT,KEYCODE_LMETA,KEYCODE_RMETA,
        KEYCODE_LSUPER,KEYCODE_RSUPER,KEYCODE_MODE
    };
    const int flags[] = {KBD_SHIFT,KBD_SHIFT,KBD_CTRL,KBD_CTRL,KBD_ALT,KBD_ALT,
        KBD_META,KBD_META,KBD_META,KBD_META,KBD_ALT};
    for (KeyCode k : modifiers) vm._KeyCodes[k]=int(k);
    std::string mode(argv[1]);
    auto send = [&](EventType type,KeyCode k,int ascii,int flags,bool repeat=false) {
        Event e{type,{k,ascii,flags},repeat};
        return m.processSysEvent(e);
    };
    if (mode=="modifier_down") {
        for (int i=0;i<11;++i) {
            assert(send(EVENT_KEYDOWN,modifiers[i],0,flags[i]));
            assert(vm._key==65 && vm._keyCode==12);
            assert(vm._keyFlags==flags[i] && m.edges.empty());
            assert(!m._lastKeyTime && !m._lastTimeOut && !vm.cooloffs);
        }
    } else if (mode=="modifier_up") {
        for (int i=0;i<11;++i) {
            vm._keyFlags=flags[i];
            bool consumed=send(EVENT_KEYUP,modifiers[i],0,0);
            assert(m.edges.empty() && !vm.cooloffs);
            assert(consumed);
            assert(vm._key==65 && vm._keyCode==12 && vm._keyFlags==0);
        }
    } else if (mode=="up_flags") {
        vm._keyFlags=KBD_CTRL;
        assert(!send(EVENT_KEYUP,KEYCODE_A,97,KBD_ALT));
        assert(m.edges.size()==1 && m.edges[0].flags==KBD_ALT);
        assert(m.edges[0].key==65 && m.edges[0].code==12);
        assert(vm._keyFlags==KBD_ALT);
        m.mutateDuringHandler=true;
        send(EVENT_KEYUP,KEYCODE_B,98,0);
        assert(vm._keyFlags==KBD_SHIFT);
    } else if (mode=="regular") {
        // Arrow values and event arrival cadence must not change.
        unsigned expected=0;
        for (int i=0;i<1000;++i) {
            for (auto k : {KEYCODE_LEFT,KEYCODE_RIGHT,KEYCODE_UP,KEYCODE_DOWN}) {
                int value=k==KEYCODE_LEFT?28:k==KEYCODE_RIGHT?29:k==KEYCODE_UP?30:31;
                vm._KeyCodes[k]=int(k);
                assert(!send(EVENT_KEYDOWN,k,int(k),0,i!=0));
                assert(vm._key==value && vm._keyCode==int(k));
                assert(m.edges.back().type==kEventKeyDown && m.edges.back().target==7);
                assert(m.edges.back().key==value && m.edges.back().flags==0);
                assert(!send(EVENT_KEYUP,k,int(k),0));
                assert(m.edges.back().type==kEventKeyUp && m.edges.back().key==value);
                ++expected;
            }
        }
        assert(m.edges.size()==expected*2 && vm.cooloffs==int(expected));
        assert(m._lastKeyTime==m._lastEventTime && m._lastTimeOut==m._lastKeyTime);
        send(EVENT_KEYDOWN,KEYCODE_A,65,KBD_SHIFT);
        assert(vm._key==65 && vm._keyCode==1 && m.edges.back().flags==KBD_SHIFT);
        send(EVENT_KEYDOWN,KEYCODE_B,98,KBD_CTRL);
        assert(vm._key==98 && vm._keyCode==2 && m.edges.back().flags==KBD_CTRL);
        // Keep the existing lock-key / unmapped-key path rather than invent a policy.
        send(EVENT_KEYDOWN,KEYCODE_CAPSLOCK,0,0);
        assert(m.edges.back().type==kEventKeyDown && vm._keyCode==0);
        m.handlerResult=true;
        assert(send(EVENT_KEYDOWN,KEYCODE_A,97,0));
        assert(send(EVENT_KEYUP,KEYCODE_A,97,0));
    } else assert(false);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    src=Path(tmp)/"test.cpp"
    exe=Path(tmp)/("test.exe" if os.name=="nt" else "test")
    src.write_text(source)
    subprocess.run([os.environ.get("CXX","c++"),"-std=c++17",str(src),"-o",str(exe)],check=True)
    failed=[]
    for mode in ("modifier_down","modifier_up","up_flags","regular"):
        if subprocess.run([str(exe),mode],check=False).returncode:
            failed.append(mode)
    if failed:
        raise SystemExit("Failed Director modifier checks: "+", ".join(failed))
print("Director modifier state: 11 modifier pairs, keyUp flags and 4000 arrow press/release pairs passed")
