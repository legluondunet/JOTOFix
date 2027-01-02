#!/usr/bin/env python3
"""Exercise the production SCVW lookup and cast binding without game data."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

director = Path(sys.argv[1]) / "engines/director"


def method(file, name):
    text = (director / file).read_text()
    start = text.index("void " + name + "(")
    return text[start:text.index("\n}", start) + 2]


program = r"""
#include <cassert>
#include <cstdint>
#include <vector>
using uint = unsigned;
using int16 = int16_t;
using uint16 = uint16_t;
using uint32 = uint32_t;
enum { kFileVer400 = 400, kFileVer700 = 700, kFileVer800 = 800 };
#define MKTAG(a,b,c,d) ((a<<24)|(b<<16)|(c<<8)|d)
#define debugC(...) ((void)0)
#define debug(...) ((void)0)
#define warning(...) ((void)0)
namespace Common { struct SeekableReadStreamEndian {}; }
using Stream = Common::SeekableReadStreamEndian;
struct CastMemberID {
    int member, castLib;
    CastMemberID(int m=0, int l=0) : member(m), castLib(l) {}
};
struct Sprite {
    CastMemberID _castId, lookedUp;
    bool _stretch = false;
    void setCast(CastMemberID id, bool) { lookedUp = id; }
};
struct Frame {
    struct { CastMemberID sound1, sound2; } _mainChannels;
    Sprite a,b;
    std::vector<Sprite *> _sprites{&a, &b};
};
struct Channel { Channel(void *, Sprite *, int) {} };
struct Score {
    int _filmLoopCastLib = 0;
    Frame frame, *_currentFrame = &frame;
    std::vector<Channel *> _channels;
    Score(void *, bool) {}
    ~Score() { for (auto *c : _channels) delete c; }
    void setSpriteCasts();
    void loadFrames(Stream &, uint16, bool) {
        frame.a._castId = CastMemberID(17, -1);
        frame.b._castId = CastMemberID(18, 1);
        frame._mainChannels.sound1 = CastMemberID(7, 0xffff);
        frame._mainChannels.sound2 = CastMemberID(0, 0xfffe);
        setSpriteCasts();
    }
};
struct Engine { void *getCurrentMovie() { return nullptr; } } engine, *g_director=&engine;
struct Cast {
    int _version = 700, _castIDoffset = 10, _castLibID = 5, request = -1;
    Stream *getResource(uint32 tag, uint16 id) {
        assert(tag==MKTAG('S','C','V','W'));
        request = id;
        return new Stream();
    }
};
struct FilmLoopCastMember {
    bool _loaded = false;
    int _castId = 3;
    Cast cast, *_cast = &cast;
    Score *_score = nullptr;
    struct Child { uint32 tag; uint16 index; };
    std::vector<Child> _children{{0,22},{MKTAG('S','C','V','W'),31}};
    ~FilmLoopCastMember() { delete _score; }
    void load();
};
""" + method("score.cpp", "Score::setSpriteCasts") + "\n" + method(
    "castmember/filmloop.cpp", "FilmLoopCastMember::load") + r"""
int main() {
    for (int version : {300, 400, 600, 700}) {
        FilmLoopCastMember loop;
        loop.cast._version = version;
        loop.load();
        assert(loop._score && loop.cast.request == (version < 400 ? 13 : 31));
        Frame &f = loop._score->frame;
        assert(f.a.lookedUp.member == 17 && f.a.lookedUp.castLib == (version == 700 ? 5 : -1));
        assert(f.b.lookedUp.member == 18 && f.b.lookedUp.castLib == 1);
        if (version == 700) {
            assert(f._mainChannels.sound1.member == 7 && f._mainChannels.sound1.castLib == 5);
            assert(!f._mainChannels.sound2.member && !f._mainChannels.sound2.castLib);
            f.a._castId.member = 19; // delta changes only the member
            loop._score->setSpriteCasts();
            assert(f.a.lookedUp.member == 19 && f.a.lookedUp.castLib == 5);
        }
    }
    FilmLoopCastMember empty;
    empty._children.clear();
    empty.load();
    assert(!empty._score && empty.cast.request == -1);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp) / "filmloop.cpp"
    target = source.with_suffix(".exe" if os.name == "nt" else "")
    source.write_text(program)
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra",
                    "-Werror", str(source), "-o", str(target)], check=True)
    subprocess.run([str(target)], check=True)
print("Director 7 film loop lookup and cast binding checks passed")
