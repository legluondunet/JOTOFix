namespace Director { enum ExistingCastType { kCastPalette = 4 }; }
#include "common/input-press-tokens.h"
#include "director/input-action.h"
#include "director/mouse-gesture.h"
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
    MouseGesture mouse;
    KeyActionEdges<400> keys;
    bool actionRunning = false;
    PendingInputActions pending;
    auto ready = [&](bool scoreWait=false) { return canStartInputAction(actionRunning, pending.count(), mouse.hasAcceptedPress(), scoreWait); };
    auto mouseDown = [&](MouseGesture::Button b) { return mouse.press(b, !ready()); };
    auto keyDown = [&](int key, bool repeat) { bool accept=ready(); keys.press(key,repeat,accept); return accept; };
    assert(mouseDown(MouseGesture::kLeft));
    // A held pointer action excludes keyboard/controller actions and the other button.
    assert(!keyDown(10,false)); assert(!keys.release(10));
    assert(!mouseDown(MouseGesture::kRight));
    assert(mouse.release(MouseGesture::kRight)==MouseGesture::kSuppressed);
    assert(mouse.release(MouseGesture::kLeft)==MouseGesture::kAccepted);
    // The animation is still running after release. Refuse each new action.
    actionRunning=true;
    for (int i=0;i<100;++i) {
        assert(!mouseDown(MouseGesture::kLeft));
        assert(mouse.release(MouseGesture::kLeft)==MouseGesture::kSuppressed);
        assert(!keyDown(11,true));
        assert(!keyDown(12,false)); assert(!keys.release(12));
    }
    assert(!keys.release(11));
    actionRunning=false;
    // Holding a direction resumes with the next repeat, not a stored backlog.
    assert(keyDown(11,true)); actionRunning=true;
    assert(!keyDown(11,true)); assert(keys.release(11)); // release retained
    assert(!mouseDown(MouseGesture::kRight));
    assert(mouse.release(MouseGesture::kRight)==MouseGesture::kSuppressed);
    assert(ready(true)); // Score explicitly waits for a new click
    actionRunning=false;
    assert(keyDown(15,false)); assert(keys.release(15));
    assert(mouseDown(MouseGesture::kLeft)); assert(!ready(true));
    assert(mouse.reconcile(false,false)==MouseGesture::kLeft);
    assert(ready());
    assert(keys.release(16)); // untracked edge at a scene change
    // Background Lingo activity is not a player action. Permit the first
    // click in the queue, then exclude all subsequent presses until drained.
    bool backgroundRunning = true;
    int queueSize = 3; // e.g. non-action entries handled by Lingo
    pending.sync(queueSize);
    assert(backgroundRunning && ready());
    assert(mouseDown(MouseGesture::kLeft));
    pending.queued(5); queueSize += 5; // a chain for one mouseDown
    assert(mouse.release(MouseGesture::kLeft)==MouseGesture::kAccepted);
    pending.queued(5); queueSize += 5; // paired mouseUp is never rejected
    for (int i=0;i<100;++i) {
        assert(!keyDown(11,true));
        assert(!mouseDown(MouseGesture::kLeft));
        assert(mouse.release(MouseGesture::kLeft)==MouseGesture::kSuppressed);
    }
    for (int i=0;i<3;++i) --queueSize; // ordinary entries are not action handlers
    assert(pending.count()==10);
    for (int i=0;i<10;++i) {
        pending.popped(); --queueSize;
        actionRunning=true;
        assert(!ready());
        actionRunning=false;
    }
    assert(queueSize==0 && ready());
    assert(backgroundRunning && keyDown(11,true));
    pending.queued(3);
    assert(keys.release(11));
    assert(!ready());
    // Scene replacement or cancellation can clear pending handlers.
    pending.sync(0);
    assert(ready());
    // Native Score click-to-continue is never blocked by unrelated work.
    actionRunning=true; pending.queued(2);
    assert(ready(true)); assert(!ready());
    pending.sync(0); actionRunning=false;
    for (int i=0;i<100;++i) {
        assert(mouseDown(MouseGesture::kLeft));
        assert(mouse.release(MouseGesture::kLeft)==MouseGesture::kAccepted);
        assert(ready()); // no fabricated delay between independent clicks
    }
    // A held physical down may reserve just one slot while busy. Repeats
    // never renew it; a release, another press or backend reset invalidates it.
    Common::InputPressTokens<402> tokens;
    AnticipatedInput anticipated;
    assert(!anticipated.offer(AnticipatedInput::Keyboard, 11, false, false, false));
    assert(!anticipated.offer(AnticipatedInput::Keyboard, 11, true, true, false));
    assert(!anticipated.offer(AnticipatedInput::Pointer, 1, false, true, true));
    tokens.press(11, false);
    const unsigned initialToken = tokens.token(11);
    assert(initialToken && anticipated.offer(AnticipatedInput::Keyboard, 11, false, true, false));
    for (int i=0;i<100;++i) {
        tokens.press(11,true);
        assert(tokens.token(11)==initialToken);
        assert(!anticipated.offer(AnticipatedInput::Keyboard,11,true,true,false));
        assert(!anticipated.offer(AnticipatedInput::Pointer,1,false,true,false));
    }
    assert(!anticipated.release(AnticipatedInput::Keyboard,12));
    tokens.release(11); // release may be consumed by a modal window
    assert(tokens.token(11)==0 && anticipated.pending());
    assert(anticipated.release(AnticipatedInput::Keyboard,11) && !anticipated.pending());
    tokens.press(11,false);
    assert(tokens.token(11)!=initialToken);
    assert(anticipated.offer(AnticipatedInput::Keyboard,11,false,true,false));
    anticipated.clear(); // take exactly one press before invoking the handler
    assert(!anticipated.pending());
    tokens.press(400,false); // mapped pointer
    const unsigned mouseToken=tokens.token(400);
    assert(anticipated.offer(AnticipatedInput::Pointer,1,false,true,false));
    tokens.release(400);
    tokens.press(400,false); // release and fresh press while a modal owns input
    assert(tokens.token(400)!=mouseToken);
    anticipated.clear();
    tokens.clear(); // focus loss, input changed, or purge
    assert(!tokens.token(11) && !tokens.token(400));
    tokens.press(11,true);
    assert(!tokens.token(11)); // repeat cannot recreate a purged physical press
    tokens.press(400,false);
    assert(tokens.token(400) && tokens.token(400)!=mouseToken);
    assert(!tokens.token(-1) && !tokens.token(402));
    // A held repeat may be admitted behind a background script, but must
    // not start a gameplay action after that particular press has ended.
    QueuedKeyRepeat repeat;
    tokens.press(11,false);
    unsigned heldToken = tokens.token(11);
    repeat.begin(20,11,heldToken);
    assert(repeat.allow(19,0)); // unrelated event
    repeat.cancelKey(12); // unrelated release
    assert(repeat.waiting());
    tokens.release(11);
    assert(!repeat.allow(20,tokens.token(11)));
    assert(!repeat.allow(20,heldToken)); // skip every handler of the cancelled chain
    assert(repeat.allow(21,0)); // independent key-up or pointer event
    tokens.press(11,false);
    repeat.begin(22,11,tokens.token(11));
    tokens.release(11);
    tokens.press(11,false);
    assert(!repeat.allow(22,tokens.token(11))); // new hold is not old hold
    repeat.begin(23,11,tokens.token(11));
    assert(repeat.allow(23,tokens.token(11)));
    assert(!repeat.waiting());
    repeat.cancelKey(11);
    tokens.release(11);
    assert(repeat.allow(23,0)); // already started: preserve chain/continuation
    repeat.begin(24,11,0); // backend without physical tokens
    repeat.cancelKey(11);
    assert(!repeat.allow(24,0));
    repeat.begin(25,11,0);
    assert(repeat.allow(25,0));
    tokens.press(11,false);
    repeat.begin(26,11,tokens.token(11));
    repeat.cancel(); // focus, input device or modal transition
    assert(!repeat.allow(26,tokens.token(11)));
    repeat.begin(27,11,tokens.token(11));
    tokens.clear(); // reset consumed without a key-up
    assert(!repeat.allow(27,tokens.token(11)));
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
    puts("PASS: mixed input admission, busy repeats/clicks, bounded pending action chain, held-press tokens, single anticipation, 100 independent clicks, paired releases, 14 palette regressions and 512 palette flag combinations");
}
