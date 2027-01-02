#!/usr/bin/env python3
"""Compile the production cursor adapter and XObject against synthetic engine objects."""
import argparse
from pathlib import Path
import subprocess
import tempfile

PRELUDE = r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>
#include <cctype>
using byte = uint8_t;
using uint16 = uint16_t;
using uint = unsigned;
template <class... Args> void warning(const char *, Args...) {}
template <class... Args> void debug(const char *, Args...) {}
namespace Common {
struct String : std::string {
    using std::string::string;
    String() = default;
    String(const std::string &s) : std::string(s) {}
    bool equalsIgnoreCase(const char *s) const {
        const std::string other(s);
        if (size() != other.size()) return false;
        for (size_t i=0; i<size(); ++i)
            if (std::tolower(static_cast<unsigned char>((*this)[i])) !=
                std::tolower(static_cast<unsigned char>(other[i]))) return false;
        return true;
    }
    bool equalsIgnoreCase(const String &s) const { return equalsIgnoreCase(s.c_str()); }
};
using Path = String;
template<class T> using SharedPtr = std::shared_ptr<T>;
template<class T> using ScopedPtr = std::unique_ptr<T>;
template<class K, class V> struct HashMap : std::unordered_map<std::string,V> {
    bool contains(const K &k) const { return this->count(k); }
};
using WinResourceID = String;
struct WinResources {
    static WinResources *createFromEXE(const Path &path) {
        return path.empty() ? nullptr : new WinResources;
    }
};
}
namespace Graphics {
enum MacCursorType { kMacCursorArrow,kMacCursorBeam,kMacCursorCrossHair,
    kMacCursorCrossBar,kMacCursorWatch,kMacCursorCustom,kMacCursorOff };
struct Cursor {
    virtual ~Cursor() = default;
    virtual uint16 getWidth() const = 0;
    virtual uint16 getHeight() const = 0;
    virtual uint16 getHotspotX() const = 0;
    virtual uint16 getHotspotY() const = 0;
    virtual byte getKeyColor() const = 0;
    virtual const byte *getSurface() const = 0;
    virtual const byte *getMask() const { return nullptr; }
    virtual const byte *getPalette() const = 0;
    virtual byte getPaletteStartIndex() const = 0;
    virtual uint16 getPaletteCount() const = 0;
};
struct MacCursor : Cursor {
    byte _palette[768] = {};
    uint16 _hotspotX = 0, _hotspotY = 0;
    uint16 getWidth() const override { return 16; }
    uint16 getHeight() const override { return 16; }
    uint16 getHotspotX() const override { return _hotspotX; }
    uint16 getHotspotY() const override { return _hotspotY; }
    byte getKeyColor() const override { return 255; }
    const byte *getSurface() const override { return nullptr; }
    const byte *getPalette() const override { return _palette; }
    byte getPaletteStartIndex() const override { return 0; }
    uint16 getPaletteCount() const override { return 256; }
    void clear() {}
};
struct TestCursor : MacCursor {
    byte data[32] = {};
    uint16 getWidth() const override { return 32; }
    uint16 getHeight() const override { return 24; }
    uint16 getHotspotX() const override { return 9; }
    uint16 getHotspotY() const override { return 7; }
    byte getKeyColor() const override { return 3; }
    const byte *getSurface() const override { return data; }
    const byte *getMask() const override { return data; }
    byte getPaletteStartIndex() const override { return 1; }
    uint16 getPaletteCount() const override { return 4; }
};
struct WinCursorGroup {
    struct Item { Cursor *cursor; };
    std::vector<Item> cursors;
    ~WinCursorGroup() { for(auto &c:cursors) delete c.cursor; }
    static WinCursorGroup *createCursorGroup(Common::WinResources *, const Common::WinResourceID &id) {
        if(id!="UPCURSOR" && id!="HOTCURSOR" && id!="LEFTCURSOR" && id!="RIGHTCURSOR")
            return nullptr;
        auto *group = new WinCursorGroup;
        group->cursors.push_back({new TestCursor});
        return group;
    }
};
Cursor *makeDefaultWinCursor() { return new TestCursor; }
Cursor *makeBusyWinCursor() { return new TestCursor; }
}
namespace Director {
enum DatumType { INT, ARRAY };
struct Datum {
    DatumType type = INT;
    int value;
    Datum(int v=0) : value(v) {}
    bool equalTo(const Datum &d) const { return type==d.type && value==d.value; }
    int asInt() const { return value; }
};
namespace LC { Datum eqData(const Datum &a, const Datum &b) { return Datum(a.equalTo(b)); } }
}
'''
ENGINE = r'''
namespace Director {
struct Score { Cursor _defaultCursor; bool _cursorDirty=false; };
struct Movie { Score score; Score *getScore() { return &score; } };
struct Window {
    Common::String name; Movie movie;
    Window(Common::String n) : name(n) {}
    Common::String getName() const { return name; }
    Movie *getCurrentMovie() { return &movie; }
};
struct Engine {
    Window stage{"Stage"}, puzzle{"puzzle"};
    std::vector<Window*> windows{&puzzle};
    Window *getStage() { return &stage; }
    const std::vector<Window*> *getWindowList() { return &windows; }
} engine;
Engine *g_director=&engine;
struct StackValue { Common::String value; Common::String asString() { return value; } };
struct Lingo {
    std::vector<StackValue> args;
    StackValue pop() { auto v=args.back(); args.pop_back(); return v; }
} lingo;
Lingo *g_lingo=&lingo;
Common::Path findXLibPath(const char *, bool, bool) { return "synthetic.dll"; }
namespace CursorXObj { void m_setCursor(int nargs); }
}
'''
MAIN = r'''
int main() {
    using namespace Director;
    auto call=[](const char *name,const char *window) {
        lingo.args={{name},{window}};
        CursorXObj::m_setCursor(2);
        assert(lingo.args.empty());
    };
    auto &stage=engine.stage.movie.score;
    auto &puzzle=engine.puzzle.movie.score;
    call("normal","Stage");
    assert(stage._cursorDirty && !puzzle._cursorDirty);
    auto up=stage._defaultCursor.getRef();
    assert(stage._defaultCursor.getWidth()==32 && stage._defaultCursor.getHeight()==24);
    assert(stage._defaultCursor.getHotspotX()==9 && stage._defaultCursor.getHotspotY()==7);
    assert(stage._defaultCursor.getMask()!=nullptr && stage._defaultCursor.getPaletteCount()==4);
    assert(!stage._defaultCursor.isEmpty());
    call("left","puzzle");
    auto left=puzzle._defaultCursor.getRef();
    assert(!(left==up) && stage._defaultCursor==up);
    call("NORMAL","puzzle");
    assert(puzzle._defaultCursor==up && up==puzzle._defaultCursor);
    call("RIGHT","puzzle");
    assert(!(puzzle._defaultCursor==up));
    call("HOTSPOT","Stage");
    assert(!(stage._defaultCursor==up));
    call("HIDDEN","Stage");
    assert(stage._defaultCursor._cursorType==Graphics::kMacCursorOff);
    assert(puzzle._defaultCursor._cursorType==Graphics::kMacCursorCustom);
    call("SYSTEMWAIT","Stage");
    assert(stage._defaultCursor._cursorType==Graphics::kMacCursorCustom);
    call("SYSTEMARROW","Stage");
    assert(stage._defaultCursor._cursorType==Graphics::kMacCursorCustom);
    auto arrow=stage._defaultCursor.getRef();
    call("UNSUPPORTED","Stage");
    call("LEFT","not-open");
    assert(stage._defaultCursor==arrow && engine.windows.size()==1);
    cursorCache.clear();
    assert(stage._defaultCursor==arrow && stage._defaultCursor.getWidth()==32);
    stage._defaultCursor.readBuiltinType(Datum(0));
    assert(stage._defaultCursor._cursorType==Graphics::kMacCursorArrow &&
           stage._defaultCursor.getWidth()==16 && stage._defaultCursor.isEmpty() &&
           !(stage._defaultCursor==arrow));
    std::puts("Cursor XObject tests: resource aliases, named windows, hide/system cursors, native geometry/mask, cache lifetime and built-in reset passed");
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    root = args.source / "engines/director"
    header = (root / "cursor.h").read_text()
    cursor = (root / "cursor.cpp").read_text()
    xobj = (root / "lingo/xlibs/c/cursorxobj.cpp").read_text()
    header = header[header.index("namespace Director {"):header.index("#endif")]
    first = cursor[cursor.index("Cursor::Cursor()"):cursor.index("void Cursor::readFromCast")]
    builtin = cursor[cursor.index("void Cursor::readBuiltinType"):cursor.index("void Cursor::readFromResource")]
    tail = cursor[cursor.index("void Cursor::resetCursor"):cursor.rindex("} // End of namespace Director")]
    helpers = xobj[xobj.index("static Common::Path cursorPath"):xobj.index("const char *const CursorXObj::xlibName")]
    method = xobj[xobj.index("void CursorXObj::m_setCursor"):xobj.rindex("}")]
    impl = PRELUDE + header + "\nnamespace Director {\n" + first + builtin + tail + "\n}\n" + ENGINE + "\nnamespace Director {\n" + helpers + method + "\n}\n" + MAIN
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        cpp = tmp / "cursor.cpp"
        exe = tmp / "cursor.exe"
        cpp.write_text(impl)
        subprocess.run(["g++", "-std=c++11", "-Wall", "-Wextra", "-Werror",
                        "-Wno-unused-parameter", str(cpp), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    main()
