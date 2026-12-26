#!/usr/bin/env python3
"""Exercise the actual patched virtual-mouse poll and modular warp methods.
Run: python3 tools/test-virtual-mouse-warp.py /path/to/patched/scummvm
The small doubles model a FIFO event queue and a graphics backend; this
is a source-level regression, not a substitute for SDL/Director playtesting.
"""
import os
import pathlib
import subprocess
import sys
import tempfile

root = pathlib.Path(sys.argv[1])
def function(path, signature):
    source = (root / path).read_text()
    start = source.index(signature)
    pos = source.index("{", start)
    depth = 1
    end = pos + 1
    while depth:
        if source[end] == "{":
            depth += 1
        elif source[end] == "}":
            depth -= 1
        end += 1
    return source[start:end]

backend = "backends/modular-backend.cpp"
methods = "\n".join(function(backend, signature) for signature in (
    "void ModularGraphicsBackend::warpMouse(int x, int y)",
    "void ModularGraphicsBackend::warpMouseFromEventSource(int x, int y)",
))
virtual_mouse = function("backends/keymapper/virtual-mouse.cpp", "bool VirtualMouse::pollEvent(Event &event)")
harness = r"""
#include <cassert>
#include <cstdint>
#include <deque>
#include <iostream>
using uint32 = uint32_t;
using int16 = int16_t;
template<class T> T CLIP(T value, T low, T high) {
    return value < low ? low : (value > high ? high : value);
}
namespace Common {
struct Point {
    int16 x=0, y=0;
    Point() = default;
    Point(int a,int b): x(a),y(b) {}
    Point operator+(Point b) const { return Point(x+b.x,y+b.y); }
};
struct Rect {
    int w=0,h=0;
    Rect() = default;
    Rect(int a,int b):w(a),h(b){}
    int width() const { return w; }
    int height() const { return h; }
};
enum Type { EVENT_MOUSEMOVE, LEFT_DOWN, LEFT_UP, RIGHT_DOWN, RIGHT_UP, KEY_DOWN };
struct Event { Type type=EVENT_MOUSEMOVE; Point mouse, relMouse; };
}
using Common::Event;
using Common::Point;
struct Keymapper { bool enabled=true; bool isEnabled() const { return enabled; } };
struct EventManager {
    Keymapper keys;
    std::deque<Common::Type> queue;
    Point position{100,100};
    unsigned purges=0;
    Keymapper *getKeymapper() { return &keys; }
    Point getMousePos() { return position; }
    void purgeMouseEvents() {
        ++purges;
        std::deque<Common::Type> kept;
        for (auto e:queue) if(e==Common::KEY_DOWN) kept.push_back(e);
        queue=kept;
    }
};
struct GraphicsManager {
    unsigned warps=0;
    Point position;
    void warpMouse(int x,int y) { ++warps; position=Point(x,y); }
};
struct Recorder { bool active=false; bool isWarpingMouse() {return active;} } g_eventRec;
struct ModularGraphicsBackend {
    EventManager *_eventManager;
    GraphicsManager *_graphicsManager;
    void warpMouse(int x,int y);
    void warpMouseFromEventSource(int x,int y);
    uint32 ms=0;
    EventManager *getEventManager() { return _eventManager; }
    uint32 getMillis(bool) { return ms; }
    bool isOverlayVisible() { return false; }
    int getOverlayHeight() { return 1080; }
    int getOverlayWidth() { return 1920; }
    int getWidth() { return 640; }
    int getHeight() { return 480; }
};
ModularGraphicsBackend *g_system;
namespace Common {
struct VirtualMouse {
    int16 _inputAxisPositionX=0,_inputAxisPositionY=0;
    float _mouseVelocityX=1,_mouseVelocityY=1,_slowModifier=1;
    float _subPixelRemainderX=0,_subPixelRemainderY=0;
    uint32 _lastUpdateMillis=0;
    static constexpr int kUpdateDelay=16,kDefaultScreenWidth=640;
    bool pollEvent(Event &event);
};
}
""" + methods + "\nnamespace Common {\n" + virtual_mouse + r"""
}
int main() {
    EventManager em;
    GraphicsManager gfx;
    ModularGraphicsBackend sys{&em,&gfx};
    g_system=&sys;
    Common::VirtualMouse mouse;
    // Keep press, release and unrelated keys in FIFO order, including
    // left/right interleaving and fast successive clicks during stick motion.
    for (unsigned i=0;i<1000;++i) {
        em.queue={Common::LEFT_DOWN,Common::RIGHT_DOWN,Common::LEFT_UP,
                  Common::KEY_DOWN,Common::RIGHT_UP,Common::LEFT_DOWN,Common::LEFT_UP};
        const auto expected=em.queue;
        em.position={100,100};
        sys.ms+=16;
        Event event;
        assert(mouse.pollEvent(event));
        assert(event.type==Common::EVENT_MOUSEMOVE);
        assert(event.mouse.x==110 && event.mouse.y==110);
        assert(gfx.position.x==110 && gfx.position.y==110);
        assert(em.purges==0 && em.queue==expected);
    }
    assert(gfx.warps==1000);
    // Normal engine warps still intentionally purge; recorder's direct
    // warp preserves the existing no-purge branch.
    sys.warpMouse(25,30);
    assert(em.purges==1 && em.queue==std::deque<Common::Type>{Common::KEY_DOWN});
#ifdef ENABLE_EVENTRECORDER
    g_eventRec.active=true;
    em.queue={Common::LEFT_DOWN,Common::LEFT_UP};
    sys.warpMouse(5,5);
    assert(em.purges==1 && em.queue.size()==2);
#endif
    std::cout << "PASS: 1000 virtual pointer moves preserve all pending button edges and keyboard events\n";
}
"""
with tempfile.TemporaryDirectory() as tmp:
    source = pathlib.Path(tmp) / "test.cpp"
    source.write_text(harness)
    exe = pathlib.Path(tmp) / "test"
    for extra in ([], ["-DENABLE_EVENTRECORDER"]):
        subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", *extra, str(source), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)
