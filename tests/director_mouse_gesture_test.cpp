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
	puts("Director pointer release routing: all state tests passed");
}
