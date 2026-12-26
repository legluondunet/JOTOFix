namespace Director { enum ExistingCastType { kCastPalette = 4 }; }
#include "director/d4-drag-release.h"
#include "director/castmember/indexed-palette-policy.h"
#include <cassert>
#include <cstdio>
using namespace Director;
int main() {
    // A real script-driven drag is not an ordinary D4 drop on another sprite.
    D4DragRelease drag;
    drag.begin(12);
    assert(drag.finish(10, true, true, 1)==12);
    assert(drag.pressed()==0);
    // Keep ownership even when the sprite handler has already restored the tile.
    assert(drag.target(10)==12);
    assert(drag.target(11)==0);
    // No implicit capture for a visible source, missing handler, absent or
    // ambiguous newly visible copies, or a release without a tracked press.
    drag.begin(12); assert(!drag.finish(11,false,true,1));
    drag.begin(12); assert(!drag.finish(12,true,false,1));
    drag.begin(12); assert(!drag.finish(13,true,true,0));
    drag.begin(12); assert(!drag.finish(14,true,true,2));
    assert(!drag.finish(15,true,true,1));
    drag.begin(99); assert(drag.finish(16,true,true,1)==99);
    drag.begin(0); assert(!drag.target(16));
    // Routing is not admission. Physical presses can arrive arbitrarily
    // quickly and both buttons may be down. No timers or pending action gate.
    PointerReleaseOwner owner;
    for (int i=0;i<1000;++i) {
        owner.press(PointerReleaseOwner::kLeft);
        assert(owner.owns(PointerReleaseOwner::kLeft));
        owner.press(PointerReleaseOwner::kRight);
        assert(owner.owns(PointerReleaseOwner::kLeft));
        assert(owner.owns(PointerReleaseOwner::kRight));
        owner.release(PointerReleaseOwner::kLeft);
        assert(!owner.owns(PointerReleaseOwner::kLeft));
        assert(owner.owns(PointerReleaseOwner::kRight));
        owner.release(PointerReleaseOwner::kRight);
        assert(!owner.owns(PointerReleaseOwner::kRight));
    }
    owner.press(PointerReleaseOwner::kLeft);
    owner.press(PointerReleaseOwner::kRight);
    owner.reconcile(false,true);
    assert(!owner.owns(PointerReleaseOwner::kLeft));
    assert(owner.owns(PointerReleaseOwner::kRight));
    owner.reconcile(false,false);
    assert(!owner.owns(PointerReleaseOwner::kRight));
    // At dispatch, each primary mouse-down establishes its own drag evidence.
    // The following releases must resolve in FIFO order including when future
    // input has already been received by the OS.
    for (int i=0;i<1000;++i) {
        int eventId = 100+2*i;
        unsigned channel = 3+(i%10);
        drag.begin(channel);
        assert(drag.finish(eventId,true,true,1)==channel);
        assert(drag.target(eventId)==channel);
        assert(drag.target(eventId+1)==0);
        // A release without a prior dispatched down never acquires a source.
        assert(drag.finish(eventId+1,true,true,1)==0);
    }
    using R = IndexedPaletteRoute;
    // Regression fixtures: palette IDs are intentionally not part of this policy.
    // Loading bitmap: default system source, custom palette selected by local score.
    assert(indexedPaletteRoute(false,false,false,false,false,true,false,true,true)==R::Score);
    // Navigation: valid custom source, system score; preserve artwork.
    assert(indexedPaletteRoute(false,false,false,false,false,true,false,false,false)==R::Cast);
    // Shared UI: custom source with a different custom score; preserve artwork.
    assert(indexedPaletteRoute(false,false,false,false,false,true,false,false,true)==R::Cast);
    // Shared bitmap using default system palette does not inherit foreign score.
    assert(indexedPaletteRoute(false,false,false,false,false,true,false,true,false)==R::Cast);
    // Default system source with remapping allowed is interpreted using its source.
    assert(indexedPaletteRoute(false,false,true,false,false,true,false,true,true)==R::Cast);
    // Missing source (including puzzle tiles), puppet and external cases.
    assert(indexedPaletteRoute(false,false,false,false,false,false,false,false,true)==R::Score);
    assert(indexedPaletteRoute(false,false,true,false,false,false,false,false,true)==R::Score);
    assert(indexedPaletteRoute(false,false,true,false,true,true,false,false,false)==R::Score);
    assert(indexedPaletteRoute(false,true,false,true,true,false,false,true,true)==R::Embedded);
    // Restore native indexed remapping exactly: no-remap/cycling/matching palette.
    assert(indexedPaletteRoute(true,false,false,false,false,true,false,false,false)==R::NativeIndices);
    assert(indexedPaletteRoute(true,false,true,true,false,true,false,false,false)==R::NativeIndices);
    assert(indexedPaletteRoute(true,false,true,false,false,true,true,false,false)==R::NativeIndices);
    assert(indexedPaletteRoute(true,false,true,false,false,false,false,false,false)==R::Cast);
    assert(indexedPaletteRoute(true,true,false,false,false,false,false,true,true)==R::Embedded);
    for (int bits=0;bits<512;++bits) {
        bool indexed=bits&1, external=bits&2, remap=bits&4, cycling=bits&8, puppet=bits&16,
             valid=bits&32, same=bits&64, defaultSystem=bits&128, localScore=bits&256;
        auto route=indexedPaletteRoute(indexed,external,remap,cycling,puppet,valid,same,defaultSystem,localScore);
        if (external) assert(route==R::Embedded);
        else if (indexed) assert(route==((!remap || cycling || same) ? R::NativeIndices : R::Cast));
        else if (puppet || !valid) assert(route==R::Score);
        else if (!remap && defaultSystem && localScore) assert(route==R::Score);
        else assert(route==R::Cast);
    }
    puts("PASS: 1000 rapid independent dual-button gestures, FIFO drag release ownership, 14 palette regressions and 512 palette flag combinations");
}
