#!/usr/bin/env python3
"""Exercise the actual handoff presentation methods with a synthetic renderer."""
import os
import pathlib
import re
import subprocess
import sys
import tempfile

root = pathlib.Path(sys.argv[1]) / "engines/director"
graphics = (root / "graphics.cpp").read_text()
director = (root / "director.cpp").read_text()
lingo = (root / "lingo/lingo-builtins.cpp").read_text()
video = (root / "castmember/digitalvideo.cpp").read_text()
methods = []
for name in ("beginVideoHandoff", "finishVideoHandoff", "drawStageUpdate"):
    m = re.search(r"void DirectorEngine::" + name + r"\([^\n]*\) \{\n.*?\n\}", graphics, re.S)
    assert m, name
    methods.append(m.group(0))
assert re.search(r'finishVideoHandoff\("frame"\);\s*draw\(\);', director)
assert re.search(r'finishVideoHandoff\("transition"\);\s*window->playTransition', lingo)
stage = lingo.split("void LB::b_updateStage(int nargs)", 1)[1].split("////////////////////", 1)[0]
assert stage.index("movie->getWindow()->render();") < stage.index("g_director->drawStageUpdate(window);")
assert "score->updateWidgets(movie->_videoPlayback);" in stage
assert re.search(r'if \(_looping\) \{\s*rewindVideo\(\);\s*\} else \{[^}]*?beginVideoHandoff\(g_director->getCurrentWindow\(\), _channel\);\s*stopVideo\(\);', video, re.S)
assert re.search(r'if \(rate == 0.0 && _video->isPlaying\(\).*?beginVideoHandoff\(g_director->getCurrentWindow\(\), _channel\);', video, re.S)
assert re.search(r'if \(!_pausedAtStart && _video->isPlaying\(\)\)\s*g_director->finishVideoHandoff\("new-video"\);', video)
assert re.search(r'if \(rate > 0\.0 && _video->isPlaying\(\)\)\s*g_director->finishVideoHandoff\("new-video"\);', video)

