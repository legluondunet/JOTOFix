#!/usr/bin/env python3
"""Source regression for removal of a game-specific missing-handler override.

Run against the patched engine source tree, not the JOTOFix repository root.
This verifies dispatch structure; it does not emulate Director or the game.
"""
import re
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
director = root / "engines/director"
code = (director / "lingo/lingo-code.cpp").read_text()
lingo = (director / "lingo/lingo.cpp").read_text()
movie = (director / "movie.cpp").read_text()

def section(s, start, end):
    return s[s.index(start):s.index(end, s.index(start))]

named = section(code, "void LC::call(const Common::String", "void LC::call(const Symbol")
for token in ("tellHidden", "gMapNavigator", "MapNav", "getGameId"):
    assert token not in named, "Game-specific fallback still active: " + token

# Method/handler/builtin precedence, including the native 'the' fallback.
order = [
    "target->getMethod",
    "g_lingo->getHandler(name)",
    "g_lingo->_builtinListHandlers[name]",
    "g_lingo->_builtinFuncs[name]",
    "g_lingo->_builtinCmds[name]",
    "g_lingo->getTheEntity",
]
positions = [named.index(token) for token in order]
assert positions == sorted(positions)
assert re.search(r"g_lingo->push\(res\);\s*return;\s*\}\s*call\(funcSym, nargs, allowRetVal\);\s*\}\s*$", named)

# Handler scope remains the active window/movie, local context, its
# casts/shared cast and existing embedded host scope. No global movie search.
lookup = section(lingo, "Symbol Lingo::getHandler(", "void LingoArchive::patchCode(")
assert "_state->context->_functionHandlers.contains(name)" in lookup
assert "g_director->getCurrentMovie()->getHandler(name" in lookup
scope = section(movie, "Symbol Movie::getHandler(", "Common::String Movie::formatMovieInfo(")
assert "_casts.contains(castLibHint)" in scope
assert "_sharedCast->_lingoArchive->functionHandlers.contains(name)" in scope
assert "_parentMovie->getHandler(name, castLibHint)" in scope
# Missing handlers must follow the unchanged error path, not synthesize a
# successful result. Native abort prevents further instructions on that call.
undefined = section(code, "void LC::call(const Symbol", "if (funcSym.type != HANDLER")
assert "Call to undefined handler" in undefined
assert re.search(r"for \(int i = 0; i < nargs; i\+\+\)\s*g_lingo->pop\(\);", undefined)
assert re.search(r"if \(allowRetVal\)\s*g_lingo->pushVoid\(\);", undefined)
error = section(lingo, "void Lingo::lingoError(", "void Lingo::resetLingoGo(")
assert "_abort = true;" in error
assert re.search(r"while \(!exitRequested\(\) && !_abort", lingo)
print("PASS: native lookup scope, method/builtin precedence and undefined-handler abort; no Jewels/MapNav override")
