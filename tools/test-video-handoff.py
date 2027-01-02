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
# Execute the real end-of-iteration presentation as well as Lingo's path.
frame = director.split("DT::renderPendingWindow();", 1)[1].split("while (!_windowsToForget.empty())", 1)[0]
assert frame.strip()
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
    bool _visible = true, _hideFromStage = false, _needsDraw = false;
    Common::Rect bounds, _lastRenderedBbox;
    Channel(Sprite *s, Common::Rect b):_sprite(s),bounds(b),_lastRenderedBbox(b){}
    Common::Rect getBbox() { return bounds; }
};
struct Score { Common::Array<Channel*> _channels; };
struct Movie { Score *score; Score *getScore(){return score;} };
struct Surface { Common::Rect getBounds(){return Common::Rect(0,0,640,480);} };
struct Window { Movie *movie; Surface *surface; bool registered; Movie *getCurrentMovie(){return movie;} Surface *getSurface(){return surface;} };
struct System { uint32 now=0; uint32 getMillis(){return now;} } sys;
System *g_system=&sys;
static unsigned lastDeferred=0, lastForeign=0, lastFrames=0;
static const char *lastReason=nullptr;
void debug(const char *, unsigned) {}
void debug(const char *, unsigned count, const char *reason, unsigned foreign, unsigned, unsigned, unsigned, unsigned frames=0) {
    lastDeferred=count; lastReason=reason; lastForeign=foreign; lastFrames=frames;
}
struct DirectorEngine {
    Window *_videoHandoffWindow=nullptr;
    Movie *_videoHandoffMovie=nullptr;
    Channel *_videoHandoffChannel=nullptr;
    Common::Rect _videoHandoffRect;
    Common::Array<CastMemberID> _videoHandoffCastIds;
    uint _videoHandoffDeferredDraws=0, _videoHandoffForeignUpdates=0;
    uint _videoHandoffDeferredFrames=0;
    uint _videoHandoffDirectDraws=0, _videoHandoffAllowedDraws=0;
    uint32 _videoHandoffArmedAt=0;
    bool _videoHandoffStageDraw=false;
    uint32 _videoHandoffFirstDeferredAt=0;
    int surface=0,displayed=-1;
    unsigned presentations=0;
    void draw(){displayed=surface; ++presentations;}
    bool isWindowRegistered(Window *w) const {return w && w->registered;}
    void beginVideoHandoff(Window *, Channel *);
    void finishVideoHandoff(const char *);
    void drawStageUpdate(Window *);
    void drawFrame(){''' + frame + r'''}
};
''' + "\n".join(methods) + r'''
int main(){
    Cast bitmap{kCastBitmap}, digital{kCastDigitalVideo};
    Sprite bg{&bitmap,1}, vid{&digital,2}, overlay{&bitmap,3};
    Channel background(&bg,{0,0,640,320}), video(&vid,{0,0,640,320}), small(&overlay,{0,0,20,20});
    Score score{{&background,&video,&small}};
    Movie movie{&score}, other{&score};
    Surface surface;
    Window window{&movie,&surface,true}, foreign{&other,&surface,true};
    DirectorEngine e;
    e.surface=10;
    e.drawStageUpdate(&window);
    assert(e.displayed==10);

    // Keep an explicitly paused or naturally stopped visible video presentable.
    e.beginVideoHandoff(&window,&video);
    e.drawStageUpdate(&foreign);
    assert(e.presentations==2 && e._videoHandoffWindow==&window);

    // Only the old background, small overlays or hidden bitmaps are insufficient.
    video._visible=false;
    e.surface=0;
    e.drawStageUpdate(&foreign);
    overlay._castId=4;
    e.drawStageUpdate(&window);
    assert(e.displayed==10 && e.presentations==2);

    // A foreign redraw must not present the old scene after a destination
    // bitmap has been assigned but before it is drawn by the video's owner.
    bg._castId=5; background._needsDraw=true;
    e.drawStageUpdate(&foreign);
    assert(e.displayed==10 && e.presentations==2);
    background._needsDraw=false;
    background._lastRenderedBbox={0,0,20,20};
    e.drawStageUpdate(&foreign);
    assert(e.displayed==10 && e.presentations==2);

    // The full-size new background releases on this draw, without the next clip
    // or main-loop boundary, and subsequent draws remain immediate.
    background._lastRenderedBbox=background.bounds;
    e.surface=20;
    e.drawStageUpdate(&window);
    assert(e.displayed==20 && e.presentations==3 && !e._videoHandoffWindow);
    assert(lastDeferred==4 && lastForeign==4 && !strcmp(lastReason,"background"));
    e.surface=21; e.drawStageUpdate(&window); assert(e.displayed==21);

    // Bounded fallback if no replacement ever arrives, even inside a busy loop.
    video._visible=true; e.beginVideoHandoff(&window,&video);
    video._visible=false; e.surface=30; sys.now=1000;
    e.drawStageUpdate(&window); sys.now=1099; e.drawStageUpdate(&foreign);
    assert(e.displayed==21);
    sys.now=1100; e.drawStageUpdate(&foreign);
    assert(e.displayed==30 && !strcmp(lastReason,"deadline"));

    // A foreign update does not cancel the protected presentation, but
    // destroying/replacing the actual owner must release without a stale dereference.
    video._visible=true; e.beginVideoHandoff(&window,&video);
    video._visible=false; e.drawStageUpdate(&window);
    e.surface=40; e.drawStageUpdate(&foreign);
    assert(e.displayed==30 && e._videoHandoffWindow==&window);
    window.registered=false; e.drawStageUpdate(&foreign);
    assert(e.displayed==40 && !strcmp(lastReason,"owner-closed"));
    window.registered=true;

    video._visible=true; e.beginVideoHandoff(&window,&video);
    window.movie=&other; e.drawStageUpdate(&foreign);
    assert(!e._videoHandoffWindow && !strcmp(lastReason,"owner-movie-change"));
    window.movie=&movie; video._visible=false;

    // Hidden and offstage sources do not arm; subsequent video resumes.
    e.beginVideoHandoff(&window,&video); assert(!e._videoHandoffWindow);
    video._visible=true; video.bounds={-100,-100,-50,-50};
    e.beginVideoHandoff(&window,&video); assert(!e._videoHandoffWindow);
    video.bounds={0,0,640,320};
    e.beginVideoHandoff(&window,&video);
    e.finishVideoHandoff("new-video");
    e.surface=50; e.drawStageUpdate(&window); assert(e.displayed==50);

    // The movie moves the video offstage between iterations. It stays
    // logically visible, and the next bitmap may still need rendering.
    sys.now=2000; e.beginVideoHandoff(&window,&video);
    e.drawFrame(); assert(e.displayed==50);
    video.bounds={-2000,-2000,-1360,-1680}; e.surface=0;
    unsigned before=e.presentations;
    sys.now=2010; e.drawFrame();
    assert(e.displayed==50 && e.presentations==before);
    for (int i=0; i<5; ++i) e.drawStageUpdate(&window);
    bg._castId=6; background._needsDraw=true;
    e.drawStageUpdate(&foreign); sys.now=2030; e.drawFrame();
    assert(e.displayed==50 && e.presentations==before);
    background._needsDraw=false; e.surface=60; e.drawFrame();
    assert(e.displayed==60 && e.presentations==before+1 && !e._videoHandoffWindow);
    assert(lastFrames==2 && lastDeferred==8 && lastForeign==1 && !strcmp(lastReason,"background"));

    // Bound a gap across frames from the first skipped presentation, even
    // across clock wraparound. Repeated updates cannot restart the timer.
    video.bounds={0,0,640,320}; sys.now=0xffffff80u;
    e.beginVideoHandoff(&window,&video); video._visible=false;
    e.surface=70; sys.now=0xffffffc0u; e.drawFrame();
    sys.now+=99; e.drawStageUpdate(&foreign); e.drawFrame();
    assert(e.displayed==60 && e._videoHandoffWindow==&window);
    ++sys.now; e.drawFrame();
    assert(e.displayed==70 && !strcmp(lastReason,"deadline") && lastFrames==2);

    // A long pause remains presentable and cannot leave the guard armed.
    video._visible=true; e.beginVideoHandoff(&window,&video);
    e.surface=80; sys.now+=100; e.drawFrame();
    assert(e.displayed==80 && !e._videoHandoffWindow && !strcmp(lastReason,"visible"));
    e.beginVideoHandoff(&window,&video); video._visible=false; e.drawFrame();
    window.registered=false; e.surface=90; e.drawFrame();
    assert(e.displayed==90 && !strcmp(lastReason,"owner-closed"));
}
'''
with tempfile.TemporaryDirectory() as tmp:
    target = pathlib.Path(tmp) / "test"
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-x", "c++", "-", "-o", str(target)], input=program, text=True, check=True)
    subprocess.run([str(target)], check=True)
print("Director video handoff presentation policy: PASS")
