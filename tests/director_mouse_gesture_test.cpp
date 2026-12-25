#include "director/mouse-gesture.h"
#include "director/input-action.h"
#include <cassert>
#include <cstdio>

using Director::MouseGesture;

int main() {
	using G = MouseGesture;
	G gesture;
	Director::PendingInputActions pending;
	assert(gesture.press(G::kLeft, false));
	assert(!gesture.press(G::kLeft, false)); // duplicated down
	assert(!gesture.press(G::kRight, false)); // concurrent button
	assert(gesture.release(G::kRight) == G::kSuppressed);
	assert(gesture.release(G::kLeft) == G::kAccepted);

	// A down/up pair in the same polling pass and a queued handler chain.
	assert(gesture.press(G::kLeft, false));
	pending.queued(3);
	assert(gesture.release(G::kLeft) == G::kAccepted);
	pending.queued(3);
	assert(pending.count() == 6);
	for (int i = 0; i < 100; ++i) {
		assert(!gesture.press(G::kLeft, pending.count() != 0));
		assert(gesture.release(G::kLeft) == G::kSuppressed);
	}
	for (int i = 0; i < 6; ++i)
		pending.popped();
	assert(pending.count() == 0);

	// An executing/frozen input handler blocks a new press, but its release
	// is still suppressed even if the script finishes before that release.
	assert(!gesture.press(G::kRight, true));
	assert(gesture.release(G::kRight) == G::kSuppressed);
	assert(gesture.press(G::kLeft, false));
	assert(gesture.release(G::kLeft) == G::kAccepted);

	// No cooldown: rapid completed actions need no arbitrary delay.
	for (int i = 0; i < 100; ++i) {
		assert(gesture.press(G::kLeft, false));
		assert(gesture.release(G::kLeft) == G::kAccepted);
	}
	assert(gesture.release(G::kRight) == G::kUntracked);

	// Missing release outside movie input (e.g. modal UI).
	assert(gesture.press(G::kLeft, false));
	assert(!gesture.press(G::kRight, false));
	assert(gesture.reconcile(true, false) == G::kRight);
	assert(gesture.owns(G::kLeft));
	assert(!gesture.owns(G::kRight));
	assert(gesture.reconcile(false, false) == G::kLeft);
	assert(!gesture.owns(G::kLeft));
	assert(gesture.press(G::kLeft, false));
	assert(gesture.release(G::kLeft) == G::kAccepted);

	pending.queued(4);
	pending.sync(7);
	assert(pending.count() == 4);
	pending.sync(0);
	assert(pending.count() == 0);

	puts("Director mouse gesture: all state tests passed");
}
