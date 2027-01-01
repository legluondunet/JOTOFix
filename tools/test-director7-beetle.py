#!/usr/bin/env python3
"""Check legacy text queries and generated JMB save labels without game data."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

director = Path(sys.argv[1]) / "engines/director"


def section(file, first, end, anchor=""):
    text = (director / file).read_text()
    start = text.index(first, text.index(anchor))
    return text[start:text.index(end, start)]


types = section("types.cpp", "const char *const castTypes[]", "const char *castType2str")
query = section("castmember/castmember.cpp", "case kTheCastType:", "case kTheFileName:",
                "Datum CastMember::getField(")
location = section("joto-location.h", "inline Common::String movieStem", "inline int puzzleFromMovie")
dialog = section("joto-save-dialog.h", "Common::String displayName(", "void refreshFiles(")
program = r"""
#include <cassert>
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
struct Dialog {
    bool _jmb = true;
    Common::String _prefix = "jewels1v300-", _suffix = ".txt";
    std::vector<Common::String> _files;
""" + dialog + r"""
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
    assert(std::string(jmbRoomTitle(movieStem("JOTO:PUZ23.DXR")))=="Beetle Moves");
    assert(std::string(jmbRoomTitle("puz00"))=="Altar");
    assert(std::string(jmbRoomTitle("puz15"))=="Connections");
    assert(!jmbRoomTitle("stone_23") && !jmbRoomTitle("puz22"));
    Dialog panel;
    const Common::String old="jewels1v300-Puzzle 23_2000-01-02_03-04-05.txt";
    const Common::String label="Beetle Moves_2000-01-02_03-04-05";
    panel._files.push_back(old);
    assert(panel.displayName(old)==label && panel._files[0]==old);
    assert(panel.displayName("Puzzle 23_2000-01-02_03-04-05-02")==label+"-02");
    for (const char *s : {"Puzzle 23", "Puzzle 23_notes", "Puzzle 23_2000-01-02_03-04-05-x1",
            "Puzzle 23_2000-01-02_03-04-05 extra", "Puzzle 22_2000-01-02_03-04-05"})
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
                    "-x", "c++", "-", "-o", str(target)], input=program, text=True, check=True)
    subprocess.run([str(target)], check=True)
print("Director 7 legacy castType and Beetle Moves save label checks passed")
