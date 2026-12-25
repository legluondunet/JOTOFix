// Standalone policy regression harness. Compile after applying the engine patches:
// c++ -std=c++11 -I <patched-scummvm>/engines tools/test-director-input-palette-policy.cpp -o test-director-policies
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
    // All possible combinations of source flags; no cast ID or movie name.
    for (int bits=0;bits<32;++bits) {
        bool external=bits&1, remap=bits&2, cycling=bits&4, puppet=bits&8, valid=bits&16;
        auto expected=external ? IndexedPaletteRoute::Embedded : ((!remap || cycling || puppet || !valid) ? IndexedPaletteRoute::Score : IndexedPaletteRoute::Cast);
        assert(indexedPaletteRoute(external,remap,cycling,puppet,valid)==expected);
    }
    // A valid but different source CLUT must be interpreted using the score when remap is disabled.
    assert(indexedPaletteRoute(false,false,false,false,true)==IndexedPaletteRoute::Score);
    // Original missing-source fallback still works even if remapping is enabled.
    assert(indexedPaletteRoute(false,true,false,false,false)==IndexedPaletteRoute::Score);
    // True remap with a valid source and an external bitmap retain their original colors.
    assert(indexedPaletteRoute(false,true,false,false,true)==IndexedPaletteRoute::Cast);
    assert(indexedPaletteRoute(true,false,true,true,false)==IndexedPaletteRoute::Embedded);
    puts("PASS: mixed input admission, 100 busy repeats/clicks, paired releases, and 32 palette flag combinations");
}
