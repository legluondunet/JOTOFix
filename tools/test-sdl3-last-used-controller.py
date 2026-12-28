#!/usr/bin/env python3
"""Exercise the actual SDL3 controller registry, input selection and handoff."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1]) / "backends/events/sdl"
cpp = (root / "sdl3-events.cpp").read_text()
header = (root / "sdl-events.h").read_text()
common = (root / "sdl-common-events.cpp").read_text()
members = header.split("SDL_Gamepad *_controller;", 1)[1].split("#elif", 1)[0]
methods = cpp[cpp.index("SdlEventSource::SDL3ControllerDevice *SdlEventSource::findControllerDevice("):
              cpp.index("uint32 SdlEventSource::obtainUnicode(")]
raw = common[common.index("int SdlEventSource::mapSDLJoystickButtonToOSystem("):
             common.index("bool SdlEventSource::remapKey(")]
assert "if (pollControllerTransition(event))" in cpp
assert "return dispatchControllerInput(ev, event);" in cpp

source = r'''
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <cstdlib>
#include <deque>
#include <map>
#include <string>
#include <vector>
using int8 = int8_t;
using int16 = int16_t;
using uint8 = uint8_t;
using uint = unsigned;
using Uint8 = uint8_t;
using Sint16 = int16_t;
using SDL_JoystickID = unsigned;
#define SDL_VERSION_ATLEAST(a,b,c) 1
#define ARRAYSIZE(a) (sizeof(a)/sizeof((a)[0]))
enum SDL_GamepadAxis { SDL_GAMEPAD_AXIS_LEFTX=0, SDL_GAMEPAD_AXIS_COUNT=6 };
enum { SDL_HAT_CENTERED=0, SDL_HAT_UP=1, SDL_HAT_RIGHT=2, SDL_HAT_DOWN=4, SDL_HAT_LEFT=8 };
enum {
    SDL_EVENT_GAMEPAD_BUTTON_DOWN=1, SDL_EVENT_GAMEPAD_BUTTON_UP,
    SDL_EVENT_GAMEPAD_AXIS_MOTION, SDL_EVENT_JOYSTICK_BUTTON_DOWN,
    SDL_EVENT_JOYSTICK_BUTTON_UP, SDL_EVENT_JOYSTICK_AXIS_MOTION,
    SDL_EVENT_JOYSTICK_HAT_MOTION
};
struct SDL_Joystick {
    SDL_JoystickID id;
    bool gamepad;
    bool fail = false;
    int refs = 0;
    int16 axes[8] = {};
    int16 initial[8] = {};
    bool initialAvailable = true;
    uint8 hat = 0;
};
struct SDL_Gamepad { SDL_Joystick *device; };
struct SDL_JoyDeviceEvent { SDL_JoystickID which; };
struct SDL_ButtonEvent { SDL_JoystickID which; uint8 button; };
struct SDL_AxisEvent { SDL_JoystickID which; uint8 axis; int16 value; };
struct SDL_HatEvent { SDL_JoystickID which; uint8 value; };
struct SDL_Event {
    int type = 0;
    SDL_ButtonEvent gbutton{}, jbutton{};
    SDL_AxisEvent gaxis{}, jaxis{};
    SDL_HatEvent jhat{};
};
namespace Common {
enum {
    EVENT_INVALID=0, EVENT_INPUT_CHANGED, EVENT_JOYBUTTON_DOWN, EVENT_JOYBUTTON_UP,
    EVENT_JOYAXIS_MOTION
};
enum JoystickButton {
    JOYSTICK_BUTTON_INVALID, JOYSTICK_BUTTON_A, JOYSTICK_BUTTON_B, JOYSTICK_BUTTON_X,
    JOYSTICK_BUTTON_Y, JOYSTICK_BUTTON_BACK, JOYSTICK_BUTTON_GUIDE, JOYSTICK_BUTTON_START,
    JOYSTICK_BUTTON_LEFT_STICK, JOYSTICK_BUTTON_RIGHT_STICK, JOYSTICK_BUTTON_LEFT_SHOULDER,
    JOYSTICK_BUTTON_RIGHT_SHOULDER, JOYSTICK_BUTTON_DPAD_UP, JOYSTICK_BUTTON_DPAD_DOWN,
    JOYSTICK_BUTTON_DPAD_LEFT, JOYSTICK_BUTTON_DPAD_RIGHT, JOYSTICK_BUTTON_DPAD_CENTER
};
struct Event { int type=0; struct { uint8 axis=0, button=0; int16 position=0; } joystick; };
template<class T> struct Array : std::vector<T> {
    void remove_at(size_t i) { this->erase(this->begin()+i); }
};
template<class T> struct Queue {
    std::deque<T> data;
    void push(const T &v) { data.push_back(v); }
    T pop() { T v=data.front(); data.pop_front(); return v; }
    bool empty() const { return data.empty(); }
};
}
static std::map<SDL_JoystickID, SDL_Joystick> devices;
static std::vector<SDL_JoystickID> enumeration;
static bool connected(SDL_JoystickID id) {
    return std::find(enumeration.begin(), enumeration.end(), id) != enumeration.end();
}
static SDL_Joystick &connect(SDL_JoystickID id, bool gamepad=true, bool fail=false) {
    auto entry = devices.emplace(id, SDL_Joystick{id, gamepad, fail});
    enumeration.push_back(id);
    return entry.first->second;
}
static void disconnect(SDL_JoystickID id) {
    enumeration.erase(std::remove(enumeration.begin(), enumeration.end(), id), enumeration.end());
}
static SDL_JoystickID *SDL_GetJoysticks(int *n) {
    *n = (int)enumeration.size();
    auto *ids = (SDL_JoystickID *)malloc(sizeof(SDL_JoystickID) * (*n+1));
    std::copy(enumeration.begin(), enumeration.end(), ids);
    ids[*n] = 0;
    return ids;
}
static bool SDL_IsGamepad(SDL_JoystickID id) { return connected(id) && devices.at(id).gamepad; }
static SDL_Joystick *SDL_OpenJoystick(SDL_JoystickID id) {
    if (!connected(id) || devices.at(id).fail) return nullptr;
    auto &device = devices.at(id);
    ++device.refs;
    return &device;
}
static void SDL_CloseJoystick(SDL_Joystick *device) { assert(device->refs > 0); --device->refs; }
static SDL_Gamepad *SDL_OpenGamepad(SDL_JoystickID id) {
    auto *device = SDL_OpenJoystick(id);
    return device ? new SDL_Gamepad{device} : nullptr;
}
static void SDL_CloseGamepad(SDL_Gamepad *pad) { SDL_CloseJoystick(pad->device); delete pad; }
static const char *SDL_GetGamepadName(SDL_Gamepad *) { return "test gamepad"; }
static const char *SDL_GetJoystickName(SDL_Joystick *) { return "test joystick"; }
static const char *SDL_GetJoystickNameForID(SDL_JoystickID id) { return connected(id) ? "test device" : nullptr; }
static int SDL_GetNumJoystickAxes(SDL_Joystick *) { return 8; }
static int SDL_GetNumJoystickHats(SDL_Joystick *) { return 1; }
static Uint8 SDL_GetJoystickHat(SDL_Joystick *j, int) { return j->hat; }
static Sint16 SDL_GetJoystickAxis(SDL_Joystick *j, int axis) { return j->axes[axis]; }
static Sint16 SDL_GetGamepadAxis(SDL_Gamepad *g, SDL_GamepadAxis axis) { return g->device->axes[axis]; }
static bool SDL_GetJoystickAxisInitialState(SDL_Joystick *j, int axis, Sint16 *state) {
    if (!j->initialAvailable) return false;
    *state = j->initial[axis];
    return true;
}
static const char *SDL_GetError() { return "simulated open failure"; }
static void SDL_free(void *p) { free(p); }
template<class... T> void debug(const char *, T...) {}
template<class... T> void warning(const char *, T...) {}
struct { int index=0; int getInt(const char *) { return index; } } ConfMan;

struct SdlEventSource {
    SDL_Gamepad *_controller = nullptr;
    SDL_Joystick *_joystick = nullptr;
    uint8 _lastHatPosition = SDL_HAT_CENTERED;
''' + members + r'''
    ~SdlEventSource() { closeJoystick(); }
    void openJoystick(int);
    void closeJoystick();
    bool isJoystickConnected() const;
    bool handleJoystickAdded(const SDL_JoyDeviceEvent &, Common::Event &);
    bool handleJoystickRemoved(const SDL_JoyDeviceEvent &, Common::Event &);
    int mapSDLControllerButtonToOSystem(Uint8);
    int mapSDLJoystickButtonToOSystem(Uint8);
    bool handleControllerButton(const SDL_Event &, Common::Event &, bool);
    bool handleControllerAxisMotion(const SDL_Event &, Common::Event &);
    bool handleJoyButtonDown(SDL_Event &, Common::Event &);
    bool handleJoyButtonUp(SDL_Event &, Common::Event &);
    bool handleJoyAxisMotion(SDL_Event &, Common::Event &);
    bool handleJoyHatMotion(SDL_Event &, Common::Event &);
    using Events = std::vector<Common::Event>;
    Events finish(bool handled, Common::Event event) {
        Events result;
        if (handled) result.push_back(event);
        while (pollControllerTransition(event)) result.push_back(event);
        assert(_controllerEvents.empty() && !_pendingControllerInput);
        return result;
    }
    Events added(SDL_JoystickID id) {
        Common::Event ev;
        bool handled = handleJoystickAdded({id}, ev);
        return finish(handled, ev);
    }
    Events removed(SDL_JoystickID id) {
        disconnect(id);
        Common::Event ev;
        bool handled = handleJoystickRemoved({id}, ev);
        return finish(handled, ev);
    }
    Events input(SDL_Event ev) {
        Common::Event event;
        bool handled = dispatchControllerInput(ev, event);
        return finish(handled, event);
    }
    Events button(SDL_JoystickID id, uint8 button, bool down, bool mapped=true) {
        SDL_Event ev;
        ev.type = mapped ? (down ? SDL_EVENT_GAMEPAD_BUTTON_DOWN : SDL_EVENT_GAMEPAD_BUTTON_UP)
                         : (down ? SDL_EVENT_JOYSTICK_BUTTON_DOWN : SDL_EVENT_JOYSTICK_BUTTON_UP);
        ev.gbutton=ev.jbutton={id,button};
        return input(ev);
    }
    Events axis(SDL_JoystickID id, uint8 axis, int16 value, bool mapped=true) {
        SDL_Event ev;
        ev.type = mapped ? SDL_EVENT_GAMEPAD_AXIS_MOTION : SDL_EVENT_JOYSTICK_AXIS_MOTION;
        ev.gaxis=ev.jaxis={id,axis,value};
        return input(ev);
    }
    Events hat(SDL_JoystickID id, uint8 value) {
        SDL_Event ev;
        ev.type=SDL_EVENT_JOYSTICK_HAT_MOTION;
        ev.jhat={id,value};
        return input(ev);
    }
    void check(SDL_JoystickID id, unsigned opened) {
        assert(_activeJoystickId == id);
        assert((_controller || _joystick) == (id != 0));
        assert(_controllerDevices.size() == opened);
        assert(isJoystickConnected() == (opened != 0));
        for (auto &entry : devices) {
            assert(entry.second.refs == (findControllerDevice(entry.first) ? 1 : 0));
        }
    }
};
''' + methods + raw + r'''
using namespace Common;
static void checkTypes(const SdlEventSource::Events &ev, std::initializer_list<int> types) {
    assert(ev.size() == types.size());
    size_t i=0;
    for (int type : types) assert(ev[i++].type == type);
}
int main(int argc, char **argv) {
    std::string mode=argv[1];
    {
    SdlEventSource s;
    if (mode == "multiple") {
        connect(8); connect(9); connect(21);
        s.openJoystick(0);
        s.check(8,3);
        assert(s.added(8).empty() && s.added(9).empty());
        auto r=s.button(8,0,true); checkTypes(r,{EVENT_JOYBUTTON_DOWN});
        assert(r[0].joystick.button==JOYSTICK_BUTTON_A);
        checkTypes(s.axis(8,0,20000),{EVENT_JOYAXIS_MOTION});
        assert(s.axis(9,0,3000).empty()); // drift does not steal
        assert(s.button(9,0,false).empty());
        assert(s.button(9,0,true,false).empty()); // raw duplicates ignored
        r=s.button(9,1,true);
        checkTypes(r,{EVENT_JOYAXIS_MOTION,EVENT_JOYBUTTON_UP,EVENT_INPUT_CHANGED,EVENT_JOYBUTTON_DOWN});
        assert(r[0].joystick.position==0 && r[1].joystick.button==JOYSTICK_BUTTON_A);
        assert(r[3].joystick.button==JOYSTICK_BUTTON_B);
        s.check(9,3);
        assert(s.axis(8,0,21000).empty()); // previously held stick cannot take back control
        assert(s.axis(8,0,0).empty());
        assert(s.button(8,0,false).empty()); // prior release already sent
        r=s.axis(8,0,-20000);
        checkTypes(r,{EVENT_JOYBUTTON_UP,EVENT_INPUT_CHANGED,EVENT_JOYAXIS_MOTION});
        assert(r.back().joystick.position==-20000);
        s.check(8,3);
        r=s.removed(8);
        checkTypes(r,{EVENT_JOYAXIS_MOTION,EVENT_INPUT_CHANGED});
        assert(r[0].joystick.position==0);
        s.check(0,2);
        connect(22);
        assert(s.added(22).empty()); s.check(0,3);
        checkTypes(s.button(21,0,true),{EVENT_INPUT_CHANGED,EVENT_JOYBUTTON_DOWN});
        s.check(21,3);
        checkTypes(s.button(22,0,true),{EVENT_JOYBUTTON_UP,EVENT_INPUT_CHANGED,EVENT_JOYBUTTON_DOWN});
        s.check(22,3);
        assert(s.button(8,0,true).empty()); // stale disconnected ID
        checkTypes(s.button(22,0,false),{EVENT_JOYBUTTON_UP});
    } else if (mode == "axes") {
        connect(1);
        auto &held=connect(2); held.axes[0]=20000; // held on connection
        s.openJoystick(0); s.check(1,2);
        assert(s.axis(2,0,24000).empty());
        assert(s.axis(2,0,0).empty());
        assert(s.axis(2,0,11999).empty());
        checkTypes(s.axis(2,0,12000),{EVENT_INPUT_CHANGED,EVENT_JOYAXIS_MOTION});
        s.check(2,2);
        auto r=s.axis(2,0,500); // sensitivity unchanged once active
        checkTypes(r,{EVENT_JOYAXIS_MOTION}); assert(r[0].joystick.position==500);
        checkTypes(s.axis(1,4,15000),{EVENT_JOYAXIS_MOTION,EVENT_INPUT_CHANGED,EVENT_JOYAXIS_MOTION});
        assert(s.axis(2,0,2000).empty());
        s.check(1,2);
        assert(s.button(2,255,true).empty()); // unsupported button not activity
    } else if (mode == "raw") {
        connect(1);
        auto &raw=connect(2,false);
        raw.initial[4]=raw.axes[4]=-32768;
        s.openJoystick(0); s.check(1,2);
        assert(s.axis(2,4,-32768,false).empty());
        assert(s.axis(2,4,-30000,false).empty());
        checkTypes(s.axis(2,4,-18000,false),{EVENT_INPUT_CHANGED,EVENT_JOYAXIS_MOTION});
        s.check(2,2);
        checkTypes(s.hat(2,SDL_HAT_UP|SDL_HAT_RIGHT),{EVENT_JOYBUTTON_DOWN,EVENT_JOYBUTTON_DOWN});
        auto r=s.button(1,0,true);
        checkTypes(r,{EVENT_JOYAXIS_MOTION,EVENT_JOYBUTTON_UP,EVENT_JOYBUTTON_UP,EVENT_INPUT_CHANGED,EVENT_JOYBUTTON_DOWN});
        assert(r[1].joystick.button==JOYSTICK_BUTTON_DPAD_UP);
        assert(r[2].joystick.button==JOYSTICK_BUTTON_DPAD_RIGHT);
        assert(s.hat(2,SDL_HAT_UP|SDL_HAT_RIGHT).empty()); // held hat does not reclaim
        assert(s.hat(2,0).empty());
        checkTypes(s.hat(2,SDL_HAT_LEFT),{EVENT_JOYBUTTON_UP,EVENT_INPUT_CHANGED,EVENT_JOYBUTTON_DOWN});
        s.check(2,2);
        checkTypes(s.hat(2,0),{EVENT_JOYBUTTON_UP});
    } else if (mode == "hotplug") {
        s.openJoystick(0); s.check(0,0);
        connect(1); checkTypes(s.added(1),{EVENT_INPUT_CHANGED}); s.check(1,1);
        connect(2,true,true); assert(s.added(2).empty()); s.check(1,1);
        assert(s.button(2,0,true).empty());
        checkTypes(s.button(1,0,true),{EVENT_JOYBUTTON_DOWN});
        checkTypes(s.removed(1),{EVENT_JOYBUTTON_UP,EVENT_INPUT_CHANGED}); s.check(0,0);
        connect(3); checkTypes(s.added(3),{EVENT_INPUT_CHANGED}); s.check(3,1);
        checkTypes(s.button(3,0,true),{EVENT_JOYBUTTON_DOWN});
        connect(4); assert(s.added(4).empty()); s.check(3,2);
        checkTypes(s.removed(3),{EVENT_JOYBUTTON_UP,EVENT_INPUT_CHANGED}); s.check(4,1);
        checkTypes(s.button(4,0,true),{EVENT_JOYBUTTON_DOWN});
    } else if (mode == "disabled") {
        ConfMan.index=-1;
        connect(1); s.openJoystick(-1); s.check(0,0);
        assert(s.added(1).empty() && s.button(1,0,true).empty());
    } else if (mode == "index") {
        ConfMan.index=1;
        connect(1); connect(2); s.openJoystick(1); s.check(2,2);
        checkTypes(s.button(1,0,true),{EVENT_INPUT_CHANGED,EVENT_JOYBUTTON_DOWN}); s.check(1,2);
        assert(s.removed(2).empty()); s.check(1,1);
    } else assert(false);
    }
    for (auto &entry : devices) assert(entry.second.refs == 0);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "test.cpp"
    exe = Path(tmp) / ("test.exe" if os.name == "nt" else "test")
    src.write_text(source)
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", str(src), "-o", str(exe)], check=True)
    for mode in ("multiple", "axes", "raw", "hotplug", "disabled", "index"):
        subprocess.run([str(exe), mode], check=True)
print("SDL3 last-used controller: registry, ordered handoff, first action, drift/held-input protection, raw hat/axes, reconnect and cleanup passed")
