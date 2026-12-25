/* Regression test for retained Jewels Save / Save As commands.
 * Build: c++ -std=c++11 -I build/director-source tools/test-joto-retained-save-menu.cpp -o test-save-menu
 */
#include "graphics/joto-save-menu-state.h"

#include <cassert>
#include <cstdio>

int main() {
	using Joto::syncRetainedSaveAvailability;
	// Both flags were set by the original puzzle menu. Returning to room
	// navigation or completing a restore must clear both effective blockers.
	for (int command = 0; command < 2; ++command) {
		bool enabled = false, blocked = true;
		assert(!syncRetainedSaveAvailability(true, true, true, enabled, blocked));
		assert(!enabled && blocked);
		assert(syncRetainedSaveAvailability(true, false, true, enabled, blocked));
		assert(enabled && !blocked);
		assert(!syncRetainedSaveAvailability(true, false, true, enabled, blocked));
		assert(syncRetainedSaveAvailability(true, true, true, enabled, blocked));
		assert(enabled && blocked);
		assert(syncRetainedSaveAvailability(true, false, true, enabled, blocked));
		assert(enabled && !blocked);
	}

	// Native disable without our policy bit (the stale retained-menu case).
	bool enabled = false, blocked = false;
	assert(syncRetainedSaveAvailability(true, false, true, enabled, blocked));
	assert(enabled && !blocked);

	// A normally installed menu must retain the original script's enabled bit.
	enabled = false;
	assert(!syncRetainedSaveAvailability(true, false, false, enabled, blocked));
	assert(!enabled && !blocked);

	// Exhaustively check marked/unmarked items, retained/installed menus,
	// original permission, and both initial flags.
	for (unsigned bits = 0; bits < 32; ++bits) {
		const bool save = bits & 1, denied = bits & 2, retained = bits & 4;
		const bool wasEnabled = bits & 8, wasBlocked = bits & 16;
		bool native = wasEnabled, overlay = wasBlocked;
		bool changed = syncRetainedSaveAvailability(save, denied, retained, native, overlay);
		assert(overlay == (save && denied));
		assert(native == (wasEnabled || (save && retained && !denied)));
		assert(changed == (native != wasEnabled || overlay != wasBlocked));
		if (save && denied)
			assert(!(native && !overlay));
		if (!save)
			assert(native == wasEnabled);
	}
	std::puts("PASS: retained Save/Save As restoration, original puzzle restriction, installed menu preservation, 32 flag combinations");
}
