# Director preLoadCast audit (2026-12-29)

Stable build 153 remains unchanged (audit base dca074ae552663fd6aeecdaec636bb4c305b25e4; ScummVM fork pinned at a865e9ab8567bdc551d7a21ee263c367430b2a71). This candidate continues integration/director-upstream-backports from ebab2b769eac78b4fc77272dc297be3b1ca54a7a (0115 and 0116).

## Finding

The original b_preLoadCast of the pinned runtime returns 1 for zero or one argument, and leaves the one argument on the Lingo stack. Exactly two arguments are consumed, with the last argument assigned to the result; surplus arguments can leave another stack imbalance. It does not derive the result from the actual cast members. The upstream implementation still simulates preloading; it does not introduce new eager resource loading or fix rendering/streaming stalls.

Two upstream commits, applied in order without changing their production logic or Lingo test additions:

- [6e0c4780f9cc9d81fe36fa8e68ccd93ec3e4fe2e](https://github.com/scummvm/scummvm/commit/6e0c4780f9cc9d81fe36fa8e68ccd93ec3e4fe2e): consume all supplied arguments.
- [72f15f9e56e51892932e43dabcf6e6785c21239a](https://github.com/scummvm/scummvm/commit/72f15f9e56e51892932e43dabcf6e6785c21239a): report the actual last member in the simulated loading order, using resource offsets through Director 6 and numerical order from Director 7 onward. Handle cast references, shared cast fallback and invalid arguments according to the upstream implementation.

Both hunks apply directly to the reconstructed JOTOFix source following patch 0116 (lingo-builtins.cpp baseline blob a7d21b6d61d81d7be4bf1f4f60d7c08a1080ffdb; patched blob 0ff0fcfeeaacc18073d8045553371d832d91a54d). Required cast, archive, member, datum and movie APIs are present in the pinned source. The upstream test changes are also included; their original fixture has not been run here.

## JOTOFix relevance (no puzzle solutions)

A read-only inspection of the seven locally available DXR copies searched the parsed Lnam/Lscr bytecode for external call opcodes resolving to preLoadCast or preLoadMember, rather than counting strings alone. Two calls were found in distinct movies (stone_02.dxr and stone_19.dxr). Both pass two arguments, do not request a function return on the stack, and are followed by a handler return. The first uses a range within the local CAS* entry count, while the second computes a range at runtime. The other inspected movies contain the name but no matching decoded calls; two copies represent the shared movie. This is a limited sample, not the entire game or a trace of actual execution, and the result could still be read by a caller in another handler. No game files or proprietary script excerpts are added to the repository.

This means the one-argument stack defect is real but is not implicated by these two observed call sites. There is no proof that preLoadCast caused the intermittent compass black screen or loading delay. Do not remove the earlier video, thaw, or resource-directory fixes based on this finding.

## Validation

- Existing baseline: 18 normal two-argument controls pass, one-argument regression fails (stack contains one extra value, result 1 instead of 2).
- Patched source: 18 controls, 2 stack and 40 resource-order/argument cases pass in a compiled C++ harness extracting the production implementation with synthetic archive and Lingo stand-ins. These include D3/D4 media ordering, shared cast, missing archive, named/reference arguments, invalid ranges, later Director member ordering and list input.
- Git patch application and build-script syntax verified; test wired into the next normal build.
- Complete engine compilation and real-game tests remain pending. No CI workflow dispatch; no stable-branch merge. Both upstream commits are already in ScummVM; do not resubmit.
