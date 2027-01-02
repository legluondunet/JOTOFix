#!/usr/bin/env python3
"""Exercise the D7 video path lookup against the CD inventory without game assets."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

director = Path(sys.argv[1]) / "engines/director"
util = (director / "util.cpp").read_text(encoding="utf-8")
video = (director / "castmember/digitalvideo.cpp").read_text(encoding="utf-8")
inventory = Path(__file__).resolve().parents[1] / "data/en-v300-inventory.tsv"
clips = [line.split("\t")[0] for line in inventory.read_text(encoding="utf-8").splitlines()
         if line.startswith("joto/puz07_mov/") and line.split("\t")[0].endswith(".mov")]
assert len(set(clips)) == 71


def function(signature):
    start = util.index(signature)
    return util[start:util.index("\n}", start) + 2] + "\n"


start = video.index("_filename = path;", video.index("bool DigitalVideoCastMember::loadVideo("))
lookup = video[start:video.index("Common::SeekableReadStream *copiedStream", start)]

program = r"""
#include <cassert>
#include <cctype>
#include <cstring>
#include <set>
#include <string>
using uint = unsigned;
using uint32 = unsigned;
namespace Common {
struct String : std::string {
    using std::string::string;
    String(const std::string &s) : std::string(s) {}
    bool hasPrefix(const String &s) const { return find(s)==0; }
    bool contains(char c) const { return find(c)!=npos; }
};
using Path = String;
bool isAlpha(unsigned char c) { return std::isalpha(c); }
}
struct Engine {
    char _dirSeparator = '/';
    int version = 700;
    const char *id = "jewels1";
    int getVersion() { return version; }
    const char *getGameId() { return id; }
} engine, *g_director = &engine;
""" + function("Common::String convertPath(") + function("Common::String getFileName(") + function("bool hasExtension(") + r"""
std::set<Common::String> files;
Common::Path resolvePathInner(const Common::String &path, const Common::Path &, bool) {
    auto key = convertPath(path);
    for (char &c : key) c = std::tolower((unsigned char)c);
    return files.count(key) ? key : Common::Path();
}
""" + function("Common::Path resolvePath(") + r"""
Common::Path findPath(const Common::String &path, bool current=true, bool search=true,
                      bool directory=false, const char **exts=nullptr) {
    assert(current && search && !directory);
    return resolvePath(path, Common::Path(), directory, exts);
}
#define warning(...) ((void)0)
Common::String _filename;
Common::Path resolved;
bool load(Common::String path, bool _isXtra=true) {
    (void)_isXtra;
""" + lookup + r"""
    resolved = location;
    return true;
}
void check(const Common::String &expected) {
    files.insert(expected);
    Common::String input = R"(C:\joto\Puz07_Mov\)";
    const auto name = expected.substr(expected.rfind('/') + 1);
    for (unsigned char c : name.substr(0, name.size() - 4)) input += std::toupper(c);
    assert(load(input) && resolved==expected && _filename==input);
    assert(load(input+".MoV") && resolved==expected);
    assert(!load(input, false));
    engine.version=400;
    assert(!load(input));
    engine.version=700;
    engine.id="other";
    assert(!load(input));
    engine.id="jewels1";
    assert(!load(input+".avi") && !load(input+".qt") && !load(input+"."));
}
int main(int argc, char **argv) {
    for (int i=1; i<argc; ++i) check(argv[i]);
    files.insert("joto/n.v1/step.mov");
    assert(load("joto:n.v1:step") && resolved=="joto/n.v1/step.mov");
    files.insert("joto/n.v1/step");
    assert(load("joto/n.v1/step") && resolved=="joto/n.v1/step");
    assert(!load("joto/n.v1/missing"));
}
"""
with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / ("mov.exe" if os.name == "nt" else "mov")
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-x", "c++", "-", "-o", str(target)], input=program, encoding="utf-8", check=True)
    subprocess.run([str(target), *clips], check=True)
print(f"Director 7 MOV lookup passed for {len(clips)} Navigation clips, exact names and scope checks")
