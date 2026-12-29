# Director builtin error recovery upstream audit (2026-12-29)

Stable JOTOFix build 153 remains unchanged (audit base dca074ae552663fd6aeecdaec636bb4c305b25e4; ScummVM fork pinned at a865e9ab8567bdc551d7a21ee263c367430b2a71). The candidate stacks on the isolated 0115 narrow-matte backport (7efab97d3e7dfe58ce9cb970ae476c2763e5ee6f), not on the stable branch.

## Finding and upstream solution

The stable source was reconstructed for lingo-builtins.cpp and lingo-code.cpp from the pinned fork, the build's inline count diagnostic, and all 21 matching patch files in the active application order. The resulting blobs are f16c8bacb30f61d935831920a632b1e60c4a7f0b and 41d19a3a095f8bb55a5ce998c889fd83af2c05ca. Both still have the fatal missing-return check and old getProp type check.

Two upstream corrections from Dec 27 address this:

- [5f93654a761a4ce1c38ffb707f13f6b561c4ebcb](https://github.com/scummvm/scummvm/commit/5f93654a761a4ce1c38ffb707f13f6b561c4ebcb): report invalid getProp input as a script error; maintain one VOID result if a builtin has already reported an error.
- [062fc423d66638c5e2ef7b25a1900aa490d88f18](https://github.com/scummvm/scummvm/commit/062fc423d66638c5e2ef7b25a1900aa490d88f18): report a missing builtin result via lingoError rather than the engine-level error function.

0116 combines the exact upstream changes, adjusting one surrounding whitespace context for the pinned source. Normal Lingo error behavior (abort current script, or flag an expected test error) is retained. Strict debugging can still deliberately fail. Actual extra/under-popped stack values are still fatal as before. No gameplay or timing code, scripts, data or per-puzzle conditions are changed.

The historical JOTOFix error "Builtin 'getAt' did not return value" matches this class of fatal error, but the root cause of invalid arguments or script state is not necessarily the same. This is defensive error recovery, not a substitute for fixes 0098/0100/0101/0102 or a claim that every crash or black screen is solved. In particular, bad indices of the wrong type that leave arguments on the stack are outside this patch's scope.

## Validation

The source-extraction C++ test exercises the actual result check, getAt function, type/bounds macros, and invalid-property default clause, with minimal stand-ins for Lingo types and reporting (not a complete runtime).
- Original: 67 controls pass; the missing-result regression terminates the simulated engine-level error path.
- Patched: 67 controls and 40 regressions pass, including invalid list, out-of-range index, expected/script error, missing result without prior error, no duplicate reporting, and preservation of the stack and ordinary result.
- Patch application and build-script syntax verified. Added the test to the next normal build.
- No full compilation, game test, CI workflow dispatch, or stable-branch merge. Both changes are already upstream; no new ScummVM submission required.
