#include "engines/director/lingo/rect-ops.h"
#include <cassert>
using Director::LingoRectValue;

static bool eq(LingoRectValue a, LingoRectValue b) {
	return a.left == b.left && a.top == b.top && a.right == b.right && a.bottom == b.bottom;
}

int main() {
	const LingoRectValue a = { 10, 20, 40, 50 };
	const LingoRectValue reversedX = { 40, 20, 10, 50 };
	const LingoRectValue reversedY = { 10, 50, 40, 20 };
	const LingoRectValue empty = { 20, 20, 20, 50 };
	assert(a.contains(10, 20));
	assert(a.contains(39, 49));
	assert(!a.contains(40, 49));
	assert(!a.contains(11, 50));
	assert(!reversedX.contains(20, 30));
	assert(!reversedY.contains(20, 30));
	assert(!empty.contains(20, 30));
	assert(!reversedX.ordered() && !reversedY.ordered());
	assert(eq(a.intersection({ 30, 40, 80, 90 }), { 30, 40, 40, 50 }));
	assert(eq(a.intersection({ 40, 20, 80, 50 }), { 0, 0, 0, 0 }));
	assert(eq(a.intersection(reversedX), { 0, 0, 0, 0 }));
	assert(eq(reversedY.intersection(a), { 0, 0, 0, 0 }));
	assert(eq(a.intersection(empty), { 0, 0, 0, 0 }));
	assert(eq(a.inflated(5, 6), { 5, 14, 45, 56 }));
	assert(eq(a.inflated(-20, -20), { 30, 40, 20, 30 }));
	assert(!a.inflated(-20, -20).ordered());
	assert(eq(a.inflated(INT_MAX, INT_MAX),
		{ 10 - INT_MAX, 20 - INT_MAX, INT_MAX, INT_MAX }));
	// Position a generic movement constraint relative to a new origin:
	// the source corner must map exactly to the new origin on both axes.
	assert(eq(a.translated(5, 6), { 15, 26, 45, 56 }));
	assert(eq(a.translated(-5, -6), { 5, 14, 35, 44 }));
	assert(eq(a.translated(100 - a.left, 200 - a.top), { 100, 200, 130, 230 }));
	assert(eq(reversedX.translated(5, 6), { 45, 26, 15, 56 }));
	assert(eq(a.translated(INT_MAX, INT_MAX), { INT_MAX, INT_MAX, INT_MAX, INT_MAX }));
	// The two-point overload encloses either ordering of the same points;
	// unlike the explicit edge constructor it cannot create reversed edges.
	assert(eq(LingoRectValue::enclosingPoints(40, 50, 10, 20), a));
	assert(eq(LingoRectValue::enclosingPoints(40, 20, 10, 50), a));
	assert(eq(LingoRectValue::enclosingPoints(10, 50, 40, 20), a));
	assert(eq(LingoRectValue::enclosingPoints(10, 20, 40, 50), a));
	assert(eq(LingoRectValue::enclosingPoints(320, 132, 320, 56).inflated(1, 1),
		{ 319, 55, 321, 133 }));
	assert(eq(LingoRectValue::enclosingPoints(472, 207, 376, 207).inflated(1, 1),
		{ 375, 206, 473, 208 }));
	// For a constrained drag, translate the inflated bounds from the source
	// point to the registration point of the dragged sprite.
	const LingoRectValue vertical = LingoRectValue::enclosingPoints(320, 132, 320, 56)
		.inflated(1, 1).translated(320 - 320, 160 - 132);
	assert(eq(vertical, { 319, 83, 321, 161 }));
	assert(vertical.contains(320, 160) && vertical.contains(320, 84));
	const LingoRectValue horizontal = LingoRectValue::enclosingPoints(472, 207, 376, 207)
		.inflated(1, 1).translated(320 - 472, 160 - 207);
	assert(eq(horizontal, { 223, 159, 321, 161 }));
	assert(horizontal.contains(320, 160) && horizontal.contains(224, 160));
	assert(eq(LingoRectValue::enclosingPoints(320, 160, 320, 160).inflated(25, 25),
		{ 295, 135, 345, 185 }));
	const LingoRectValue large = { -100000, -100000, 100000, 100000 };
	assert(large.contains(70000, 80000));
}
