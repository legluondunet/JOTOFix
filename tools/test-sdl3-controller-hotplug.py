#!/usr/bin/env python3
"""Exercise the actual SDL3 hotplug handlers against deterministic device enumerations."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1]) / "backends/events/sdl"
cpp = (root / "sdl3-events.cpp").read_text()
header = (root / "sdl-events.h").read_text()
methods = cpp[cpp.index("void SdlEventSource::openJoystick("):cpp.index("int SdlEventSource::mapSDLControllerButtonToOSystem(")]
members = header.split("SDL_Gamepad *_controller;", 1)[1].split("#elif", 1)[0]
source = r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
#include <vector>
#include <algorithm>
using SDL_JoystickID = unsigned;
struct SDL_GUID { unsigned char data[16]; };
struct SDL_Joystick {
    SDL_JoystickID id;
    SDL_GUID guid;
    std::string serial;
    bool gamepad;
    bool fail = false;
    int refs = 0;
};
struct SDL_Gamepad { SDL_Joystick *device; };
struct SDL_JoyDeviceEvent { SDL_JoystickID which; };
namespace Common {
using String = std::string;
enum { EVENT_INPUT_CHANGED = 123 };
struct Event { int type = 0; };
}
static std::map<SDL_JoystickID, SDL_Joystick> devices;
static std::vector<SDL_JoystickID> enumeration;
static bool connected(SDL_JoystickID id) {
    return std::find(enumeration.begin(), enumeration.end(), id) != enumeration.end();
}
static void connect(SDL_JoystickID id, int model, std::string serial, bool gamepad=true, bool fail=false) {
    devices.emplace(id, SDL_Joystick{id, SDL_GUID{(unsigned char)model}, serial, gamepad, fail});
    enumeration.push_back(id);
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
static SDL_GUID SDL_GetJoystickGUIDForID(SDL_JoystickID id) {
    return connected(id) ? devices.at(id).guid : SDL_GUID{};
}
static bool SDL_IsGamepad(SDL_JoystickID id) {
    return connected(id) && devices.at(id).gamepad;
}
static SDL_Joystick *SDL_OpenJoystick(SDL_JoystickID id) {
    if (!connected(id) || devices.at(id).fail) return nullptr;
    auto &device = devices.at(id);
    ++device.refs;
    return &device;
}
static void SDL_CloseJoystick(SDL_Joystick *device) {
    assert(device->refs > 0);
    --device->refs;
}
static SDL_Gamepad *SDL_OpenGamepad(SDL_JoystickID id) {
    auto *device = SDL_OpenJoystick(id);
    return device ? new SDL_Gamepad{device} : nullptr;
}
static SDL_Joystick *SDL_GetGamepadJoystick(SDL_Gamepad *pad) { return pad->device; }
static void SDL_CloseGamepad(SDL_Gamepad *pad) { SDL_CloseJoystick(pad->device); delete pad; }
static const char *SDL_GetJoystickNameForID(SDL_JoystickID id) { return connected(id) ? "test device" : nullptr; }
static const char *SDL_GetGamepadName(SDL_Gamepad *pad) { return "test gamepad"; }
static const char *SDL_GetJoystickName(SDL_Joystick *device) { return "test joystick"; }
static const char *SDL_GetJoystickSerial(SDL_Joystick *device) {
    return device->serial.empty() ? nullptr : device->serial.c_str();
}
static const char *SDL_GetError() { return "simulated open failure"; }
static void SDL_free(void *p) { free(p); }
#define SDL_memcmp std::memcmp
#define SDL_HAT_CENTERED 0
template<class... T> void debug(const char *, T...) {}
template<class... T> void warning(const char *, T...) {}
struct { int index=0; int getInt(const char *) { return index; } } ConfMan;
struct SdlEventSource {
    SDL_Gamepad *_controller = nullptr;
    SDL_Joystick *_joystick = nullptr;
    int _lastHatPosition = 3;
''' + members + r'''
    ~SdlEventSource() { closeJoystick(); }
    void openJoystick(int);
    void closeJoystick();
    bool handleJoystickAdded(const SDL_JoyDeviceEvent &, Common::Event &);
    bool handleJoystickRemoved(const SDL_JoyDeviceEvent &, Common::Event &);
    bool added(SDL_JoystickID id) {
        Common::Event ev;
        bool changed = handleJoystickAdded({id}, ev);
        assert(changed == (ev.type == Common::EVENT_INPUT_CHANGED));
        return changed;
    }
    bool removed(SDL_JoystickID id) {
        disconnect(id);
        Common::Event ev;
        bool changed = handleJoystickRemoved({id}, ev);
        assert(changed == (ev.type == Common::EVENT_INPUT_CHANGED));
        return changed;
    }
    void check(SDL_JoystickID id) {
        assert(_activeJoystickId == id);
        assert((_controller || _joystick) == (id != 0));
        for (auto &entry : devices) assert(entry.second.refs == (entry.first == id ? 1 : 0));
    }
};
''' + methods + r'''
int main(int argc, char **argv) {
    std::string mode = argv[1];
    SdlEventSource s;
    if (mode == "reported") {
        // Exact enumeration and IDs from the failing Linux session.
        connect(8,4,"");
        connect(9,3,"");
        s.openJoystick(0);
        s.check(8);
        assert(!s.added(8) && !s.added(9));
        assert(s.removed(8));
        s.check(9);
        connect(12,4,"");
        assert(s.added(12));
        s.check(12);
        assert(s.removed(12));
        s.check(9);
        connect(13,4,"");
        assert(s.added(13));
        s.check(13);
    } else if (mode == "single") {
        connect(1,4,"serial-a");
        s.openJoystick(0);
        assert(s.removed(1)); s.check(0);
        connect(2,4,"serial-a");
        assert(s.added(2)); s.check(2);
        connect(3,3,"serial-b");
        assert(!s.added(3)); s.check(2);
        assert(!s.removed(3)); s.check(2);
    } else if (mode == "serial") {
        connect(1,4,"serial-a");
        connect(2,3,"serial-b");
        s.openJoystick(0);
        assert(s.removed(1)); s.check(2);
        connect(3,4,"other-serial");
        assert(!s.added(3)); s.check(2);
        connect(4,4,"serial-a",true,true);
        assert(!s.added(4)); s.check(2);
        assert(!s.removed(4)); s.check(2);
        connect(5,4,"serial-a");
        assert(s.added(5)); s.check(5);
        assert(!s.added(5)); s.check(5);
    } else if (mode == "index") {
        ConfMan.index=1;
        connect(1,3,"other");
        connect(2,4,"preferred",false);
        s.openJoystick(1); s.check(2);
        assert(s.removed(2)); s.check(0);
        assert(s.removed(1)==false); s.check(0);
        // Original raw joystick returns at index 0, not configured index 1.
        connect(3,4,"preferred",false);
        assert(s.added(3)); s.check(3); assert(s._joystick);
    } else if (mode == "disabled") {
        ConfMan.index=-1;
        connect(1,4,"a");
        s.openJoystick(-1); s.check(0);
        assert(!s.added(1)); s.check(0);
    } else if (mode == "replace") {
        // A different model remains usable when no preferred pad is attached.
        connect(1,4,"a");
        s.openJoystick(0);
        assert(s.removed(1)); s.check(0);
        connect(2,5,"b");
        assert(s.added(2)); s.check(2);
        connect(3,6,"c");
        assert(!s.added(3)); s.check(2);
        connect(4,4,"a");
        assert(s.added(4)); s.check(4);
    } else assert(false);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "test.cpp"
    exe = Path(tmp) / ("test.exe" if os.name == "nt" else "test")
    src.write_text(source)
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", str(src), "-o", str(exe)], check=True)
    failed = []
    for mode in ("reported", "single", "serial", "index", "disabled", "replace"):
        if subprocess.run([str(exe), mode], check=False).returncode:
            failed.append(mode)
    if failed:
        raise SystemExit("Failed SDL3 hotplug cases: " + ", ".join(failed))
print("SDL3 hotplug: Linux two-controller replay, single reconnect, serial, open failure, index changes, disabled input and replacement checks passed")
