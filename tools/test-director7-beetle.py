#!/usr/bin/env python3
"""Check legacy text queries and generated JMB save labels without game data."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

director = Path(sys.argv[1]) / "engines/director"


def section(file, first, end, anchor=""):
    text = (director / file).read_text(encoding="utf-8")
    start = text.index(first, text.index(anchor))
    return text[start:text.index(end, start)]


types = section("types.cpp", "const char *const castTypes[]", "const char *castType2str")
query = section("castmember/castmember.cpp", "case kTheCastType:", "case kTheFileName:",
                "Datum CastMember::getField(")
location = section("joto-location.h", "inline bool digit", "inline int puzzleFromMovie")
save_location = section("util.cpp", "if (jotoUsesJmbSaves()) {", "int puzzle = JotoLocation::puzzleFromMovie",
                        "static Common::String jotoSaveLocation(")
new_file = section("joto-save-dialog.h", "Common::String uniqueFile(", "int count() const")
dialog = section("joto-save-dialog.h", "Common::String displayName(", "void refreshFiles(")
program = r"""
#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
using uint = unsigned;
struct Engine {
    int version = 700;
    const char *id = "jewels1";
    int getVersion() { return version; }
    const char *getGameId() { return id; }
} engine, *g_director = &engine;
namespace Common {
struct String : std::string {
    using std::string::string;
    template<class... Args> static String format(const char *fmt, Args... args) {
        char buf[128];
        const int n = std::snprintf(buf, sizeof(buf), fmt, args...);
        assert(n>0 && n<(int)sizeof(buf));
        return buf;
    }
    String(const std::string &s) : std::string(s) {}
    bool hasPrefix(const String &s) const { return find(s)==0; }
    bool hasPrefixIgnoreCase(const String &s) const { return hasPrefix(s); }
    bool hasSuffixIgnoreCase(const String &s) const { return size()>=s.size() && substr(size()-s.size())==s; }
    bool equalsIgnoreCase(const String &s) const { return *this==s; }
    void toLowercase() { for (char &c : *this) if ('A'<=c && c<='Z') c+='a'-'A'; }
};
}
enum { kTheCastType, kTheType, SYMBOL, kCastText=3 };
struct Datum : Common::String {
    using Common::String::operator=;
    int type = 0;
};
""" + types + r"""
const char *castType2str(int type) { return castTypes[type]; }
Common::String query(int field, int _type=kCastText) {
    Datum d;
    switch (field) {
""" + query + r"""
    default: assert(false);
    }
    assert(d.type==SYMBOL);
    return d;
}
namespace JotoLocation {
""" + location + r"""
}
bool jotoUsesJmbSaves() { return true; }
Common::String saveLocation(const Common::String &movie) {
""" + save_location + r"""
    return "";
}
struct TimeDate { int tm_year, tm_mon, tm_mday, tm_hour, tm_min, tm_sec; };
struct System {
    void getTimeAndDate(TimeDate &now) { now = {100, 0, 2, 3, 4, 5}; }
} systemMock, *g_system = &systemMock;
struct Dialog {
    Common::String _level;
    bool _jmb = true;
    Common::String _prefix = "jewels1v300-", _suffix = ".txt";
    std::vector<Common::String> _files;
""" + dialog + new_file + r"""
};
int main() {
    assert(query(kTheCastType)=="text" && query(kTheType)=="field");
    assert(query(kTheCastType,1)=="bitmap" && query(kTheType,1)=="bitmap");
    engine.id="other";
    assert(query(kTheCastType)=="field");
    engine.id="jewels1";
    engine.version=500;
    assert(query(kTheCastType)=="field");
    engine.version=400;
    assert(query(kTheCastType)=="text" && query(kTheType)=="text");

    using namespace JotoLocation;
    const char *titles[] = {
        "Altar", "Leap of the Locust", "Horses of Asvah", "Square of Ganj Dareh",
        "Hall of the Night Sky", "Equations", "The Maze", "Navigation", "Assembler",
        "Chato Spin", "Runes", "Pentablocks", "Hawks & Doves", "Tablet Sequence",
        "Volumes", "Connections", "Slider", "Two-Sided Puzzle", "Saqqara",
        "Spinner", "Multi-Matching", "Control Rods", "Jump Solitaire", "Beetle Moves",
        "Sowing Seeds"
    };
    for (unsigned room = 0; room < 100; ++room) {
        const auto id = Common::String::format("%02u", room);
        const auto stem = "puz" + id;
        const char *title = room <= 24 ? titles[room] :
            room==33 ? "Epilogue" : room==99 ? "Altar Room" : nullptr;
        if (!title) {
            assert(!jmbRoomTitle(stem));
            continue;
        }
        Dialog d;
        d._level = saveLocation("C:\\game\\JOTO\\PUZ"+id+".DXR");
        assert(d._level == title && saveLocation("JOTO:"+stem+".dxr")==title);
        const auto expected = d._level + "_2000-01-02_03-04-05";
        const auto file = d._prefix + expected + d._suffix;
        assert(d.newFile()==file && d.displayName(file)==expected);
        const auto legacy = d._prefix + "Puzzle " + id + "_2000-01-02_03-04-05.txt";
        d._files.push_back(legacy);
        assert(d.displayName(legacy)==expected && d._files[0]==legacy);
        d._files.push_back(file);
        assert(d.newFile()==d._prefix+expected+"-02.txt");
        assert(d.displayName(legacy)!=d.displayName(file));
    }
    for (const char *bad : {"", "stone_23", "puz", "puz7", "puz007", "puz0x", "puz/1", "abc07"})
        assert(!jmbRoomTitle(bad));
    Dialog panel;
    const Common::String old="jewels1v300-Puzzle 23_2000-01-02_03-04-05.txt";
    const Common::String label="Beetle Moves_2000-01-02_03-04-05";
    panel._files.push_back(old);
    assert(panel.displayName(old)==label && panel._files[0]==old);
    assert(panel.displayName("Puzzle 23_2000-01-02_03-04-05-02")==label+"-02");
    for (const char *s : {"Puzzle 23", "Puzzle 23_notes", "Puzzle 23_2000-01-02_03-04-05-x1",
            "Puzzle 23_2000-01-02_03-04-05 extra", "Puzzle 25_2000-01-02_03-04-05"})
        assert(panel.displayName(s)==s);
    panel._files.push_back(panel._prefix+label+panel._suffix);
    assert(panel.displayName(old)=="Puzzle 23_2000-01-02_03-04-05");
    panel._files.pop_back();
    panel._jmb=false;
    assert(panel.displayName(old)=="Puzzle 23_2000-01-02_03-04-05");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / ("beetle.exe" if os.name == "nt" else "beetle")
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-x", "c++", "-", "-o", str(target)], input=program, encoding="utf-8", check=True)
    subprocess.run([str(target)], check=True)
print("Director 7 legacy castType, 24 puzzle titles, special rooms and save filename checks passed")
