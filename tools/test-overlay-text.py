#!/usr/bin/env python3
"""Exercise the actual JOTOFix overlay text geometry and blend helpers."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument("source", type=Path, help="Patched ScummVM source root")
args = parser.parse_args()
root = args.source.resolve()
assert (root / "graphics/joto-overlay-text.h").is_file()
test = r'''
#include <cassert>
#include <cmath>
#include <cstdio>
#include "graphics/joto-overlay-text.h"

using namespace Joto;

int main() {
    // At 1080p, QHD, and UHD the 4:3 safe area is 1440x1080,
    // 1920x1440 and 2880x2160 respectively.
    for (int multiplier : {1, 2, 3, 4, 6}) {
        int w = 480 * multiplier, h = 360 * multiplier;
        assert(overlayTextSize(14, w, 480) == 14 * multiplier);
        assert(overlayTextSize(26, w, 480) == 26 * multiplier);
        assert(overlayTextCoordinate(48, w, 480) == 48 * multiplier);
        assert(overlayTextCoordinate(200, h, 360) == 200 * multiplier);
    }
    // Fractional viewport scale, and degenerate small font sizes.
    assert(overlayTextSize(14, 640, 480) == 19);
    assert(overlayTextSize(26, 640, 480) == 35);
    assert(overlayTextSize(14, 1, 480) == 1);
    for (int w : {320, 480, 640, 853, 1440, 1920, 2880}) {
        int last = -1;
        for (int px = 0; px <= 480; ++px) {
            int mapped = overlayTextCoordinate(px, w, 480);
            assert(mapped >= last && mapped >= 0 && mapped <= w);
            last = mapped;
        }
        assert(last == w);
    }

    auto opaque = overlayTextOver(255, 153, 0, 0, 0);
    assert(opaque.a == 255 && opaque.r == 255 && opaque.g == 255 && opaque.b == 255);
    auto transparent = overlayTextOver(0, 153, 0, 0, 0);
    assert(transparent.a == 153 && transparent.r == 0 && transparent.g == 0 && transparent.b == 0);
    auto half = overlayTextOver(128, 153, 0, 0, 0);
    assert(half.a == 204 && half.r == 160 && half.g == 160 && half.b == 160);
    auto onEmpty = overlayTextOver(128, 0, 0, 0, 0);
    assert(onEmpty.a == 128 && onEmpty.r == 255);
    auto gold = overlayTextOver(255, 242, 13, 14, 12, 0xefd38a);
    assert(gold.a == 255 && gold.r == 239 && gold.g == 211 && gold.b == 138);
    auto edge = overlayTextOver(128, 0, 0, 0, 0, 0xefd38a);
    assert(edge.a == 128 && edge.r == 239 && edge.g == 211 && edge.b == 138);
    // Compare every coverage/destination alpha against the floating-point
    // source-over reference, on both black and colored backdrops.
    for (unsigned s = 1; s <= 255; ++s) {
        for (unsigned a = 0; a <= 255; ++a) {
            auto out = overlayTextOver(s, a, 17, 91, 233);
            auto tint = overlayTextOver(s, a, 17, 91, 233, 0xefd38a);
            double sf = s / 255.0, af = a / 255.0;
            double oa = sf + af * (1 - sf);
            assert(std::abs((double)out.a - oa * 255) <= 0.50001);
            assert(tint.a == out.a);
            const unsigned ink[] = {239, 211, 138};
            const unsigned color[] = {tint.r, tint.g, tint.b};
            const unsigned orig[] = {17, 91, 233};
            const unsigned res[] = {out.r, out.g, out.b};
            for (int c = 0; c < 3; ++c) {
                double colored = (ink[c] * sf + orig[c] * af * (1 - sf)) / oa;
                assert(std::abs((double)color[c] - colored) <= 0.50001);
                double expected = (255 * sf + orig[c] * af * (1 - sf)) / oa;
                assert(std::abs((double)res[c] - expected) <= 0.50001);
                // After backend compositing, coverage remains single-applied.
                for (unsigned game : {0u, 90u, 255u}) {
                    double exact = 255 * sf + orig[c] * af * (1 - sf) +
                        game * (1 - oa);
                    double final = (res[c] * out.a + game * (255 - out.a)) / 255.0;
                    assert(std::abs(exact - final) <= 1.01);
                }
            }
        }
    }
    std::puts("native overlay font size, coordinates, alpha, color and coverage checks passed");
}
'''
test = test.replace("#include <cstdio>", "#include <cstdio>\n#include <initializer_list>")
with tempfile.TemporaryDirectory() as td:
    src = Path(td) / "test.cpp"
    binary = Path(td) / ("test.exe" if os.name == "nt" else "test")
    src.write_text(test, encoding="utf-8")
    subprocess.run([os.environ.get("CXX", "g++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-I", str(root), str(src), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
