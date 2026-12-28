#!/usr/bin/env python3
"""Exercise the actual production coordinate/coverage helpers without SDL."""
import pathlib
import subprocess
import sys
import tempfile

source = pathlib.Path(sys.argv[1]).resolve()
program = r'''
#include "graphics/joto-menu-hd-math.h"
#include <cassert>
#include <cstdio>
using namespace Joto;
int main() {
    const MenuHDSize hd = menuHDFit(1920, 1080, 640, 480);
    assert(hd.w == 1440 && hd.h == 1080);
    const MenuHDSize qhd = menuHDFit(2560, 1440, 640, 480);
    assert(qhd.w == 1920 && qhd.h == 1440);
    const MenuHDSize uhd = menuHDFit(3840, 2160, 640, 480);
    assert(uhd.w == 2880 && uhd.h == 2160);
    const MenuHDSize wide = menuHDFit(3440, 1440, 640, 480);
    assert(wide.w == 1920 && wide.h == 1440);
    const MenuHDSize tall = menuHDFit(800, 1200, 640, 480);
    assert(tall.w == 800 && tall.h == 600);
    assert(menuHDFit(0, 1440, 640, 480).w == 0);
    const int dims[][2] = {{640,640},{640,800},{640,1440},{640,1600},
                            {640,1920},{640,2880},{480,1080},{480,1440},{480,2160}};
    for (auto &dim : dims) {
        const int logical = dim[0], physical = dim[1];
        assert(menuHDEdge(0,physical,logical) == 0);
        assert(menuHDEdge(logical,physical,logical) == physical);
        for (int p = 0; p < physical; ++p) {
            const int src = menuHDSource(p,physical,logical);
            assert(src >= 0 && src < logical);
            assert(menuHDEdge(src,physical,logical) <= p);
            assert(menuHDEdge(src+1,physical,logical) > p);
        }
    }
    for (unsigned fg = 0; fg < 256; ++fg)
        for (unsigned bg = 0; bg < 256; ++bg)
            for (unsigned a = 0; a < 256; ++a) {
                unsigned expected = (unsigned)((fg * (a / 255.0) + bg * (1.0 - a / 255.0)) + .5);
                assert(menuHDBlend(fg,bg,a) == expected);
            }
    std::puts("HD menu coordinate fit, pixel-edge inverse, and all 16,777,216 coverage blends passed");
}
'''
with tempfile.TemporaryDirectory() as temp:
    temp = pathlib.Path(temp)
    cpp = temp / "menu-hd.cpp"
    cpp.write_text(program)
    executable = temp / "menu-hd-test"
    subprocess.run(["c++", "-std=c++11", "-O2", "-I", str(source), str(cpp), "-o", str(executable)], check=True)
    subprocess.run([str(executable)], check=True)
