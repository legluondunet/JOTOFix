#!/usr/bin/env python3
"""Exercise dynamic video assignment and the updateStage gate with a late-sized decoder."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root = Path(sys.argv[1]) / "engines/director"


def method(file, name):
    source = (root / file).read_text()
    match = re.search(r"void " + name + r"\([^\n]*\) \{\n.*?\n\}", source, re.S)
    assert match, name
    return match.group(0)


program = r"""
#include <cassert>
#include <vector>
using uint16 = unsigned short;
enum { kCastDigitalVideo, kCastFilmLoop, kCastMovie, kAPCast };
struct Engine { int version = 700; int getVersion() { return version; } } engine, *g_director = &engine;
void debug(const char *, ...) {}
namespace Common {
struct Rect {
    int w, h;
    Rect(int x=0, int y=0) : w(x), h(y) {}
    int width() const { return w; }
    int height() const { return h; }
    bool isEmpty() const { return !w || !h; }
};
}
struct CastMemberID {
    int member;
    CastMemberID(int n=0) : member(n) {}
    bool operator!=(CastMemberID other) const { return member != other.member; }
};
struct Channel;
struct Movie { bool _videoPlayback = false; };
struct Score {
    Movie movie;
    Movie *getMovie() { return &movie; }
    std::vector<Channel *> _channels;
    void updateWidgets(bool);
};
struct CastMember {
    int _type = kCastDigitalVideo;
    void releaseWidget() {}
    bool isModified() { return true; }
};
struct DigitalVideoCastMember : CastMember {
    Common::Rect dims;
    bool available = true;
    int starts = 0;
    bool loadVideoFromCast() {
        if (available) dims = Common::Rect(640, 320);
        return available;
    }
    Common::Rect getInitialRect() { return dims; }
    void setChannel(Channel *) {}
    void startVideo() { ++starts; }
};
struct Sprite {
    DigitalVideoCastMember video;
    CastMember *_cast = nullptr;
    CastMemberID _castId;
    bool _stretch = false;
    int _width = 45, _height = 30;
    void setCast(CastMemberID id, bool replaceDims) {
        _cast = &video;
        _castId = id;
        if (replaceDims) {
            _width = video.dims.width();
            _height = video.dims.height();
        }
    }
    void setAutoPuppet(int, bool) {}
};
struct Channel {
    Score score, *_score = &score;
    Sprite sprite, *_sprite = &sprite;
    int _constraint = 0, _movieTime = 9, _startTime = 5, _stopTime = 8, _filmLoopFrame = 0;
    bool _visible = true;
    int frames = 0;
    Channel() { score._channels.push_back(this); }
    void setCast(CastMemberID);
    void updateVideoTime() {}
    void setNeedsDraw() {}
    void replaceWidget() {
        if (!sprite.video.dims.isEmpty() && sprite._width > 0 && sprite._height > 0)
            ++frames;
    }
};
""" + method("channel.cpp", "Channel::setCast") + "\n" + method("score.cpp", "Score::updateWidgets") + r"""
int main() {
    Channel room;
    room.setCast(1);
    assert(room.sprite._width == 640 && room.sprite._height == 320);
    assert(room.frames == 1 && room.sprite.video.starts == 1);
    assert(!room._movieTime && !room._startTime && !room._stopTime);
    // Lingo calls updateStage before the next score frame.
    room.score.updateWidgets(room.score.movie._videoPlayback);
    assert(room.frames == 2 && room.sprite.video.starts == 1);

    Channel stretched;
    stretched.sprite._stretch = true;
    stretched.setCast(2);
    assert(stretched.sprite._width == 45 && stretched.sprite._height == 30);
    assert(stretched.score.movie._videoPlayback);

    Channel missing;
    missing.sprite.video.available = false;
    missing.setCast(3);
    assert(!missing.score.movie._videoPlayback && !missing.sprite.video.starts);

    engine.version = 400;
    Channel classic;
    classic.sprite.video.dims = Common::Rect(320, 160);
    classic.setCast(4);
    assert(classic.sprite._width == 320 && classic.sprite._height == 160);
    assert(!classic.score.movie._videoPlayback && classic._startTime == 5 && classic._stopTime == 8);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / ("assignment.exe" if os.name == "nt" else "assignment")
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-x", "c++", "-", "-o", str(target)], input=program, text=True, check=True)
    subprocess.run([str(target)], check=True)
print("Director 7 video assignment and updateStage checks passed")
