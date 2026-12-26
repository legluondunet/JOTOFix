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
	puts("Director pointer release routing and script pairing: all state tests passed");
}
