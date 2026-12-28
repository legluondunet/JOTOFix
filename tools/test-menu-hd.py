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
    // Compact layout keeps the original fallback glyphs inside each row.
    assert(menuHDCompactExtent(20) == 15 && menuHDCompactExtent(16) == 12);
    assert(menuHDCompactExtent(12) == 9 && menuHDCompactExtent(17) == 13);
    const auto compact = menuHDCompactGeometry(20,16,17,11,11);
    assert(compact.compact && compact.bar == 15 && compact.row == 12);
    assert(compact.left == 13 && compact.right == 8);
    const auto taller = menuHDCompactGeometry(20,16,17,11,13);
    assert(taller.compact && taller.bar == 17 && taller.row == 14);
    const auto unscaled = menuHDCompactGeometry(20,16,17,11,16);
    assert(!unscaled.compact && unscaled.bar == 20 && unscaled.row == 16 && unscaled.left == 17);
    assert(!menuHDCompactGeometry(20,16,17,11,0).compact);
    assert(menuHDEdge(compact.bar,1080,480) == 34 && menuHDEdge(compact.row,1080,480) == 27);
    // Real bearings and a separate, right-aligned accelerator column.
    const MenuHDTextMetrics label{120,-2,3,121,26};
    const MenuHDTextMetrics shortcut{42,0,5,43,23};
    auto fit = menuHDLayoutText(190, 36, 32, label, shortcut, 13, false);
    assert(fit.fits && fit.labelX == 2 && fit.shortcutX == 147 && fit.y == 2);
    assert(fit.labelX + label.right + 13 <= fit.shortcutX + shortcut.left);
    assert(fit.y + label.top >= 0 && fit.y + label.bottom <= 36);
    assert(!menuHDLayoutText(178,36,32,label,shortcut,13,false).fits);
    assert(!menuHDLayoutText(190,20,32,label,shortcut,13,false).fits);
    const MenuHDTextMetrics none{0,0,0,0,0};
    const MenuHDTextMetrics tallInk{20,-1,-4,21,30};
    fit = menuHDLayoutText(50,36,42,tallInk,none,0,true);
    assert(fit.fits && fit.labelX == 15 && fit.y == 4);
    assert(menuHDStrokeCoverage(10,10,10,10.5f,20,10.5f,1) == 255);
    assert(menuHDStrokeCoverage(10,20,10,10.5f,20,10.5f,1) == 0);
    const unsigned edge = menuHDStrokeCoverage(15,9,10,10.5f,20,10.5f,1);
    assert(edge > 0 && edge < 255);
    assert(menuHDStrokeCoverage(15,9,20,10.5f,10,10.5f,1) == edge);
    std::puts("HD menu coordinate fit, 16,777,216 coverage blends, text fitting, compact layout and stroke tests passed");
}
'''
with tempfile.TemporaryDirectory() as temp:
    temp = pathlib.Path(temp)
    cpp = temp / "menu-hd.cpp"
    cpp.write_text(program)
    executable = temp / "menu-hd-test"
    subprocess.run(["c++", "-std=c++11", "-O2", "-I", str(source), str(cpp), "-o", str(executable)], check=True)
    subprocess.run([str(executable)], check=True)
