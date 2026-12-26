#include "director/d4-window-drag-policy.h"
#include <cassert>
#include <cstdio>

int main() {
	using Director::directorWindowDragAllowed;
	const int versions[] = {200, 300, 399, 400, 404, 499, 500, 600, 1100};
	for (int version : versions) {
		assert(!directorWindowDragAllowed(version, true, true));
		assert(!directorWindowDragAllowed(version, true, false));
		assert(directorWindowDragAllowed(version, false, true));
		assert(directorWindowDragAllowed(version, false, false) ==
				(version < 400 || version >= 500));
	}
	// Lingo can re-show or hide the title of an already-created MIAW.
	for (int i = 0; i < 1000; ++i) {
		assert(directorWindowDragAllowed(404, false, true));
		assert(!directorWindowDragAllowed(404, false, false));
		assert(directorWindowDragAllowed(404, false, true));
	}
	puts("PASS: Director window drag policy, 36 version/stage/title cases and 1000 title-visibility cycles");
}
