namespace Director { enum ExistingCastType { kCastPalette = 4 }; }
#include "director/input-action.h"
#include "director/mouse-gesture.h"
#include "director/castmember/indexed-palette-policy.h"
#include <cassert>
#include <cstdio>
using namespace Director;
int main() {
    MouseGesture mouse;
    KeyActionEdges<400> keys;
    bool engineBusy = false;
    auto ready = [&](bool scoreWait=false) { return canStartInputAction(engineBusy, mouse.hasAcceptedPress(), scoreWait); };
    auto mouseDown = [&](MouseGesture::Button b) { return mouse.press(b, !ready()); };
    auto keyDown = [&](int key, bool repeat) { bool accept=ready(); keys.press(key,repeat,accept); return accept; };
    assert(mouseDown(MouseGesture::kLeft));
    // A held pointer action excludes keyboard/controller actions and the other button.
    assert(!keyDown(10,false)); assert(!keys.release(10));
    assert(!mouseDown(MouseGesture::kRight));
    assert(mouse.release(MouseGesture::kRight)==MouseGesture::kSuppressed);
    assert(mouse.release(MouseGesture::kLeft)==MouseGesture::kAccepted);
    // The animation is still running after release. Refuse each new action.
    engineBusy=true;
    for (int i=0;i<100;++i) {
        assert(!mouseDown(MouseGesture::kLeft));
        assert(mouse.release(MouseGesture::kLeft)==MouseGesture::kSuppressed);
        assert(!keyDown(11,true));
        assert(!keyDown(12,false)); assert(!keys.release(12));
    }
    assert(!keys.release(11));
    engineBusy=false;
    // Holding a direction resumes with the next repeat, not a stored backlog.
    assert(keyDown(11,true)); engineBusy=true;
    assert(!keyDown(11,true)); assert(keys.release(11)); // release retained
    assert(!mouseDown(MouseGesture::kRight));
    assert(mouse.release(MouseGesture::kRight)==MouseGesture::kSuppressed);
    assert(ready(true)); // Score explicitly waits for a new click
    engineBusy=false;
    assert(keyDown(15,false)); assert(keys.release(15));
    assert(mouseDown(MouseGesture::kLeft)); assert(!ready(true));
    assert(mouse.reconcile(false,false)==MouseGesture::kLeft);
    assert(ready());
    assert(keys.release(16)); // untracked edge at a scene change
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
    puts("PASS: mixed input admission, 100 busy repeats/clicks, paired releases, 14 palette regressions and 512 palette flag combinations");
}
