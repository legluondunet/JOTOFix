#!/usr/bin/env python3
"""Extract ScummVM production functions and exercise virtual-mouse dispatch.

Usage: python3 test-upstream-virtual-mouse.py /path/to/scummvm
Compiles with a C++17 compiler. Uses simulated input sources and a graphics
manager, not an SDL backend. No game, engine, or copyrighted game data needed.
Exit 1 on lost edges/re-entrant dispatch; 0 when all regressions pass.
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
    pos = source.index('{', start)
    depth = 1
    end = pos + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start:end]


backend = 'backends/modular-backend.cpp'
methods = function(backend, 'void ModularGraphicsBackend::warpMouse(int x, int y)')
# Allow testing unmodified master as well as the candidate patch.
if 'void ModularGraphicsBackend::warpMouseFromEventSource(int x, int y)' in (root / backend).read_text():
    methods += '\n' + function(backend, 'void ModularGraphicsBackend::warpMouseFromEventSource(int x, int y)')

dispatch = '\n'.join(function('common/events.cpp', f'void EventDispatcher::{name}') for name in (
    'dispatch()', 'dispatchEvent(const Event &event)', 'dispatchPoll()'
))
purge = function('backends/events/default/default-events.cpp', 'void DefaultEventManager::purgeMouseEvents()')
notify = function('backends/events/default/default-events.h', 'bool notifyEvent(const Common::Event &ev) override')
virtual_mouse = function('backends/keymapper/virtual-mouse.cpp', 'bool VirtualMouse::pollEvent(Event &event)')

harness = r'''
#include <cassert>
#include <cstdint>
#include <deque>
#include <iostream>
#include <vector>
using uint32 = uint32_t;
using int16 = int16_t;
template<class T> T CLIP(T v,T lo,T hi) {return v<lo?lo:v>hi?hi:v;}
namespace Common {
struct Point { int16 x=0,y=0; Point()=default; Point(int a,int b):x(a),y(b){} Point operator+(Point b) const { return {x+b.x,y+b.y}; } };
struct Rect { int w=0,h=0; Rect()=default; Rect(int a,int b):w(a),h(b){} int width()const{return w;} int height()const{return h;} };
enum Type { EVENT_MOUSEMOVE, EVENT_LBUTTONDOWN, EVENT_LBUTTONUP, EVENT_RBUTTONDOWN, EVENT_RBUTTONUP,
    EVENT_WHEELUP, EVENT_WHEELDOWN, EVENT_MBUTTONDOWN, EVENT_MBUTTONUP, EVENT_X1BUTTONDOWN, EVENT_X1BUTTONUP,
    EVENT_X2BUTTONDOWN, EVENT_X2BUTTONUP, EVENT_KEYDOWN, EVENT_KEYUP,
    EVENT_JOYBUTTON_DOWN, EVENT_JOYBUTTON_UP, EVENT_CUSTOM_BACKEND_ACTION_START,
    EVENT_CUSTOM_BACKEND_ACTION_END, EVENT_CUSTOM_ENGINE_ACTION_START, EVENT_CUSTOM_ENGINE_ACTION_END };
struct Event { Type type=EVENT_MOUSEMOVE; Point mouse,relMouse; int serial=0; };
template<class T> struct Queue {std::deque<T> data; bool empty()const{return data.empty();} void push(T e){data.push_back(e);} T pop(){T e=data.front();data.pop_front();return e;}};
template<class T> using List=std::vector<T>;
struct EventSource {virtual bool pollEvent(Event&)=0; virtual bool allowMapping(){return true;} virtual ~EventSource()=default;};
struct EventObserver {virtual bool notifyEvent(const Event&)=0; virtual void notifyPoll(){} virtual ~EventObserver()=default;};
struct Mapper { bool mapEvent(const Event &e,List<Event>& dst) {
    // Minimal simulated controller mapping: production dispatcher calls it.
    if(e.type!=EVENT_JOYBUTTON_DOWN && e.type!=EVENT_JOYBUTTON_UP) return false;
    auto m=e; m.type=e.type==EVENT_JOYBUTTON_DOWN?EVENT_LBUTTONDOWN:EVENT_LBUTTONUP; dst.push_back(m); return true;
}};
struct EventDispatcher {
    struct Source{EventSource* source; bool ignore=false;};
    struct Observer{EventObserver* observer; bool poll=false;};
    struct Mapping{Mapper* mapper;};
    std::vector<Source> _sources; std::vector<Observer> _observers; std::vector<Mapping> _mappers;
    void dispatch(); void dispatchEvent(const Event&); void dispatchPoll();
};
struct VirtualMouse : EventSource {
    float _mouseVelocityX=1,_mouseVelocityY=1,_slowModifier=1,_subPixelRemainderX=0,_subPixelRemainderY=0;
    uint32 _lastUpdateMillis=0;
    static constexpr int kUpdateDelay=16,kDefaultScreenWidth=640;
    bool pollEvent(Event&) override; bool allowMapping() override {return false;}
};
struct InputSource:EventSource {
    std::deque<Event> q;
    bool pollEvent(Event& e) override {if(q.empty())return false;e=q.front();q.pop_front();return true;}
};
struct PollObserver:EventObserver {
    unsigned polls=0; bool notifyEvent(const Event&) override{return false;} void notifyPoll() override{++polls;}
};
}
using Common::Event; using Common::Point; using namespace Common;
constexpr int LBUTTON=1,RBUTTON=2;
struct DefaultEventManager:EventObserver {
    Common::Queue<Common::Event> _eventQueue;
    EventDispatcher _dispatcher; Point _mousePos{100,100}; int _buttonState=0;
    NOTIFY_BODY
    void purgeMouseEvents(); Point getMousePos() {return _mousePos;}
};
struct GraphicsManager {unsigned warps=0;Point pos;void warpMouse(int x,int y){++warps;pos={x,y};}};
struct Recorder { bool active=false; bool isWarpingMouse(){return active;} } g_eventRec;
struct ModularGraphicsBackend {
    DefaultEventManager* _eventManager; GraphicsManager* _graphicsManager;
    uint32 ms=0; void warpMouse(int x,int y); void warpMouseFromEventSource(int x,int y);
    DefaultEventManager* getEventManager(){return _eventManager;}
    uint32 getMillis(bool){return ms;} bool isOverlayVisible(){return false;}
    int getOverlayHeight(){return 1080;} int getOverlayWidth(){return 1920;}
    int getWidth(){return 640;} int getHeight(){return 480;}
};
ModularGraphicsBackend* g_system;
''' .replace('NOTIFY_BODY', notify) + '\n' + purge + '\n' + methods + '\nnamespace Common {\n' + dispatch + '\n' + virtual_mouse + r'''
}

static unsigned failures=0;
static void check(bool passed,const char* msg) { if(!passed){std::cerr<<"FAIL: "<<msg<<"\n";++failures;} }
static Event ev(Type type,int serial){return Event{type,{100,100},{},serial};}
static std::vector<int> serials(const Queue<Event>& q){std::vector<int> r;for(const auto&e:q.data)r.push_back(e.type==EVENT_MOUSEMOVE?0:e.serial);return r;}
int main(){
    DefaultEventManager em; GraphicsManager gfx; ModularGraphicsBackend sys{&em,&gfx};g_system=&sys;
    VirtualMouse mouse; InputSource input; Mapper mapper; PollObserver observer;
    em._dispatcher._sources={{&input,false},{&mouse,false}};
    em._dispatcher._observers={{&observer,true},{&em,false}};
    em._dispatcher._mappers={{&mapper}};
    // Press already consumed by the engine before the stick moves; losing its release is destructive.
    em._buttonState=LBUTTON;
    input.q={ev(EVENT_JOYBUTTON_UP,1)};
    sys.ms=16; em._dispatcher.dispatch();
    check(serials(em._eventQueue)==std::vector<int>({1,0}) && em._eventQueue.data.front().type==EVENT_LBUTTONUP && em._eventQueue.data.back().type==EVENT_MOUSEMOVE,"controller release must arrive before generated move");
    check(observer.polls==1,"virtual movement must not dispatch recursively");
    check(gfx.warps==1 && gfx.pos.x==110 && gfx.pos.y==110,"virtual cursor coordinates");
    std::cout<<"Single release: queued serials";for(int s:serials(em._eventQueue))std::cout<<' '<<s;std::cout<<", dispatch polls="<<observer.polls<<'\n';
    unsigned badFifo=0,badPolls=0;
    for(int i=1;i<=1000;++i){
        em._eventQueue.data.clear(); em._mousePos={100,100};
        // Existing physical click plus new raw controller button/physical mouse/wheel/keyboard edges.
        em._eventQueue.push(ev(EVENT_LBUTTONDOWN,1));
        input.q={ev(EVENT_JOYBUTTON_DOWN,2),ev(EVENT_RBUTTONDOWN,3),ev(EVENT_JOYBUTTON_UP,4),ev(EVENT_KEYDOWN,5),
            ev(EVENT_RBUTTONUP,6),ev(EVENT_WHEELUP,7),ev(EVENT_MBUTTONDOWN,8),ev(EVENT_MBUTTONUP,9),ev(EVENT_X1BUTTONDOWN,10),
            ev(EVENT_X1BUTTONUP,11),ev(EVENT_LBUTTONUP,12),ev(EVENT_KEYUP,13)};
        auto before=observer.polls; sys.ms+=16; em._dispatcher.dispatch();
        if(serials(em._eventQueue)!=std::vector<int>({1,2,3,4,5,6,7,8,9,10,11,12,13,0})) ++badFifo;
        if(observer.polls!=before+1) ++badPolls;
    }
    std::cout<<"1000 batches: "<<badFifo<<" lost/reordered batches, "<<badPolls<<" nested dispatches\n";
    check(badFifo==0,"FIFO input preservation during virtual movement"); check(badPolls==0,"non-reentrant dispatch");
    // A stationary virtual mouse must not warp or consume any click.
    mouse._mouseVelocityX=mouse._mouseVelocityY=0;
    auto warps=gfx.warps; auto polls=observer.polls;em._eventQueue.data.clear();input.q={ev(EVENT_LBUTTONUP,1)};
    sys.ms+=16;em._dispatcher.dispatch();
    check(serials(em._eventQueue)==std::vector<int>({1}) && gfx.warps==warps && observer.polls==polls+1,"stationary input unaffected");
    // Engine-requested warp intentionally purges mouse edges, but preserves keyboard input and synchronizes buttons.
    em._eventQueue.data.clear();em._buttonState=0;input.q={ev(EVENT_LBUTTONDOWN,1),ev(EVENT_KEYDOWN,2),ev(EVENT_RBUTTONDOWN,3),ev(EVENT_LBUTTONUP,4)};
    sys.warpMouse(25,30);
    check(serials(em._eventQueue)==std::vector<int>({2}) && em._buttonState==RBUTTON,"engine warp retains existing purge and button state");
    check(gfx.pos.x==25 && gfx.pos.y==30,"engine warp coordinates");
#ifdef ENABLE_EVENTRECORDER
    g_eventRec.active=true; em._eventQueue.data.clear();em._eventQueue.push(ev(EVENT_LBUTTONUP,1));polls=observer.polls;
    sys.warpMouse(5,5);
    check(serials(em._eventQueue)==std::vector<int>({1}) && observer.polls==polls,"recorder's existing direct warp branch");
#endif
    std::cout<<(failures?"FAIL":"PASS")<<" ("<<failures<<" assertions)\n";
    return failures?1:0;
}
'''

with tempfile.TemporaryDirectory() as tmp:
    source = pathlib.Path(tmp) / 'test.cpp'
    source.write_text(harness)
    exe = pathlib.Path(tmp) / 'test'
    failures = 0
    for extra in ([], ['-DENABLE_EVENTRECORDER']):
        print('Configuration:', 'event recorder compiled' if extra else 'standard', flush=True)
        subprocess.run([os.environ.get('CXX', 'c++'), '-std=c++17', *extra, str(source), '-o', str(exe)], check=True)
        failures += subprocess.run([str(exe)]).returncode != 0
    sys.exit(bool(failures))
