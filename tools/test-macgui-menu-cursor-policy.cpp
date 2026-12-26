#include "graphics/macgui/menu-cursor-policy.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>

int main() {
	using namespace Graphics;
	const MenuCursorStyle styles[] = {
		MenuCursorStyle::Disabled, MenuCursorStyle::Macintosh, MenuCursorStyle::DefaultArrow
	};
	for (auto style : styles) {
		for (unsigned flags = 0; flags < 16; ++flags) {
			const bool visible = flags & 1, focused = flags & 2;
			const bool active = flags & 4, hit = flags & 8;
			const bool wanted = menuCursorOverlayWanted(style, visible, focused, active, hit);
			assert(wanted == (style != MenuCursorStyle::Disabled && visible && focused && (active || hit)));
			assert(menuCursorTransition(false, wanted) ==
					(wanted ? MenuCursorTransition::Push : MenuCursorTransition::Keep));
			assert(menuCursorTransition(true, wanted) ==
					(wanted ? MenuCursorTransition::Keep : MenuCursorTransition::Pop));
		}
	}

	// Repeat hover, modal selection, focus loss and hide/show cycles.
	for (auto style : {MenuCursorStyle::Macintosh, MenuCursorStyle::DefaultArrow}) {
		for (int i = 0; i < 1000; ++i) {
			bool owned = false;
			int depth = 0;
			auto step = [&](bool visible, bool focused, bool active, bool hit, bool expectOwned) {
				const bool wanted = menuCursorOverlayWanted(style, visible, focused, active, hit);
				switch (menuCursorTransition(owned, wanted)) {
				case MenuCursorTransition::Push: ++depth; owned = true; break;
				case MenuCursorTransition::Pop: --depth; owned = false; break;
				case MenuCursorTransition::Keep: break;
				}
				assert(owned == expectOwned);
				assert(depth == (owned ? 1 : 0));
			};
			step(true, true, false, false, false);
			step(true, true, false, true, true);
			step(true, true, false, true, true);
			step(true, true, true, false, true);
			step(true, false, true, true, false);
			step(true, true, true, false, true);
			step(false, true, true, true, false);
			step(true, true, false, true, true);
			step(true, true, false, false, false);
			assert(depth == 0);
		}
	}
	puts("PASS: MacGUI menu cursor policy, 48 state cases, 96 transition cases and 2000 ownership cycles");
}
