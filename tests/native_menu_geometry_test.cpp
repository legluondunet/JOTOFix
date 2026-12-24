#include "graphics/joto-native-menu-geometry.h"
#include <cassert>
#include <cstdio>

int main() {
	using Joto::NativeMenuViewport;
	NativeMenuViewport v;
	assert(v.fit(0, 0, 1920, 1080, 640, 480));
	assert(v.left == 240 && v.top == 0 && v.width == 1440 && v.height == 1080);
	assert(v.x(0) == 240 && v.x(640) == 1680);
	assert(v.y(0) == 0 && v.y(480) == 1080);
	assert(v.scaledY(12) == 27);
	assert(v.scaledY(16) == 36);
	assert(v.scaledY(6) == 14);
	// Rounded-up logical widths must always contain the native text.
	for (int pixels = 1; pixels <= 1440; ++pixels)
		assert(v.scaledX(v.logicalTextWidth(pixels)) >= pixels);
	for (int x = 0; x < 640; ++x)
		assert(v.x(x) < v.x(x + 1));
	assert(v.fit(0, 0, 3840, 2160, 640, 480));
	assert(v.left == 480 && v.width == 2880 && v.height == 2160);
	assert(v.scaledY(12) == 54);
	assert(v.fit(0, 0, 2560, 1080, 640, 480));
	assert(v.left == 560 && v.width == 1440 && v.height == 1080);
	assert(v.fit(10, 20, 1280, 960, 640, 480));
	assert(v.left == 10 && v.top == 20 && v.width == 1280 && v.height == 960);
	assert(!v.fit(0, 0, 0, 1080, 640, 480));
	assert(!v.fit(0, 0, 1920, 1080, 0, 480));
	std::puts("Native menu geometry: Full HD, UHD, ultrawide and safe area tests passed");
}