program = r'''
#include <algorithm>
#include <cassert>
#include <cstring>
#include <vector>
using uint = unsigned;
using uint32 = unsigned;
namespace Common {
struct Rect {
    int l, t, r, b;
    Rect(int l=0,int t=0,int r=0,int b=0):l(l),t(t),r(r),b(b){}
    bool isEmpty() const { return l>=r || t>=b; }
    bool intersects(const Rect &x) const { return l<x.r && x.l<r && t<x.b && x.t<b; }
    bool contains(const Rect &x) const { return l<=x.l && t<=x.t && r>=x.r && b>=x.b; }
    void clip(const Rect &x) { l=std::max(l,x.l); t=std::max(t,x.t); r=std::min(r,x.r); b=std::min(b,x.b); }
};
template<class T> using Array = std::vector<T>;
}
using CastMemberID = int;
enum { kCastBitmap, kCastDigitalVideo };
struct Cast { int _type; };
struct Sprite { Cast *_cast; CastMemberID _castId; };
struct Channel {
    Sprite *_sprite;
    void *_widget = this;
    bool _visible = true, _hideFromStage = false;
    Common::Rect bounds;
    Channel(Sprite *s, Common::Rect b):_sprite(s),bounds(b){}
    Common::Rect getBbox() { return bounds; }
};
struct Score { Common::Array<Channel*> _channels; };
struct Movie { Score *score; Score *getScore(){return score;} };
struct Surface { Common::Rect getBounds(){return Common::Rect(0,0,640,480);} };
struct Window { Movie *movie; Surface *surface; Movie *getCurrentMovie(){return movie;} Surface *getSurface(){return surface;} };
struct System { uint32 now=0; uint32 getMillis(){return now;} } sys;
System *g_system=&sys;
static unsigned lastDeferred=0;
static const char *lastReason=nullptr;
void debug(const char *, unsigned count, const char *reason) { lastDeferred=count; lastReason=reason; }
struct DirectorEngine {
    Window *_videoHandoffWindow=nullptr;
    Movie *_videoHandoffMovie=nullptr;
    Channel *_videoHandoffChannel=nullptr;
    Common::Rect _videoHandoffRect;
    Common::Array<CastMemberID> _videoHandoffCastIds;
    uint _videoHandoffDeferredDraws=0;
    uint32 _videoHandoffFirstDeferredAt=0;
    int surface=0,displayed=-1;
    unsigned presentations=0;
    void draw(){displayed=surface; ++presentations;}
    void beginVideoHandoff(Window *, Channel *);
    void finishVideoHandoff(const char *);
    void drawStageUpdate(Window *);
};
''' + "\n".join(methods) + r'''
int main(){
    Cast bitmap{kCastBitmap}, digital{kCastDigitalVideo};
    Sprite bg{&bitmap,1}, vid{&digital,2}, overlay{&bitmap,3};
    Channel background(&bg,{0,0,640,320}), video(&vid,{0,0,640,320}), small(&overlay,{0,0,20,20});
    Score score{{&background,&video,&small}};
    Movie movie{&score}, other{&score};
    Surface surface;
    Window window{&movie,&surface}, foreign{&other,&surface};
    DirectorEngine e;
    e.surface=10;
    e.drawStageUpdate(&window);
    assert(e.displayed==10);

    // Keep an explicitly paused or naturally stopped visible video presentable.
    e.beginVideoHandoff(&window,&video);
    e.drawStageUpdate(&window);
    assert(e.presentations==2 && e._videoHandoffWindow==&window);

    // Only the old background, small overlays or hidden bitmaps are insufficient.
    video._visible=false;
    e.surface=0;
    e.drawStageUpdate(&window);
    overlay._castId=4;
    e.drawStageUpdate(&window);
    assert(e.displayed==10 && e.presentations==2);

    // The full-size new background releases on this draw, without the next clip
    // or main-loop boundary, and subsequent draws remain immediate.
    bg._castId=5; e.surface=20;
    e.drawStageUpdate(&window);
    assert(e.displayed==20 && e.presentations==3 && !e._videoHandoffWindow);
    assert(lastDeferred==2 && !strcmp(lastReason,"background"));
    e.surface=21; e.drawStageUpdate(&window); assert(e.displayed==21);

    // Bounded fallback if no replacement ever arrives, even inside a busy loop.
    video._visible=true; e.beginVideoHandoff(&window,&video);
    video._visible=false; e.surface=30; sys.now=1000;
    e.drawStageUpdate(&window); sys.now=1099; e.drawStageUpdate(&window);
    assert(e.displayed==21);
    sys.now=1100; e.drawStageUpdate(&window);
    assert(e.displayed==30 && !strcmp(lastReason,"deadline"));

    // Foreign windows and explicit transitions must not inherit the hold.
    video._visible=true; e.beginVideoHandoff(&window,&video);
    video._visible=false; e.drawStageUpdate(&window);
    e.surface=40; e.drawStageUpdate(&foreign);
    assert(e.displayed==40 && !strcmp(lastReason,"window-change"));

    // Hidden and offstage sources do not arm; subsequent video resumes.
    e.beginVideoHandoff(&window,&video); assert(!e._videoHandoffWindow);
    video._visible=true; video.bounds={-100,-100,-50,-50};
    e.beginVideoHandoff(&window,&video); assert(!e._videoHandoffWindow);
    video.bounds={0,0,640,320};
    e.beginVideoHandoff(&window,&video);
    e.finishVideoHandoff("new-video");
    e.surface=50; e.drawStageUpdate(&window); assert(e.displayed==50);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    target = pathlib.Path(tmp) / "test"
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-x", "c++", "-", "-o", str(target)], input=program, text=True, check=True)
    subprocess.run([str(target)], check=True)
print("Director video handoff presentation policy: PASS")
