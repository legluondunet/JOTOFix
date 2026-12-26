#include "director/d4-drag-release.h"
#include <cassert>
#include <cstdio>

using Director::PointerReleaseOwner;

int main() {
	using G = PointerReleaseOwner;
	G gesture;
	// Physical button ownership cannot reject an input or defer it in time.
	gesture.press(G::kLeft);
	gesture.press(G::kLeft);
	gesture.press(G::kRight);
	assert(gesture.owns(G::kLeft));
	assert(gesture.owns(G::kRight));
	gesture.release(G::kRight);
	assert(!gesture.owns(G::kRight));
	assert(gesture.owns(G::kLeft));
	gesture.release(G::kLeft);
	assert(!gesture.owns(G::kLeft));
	for (int i = 0; i < 1000; ++i) {
		gesture.press(G::kLeft);
		assert(gesture.owns(G::kLeft));
		gesture.release(G::kLeft);
		assert(!gesture.owns(G::kLeft));
	}
	// A modal window may consume a release; clear stale routing ownership.
	gesture.press(G::kLeft);
	gesture.press(G::kRight);
	gesture.reconcile(true, false);
	assert(gesture.owns(G::kLeft));
	assert(!gesture.owns(G::kRight));
	gesture.reconcile(false, false);
	assert(!gesture.owns(G::kLeft));
	gesture.press(G::kLeft);
	gesture.release(G::kLeft);
	assert(!gesture.owns(G::kLeft));
	// Regression: a second physical release on a paired sprite after
	// a completed drag has no script press to consume.
	G scripts;
	scripts.press(G::kLeft);
	assert(scripts.release(G::kLeft));
	assert(!scripts.release(G::kLeft));
	assert(Director::skipUnpairedD4SpriteRelease(true, true, true));
	assert(!Director::skipUnpairedD4SpriteRelease(false, true, true));
	assert(!Director::skipUnpairedD4SpriteRelease(true, false, true));
	assert(!Director::skipUnpairedD4SpriteRelease(true, true, false));
	// A physical press on background can be paired at the movie level
	// without ever starting a sprite's named mouseDown/mouseUp pair.
	// Track this in dispatch order and only on the matching release ID.
	Director::D4DragRelease drag;
	for (int i = 0; i < 1000; ++i) {
		const int id = 100 + i * 4;
		drag.begin(0, false);
		assert(drag.pressed() == 0);
		assert(!drag.finish(id, false, false, 0));
		assert(drag.beganOnBackground(id));
		assert(!drag.beganOnBackground(id + 1));
		// A paired score script must not be completed; a standalone
		// release or a legacy/nonmouse handler remains eligible.
		assert(Director::skipUnpairedD4SpriteRelease(false, true, true, drag.beganOnBackground(id)));
		assert(!Director::skipUnpairedD4SpriteRelease(false, false, true, drag.beganOnBackground(id)));
		assert(!Director::skipUnpairedD4SpriteRelease(false, true, false, drag.beganOnBackground(id)));
		// A real press on another interactive sprite is not background,
		// even if it is not a candidate for hidden-source capture.
		drag.begin(9, false);
		assert(drag.pressed() == 0);
		assert(!drag.beganOnBackground(id));
		assert(!drag.finish(id + 1, false, false, 0));
		assert(!Director::skipUnpairedD4SpriteRelease(false, true, true, drag.beganOnBackground(id + 1)));
		// Existing capture retains a real hidden drag source.
		drag.begin(12, true);
		assert(drag.finish(id + 2, true, true, 1) == 12);
		assert(drag.target(id + 2) == 12 && !drag.beganOnBackground(id + 2));
		// A reset/click consumed by a wait is not a background press.
		drag.begin(0, false);
		drag.reset();
		assert(!drag.finish(id + 3, true, true, 1));
		assert(!drag.beganOnBackground(id + 3));
	}
	for (unsigned flags = 0; flags < 16; ++flags) {
		const bool unpaired = flags & 1, background = flags & 2;
		const bool down = flags & 4, up = flags & 8;
		assert(Director::skipUnpairedD4SpriteRelease(unpaired, down, up, background) ==
				((unpaired || background) && down && up));
	}
	// A Score wait can consume the physical down before queueing it.
	gesture.press(G::kLeft);
	assert(gesture.release(G::kLeft));
	assert(!scripts.release(G::kLeft));
	// Different physical buttons remain independent, including when
	// mapped to the same logical D4 mouse event or queued while busy.
	scripts.press(G::kRight);
	const bool orphanLeft = !scripts.release(G::kLeft);
	scripts.press(G::kLeft);
	const bool pairedRight = scripts.release(G::kRight);
	const bool pairedLeft = scripts.release(G::kLeft);
	assert(orphanLeft && pairedRight && pairedLeft);
	assert(Director::skipUnpairedD4SpriteRelease(orphanLeft, true, true));
	assert(!Director::skipUnpairedD4SpriteRelease(!pairedLeft, true, true));
	// Modal consumption cancels only the corresponding press owner.
	scripts.press(G::kLeft);
	scripts.press(G::kRight);
	scripts.reconcile(false, true);
	assert(!scripts.release(G::kLeft));
	assert(scripts.release(G::kRight));
	for (int i = 0; i < 1000; ++i) {
		scripts.press(G::kLeft);
		scripts.press(G::kRight);
		assert(scripts.release(G::kLeft));
		assert(scripts.release(G::kRight));
	}
	puts("PASS: Director pointer pairing, 1000 background/interactive/captured/reset gesture sequences and 16 policy combinations");
}
