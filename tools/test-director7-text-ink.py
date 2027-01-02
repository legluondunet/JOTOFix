#!/usr/bin/env python3
"""Exercise the D7 text mask and transparent ink with a synthetic glyph."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1]) / "engines/director"


def section(file, first, end, anchor=""):
    text = (root / file).read_text(encoding="utf-8")
    start = text.index(first, text.index(anchor))
    return text[start:text.index(end, start)]


base = section("castmember/castmember.h", "virtual Graphics::ManagedSurface *getWidgetGlyphMask", "\n")
mask = section("lingo/xtras-cast/textxtra.cpp", "Graphics::ManagedSurface *TextXtraCastMember::getWidgetGlyphMask",
               "bool TextXtraCastMember::hasField")
select = section("channel.cpp", "if (_sprite->_cast && _sprite->_cast->_type == kCastXtra && pd.ink",
                 "return pd;", "DirectorPlotData Channel::getPlotData")
ink = section("graphics.cpp", "case kInkTypeBackgndTrans:", "case kInkTypeMatte:")
program = r"""
#include <cassert>
namespace Graphics {
struct ManagedSurface { unsigned char pixels[2] = {0, 1}; };
struct MacWidget {};
struct MacText : MacWidget {
    ManagedSurface mask;
    ManagedSurface *getGlyphMask() { return &mask; }
};
}
enum { kCastXtra=15, kInkTypeBackgndTrans=36 };
struct CastMember {
    int _type = kCastXtra;
    virtual ~CastMember() {}
""" + base + r"""
};
struct TextXtraCastMember : CastMember {
    Graphics::ManagedSurface *getWidgetGlyphMask(Graphics::MacWidget *) const override;
};
""" + mask + r"""
struct Sprite { CastMember *_cast; };
struct Plot {
    Graphics::ManagedSurface *srfMask = nullptr;
    int ink = kInkTypeBackgndTrans;
    bool oneBitImage = false;
    int colorBlack = 0, backColor = 255, foreColor = 0;
};
Plot getPlot(Sprite *_sprite, Graphics::MacWidget *_widget, int inkType) {
    Plot pd;
    pd.ink = inkType;
""" + select + r"""
    return pd;
}
void draw(Plot *p, int *dst) {
    for (int x=0; x<2; ++x, ++dst) {
        if (p->srfMask && !p->srfMask->pixels[x]) continue;
        int src = x ? 255 : 0;
        switch (p->ink) {
""" + ink + r"""
        default: assert(false);
        }
    }
}
int main() {
    TextXtraCastMember text;
    Sprite s{&text};
    Graphics::MacText first, second;
    Plot pd = getPlot(&s,&first,36);
    assert(pd.srfMask == &first.mask);
    assert(getPlot(&s,&second,36).srfMask == &second.mask);
    int dst[2] = {12, 23};
    draw(&pd,dst);
    assert(dst[0]==12 && dst[1]==255);
    assert(!getPlot(&s,&first,0).srfMask && !getPlot(&s,nullptr,36).srfMask);
    CastMember other;
    Graphics::MacWidget widget;
    s._cast = &other;
    assert(!getPlot(&s,&widget,36).srfMask);
    s._cast = nullptr;
    assert(!getPlot(&s,&widget,36).srfMask);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / ("ink.exe" if os.name == "nt" else "ink")
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-x", "c++", "-", "-o", str(target)], input=program, encoding="utf-8", check=True)
    subprocess.run([str(target)], check=True)
print("Director 7 Text Xtra transparent ink, channel masks and other Xtras passed")
