#include "graphics/joto-retro-menu-rows.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>

int main() {
	// Three groups plus final item, matching the game's 9 commands and
	// three dividers. Assert every rendered row pixel maps to that item.
	const bool separators[] = {false, false, false, true, false, false, true, false, false, false, true, false};
	const int count = sizeof(separators) / sizeof(*separators);
	auto isSeparator = [&](int i) { assert(i >= 0 && i < count); return separators[i]; };
	for (int regular : {14, 16, 18, 20}) {
		int height = 1;
		for (int i = 0; i < count; ++i) {
			const int rowHeight = Joto::compactMenuRowHeight(isSeparator(i), regular);
			for (int y = height; y < height + rowHeight; ++y)
				assert(Joto::compactMenuItemAt(count, regular, y, isSeparator) == (isSeparator(i) ? -1 : i));
			height += rowHeight;
		}
		assert(Joto::compactMenuHeight(count, regular, isSeparator) == height + 1);
		assert(Joto::compactMenuHeight(count, regular, isSeparator) == 9 * regular + 3 * 6 + 2);
		for (int y : {-1, 0, height, height + 1})
			assert(Joto::compactMenuItemAt(count, regular, y, isSeparator) == -1);
	}
	assert(Joto::compactMenuHeight(0, 16, isSeparator) == 2);
	assert(Joto::compactMenuItemAt(0, 16, 1, isSeparator) == -1);
	std::puts("Compact menu rows: every hit-test pixel passed");
}
