# Lingo do and disc edition audit (2026-12-29)

Baseline: validated Linux build 159; integrated runtime commit `26e80dcc8d2e9d4418b68c2e046dbe5256d4ef52`; pinned Director source `a865e9ab8567bdc551d7a21ee263c367430b2a71`.

## No runtime correction justified for the do warning yet

The 68 locally available JOTOFix session logs contain 119 FileIO END FILE markers and 119 "b_do(): compiled code did not return handler, ignoring!" messages in 60 logs with that warning. 118 warnings occur immediately after the marker; one occurs after intervening navigation/palette diagnostics. Two tester-supplied saves terminate with the same literal sentinel and CR. In build 159, all five save restores show the immediate marker/warning pair, with successful subsequent gameplay and clean exit.

The pinned source makes the observed pairing plausible: the preprocessor normalizes CRs and adds a final newline; the case-insensitive lexer recognizes an isolated end clause with an optional identifier; the parser permits a stray end clause at top level and returns a null AST child; code generation emits kEventGeneric only when executable assembly is nonempty. The builtin warns and returns for a context with no generic handler, rather than reporting a parse failure. The inspected upstream b_do implementation has the same behavior.

Sources:
- [lexer](https://github.com/legluondunet/scummvm/blob/a865e9ab8567bdc551d7a21ee263c367430b2a71/engines/director/lingo/lingo-lex.l)
- [parser](https://github.com/legluondunet/scummvm/blob/a865e9ab8567bdc551d7a21ee263c367430b2a71/engines/director/lingo/lingo-gr.y)
- [code generator](https://github.com/legluondunet/scummvm/blob/a865e9ab8567bdc551d7a21ee263c367430b2a71/engines/director/lingo/lingo-codegen.cpp)
- [builtin](https://github.com/legluondunet/scummvm/blob/a865e9ab8567bdc551d7a21ee263c367430b2a71/engines/director/lingo/lingo-builtins.cpp)

This is strong circumstantial evidence of a harmless sentinel/no-executable-code case, not a trace of the exact argument to do or proof of native Director semantics. Do not blanket-suppress this warning, change save scripts, or claim a fix for intermittent black-screen restores. If a concrete symptom appears, collect a bounded read-only diagnostic or inspect the original caller from the user's local media. No patch, compilation, or upstream submission is warranted on the current evidence.

## Multi-edition support: first inspection

The current installer (`src/install.rs`) embeds only `data/fr-v2-inventory.tsv` and verifies the 187 reference paths and sizes. The pinned Director detection table also enables only French Windows v2.00. The original-game Message XObject replacement was introduced with French-specific dialog resources and explicit language validation; subsequent patches must be reviewed before extending its support. Custom GUI labels currently distinguish French and English.

The [upstream detection table](https://github.com/scummvm/scummvm/blob/master/engines/director/detection_tables.h) lists Windows English v2.00 (D404), Windows English v2.0.1 (D404, a demo uses the same two detection signatures), Windows German (D404), Macintosh English/French (D404, resource-fork detection), and Windows/Macintosh 1999 re-release (D700). These are detector entries, not evidence that JOTOFix or upstream completes each edition. D700 and Macintosh media need separate work; demos are not the full game.

Next: start with a user-owned Windows English v2.00 CD or another available D4 Windows retail CD. Use the existing read-only `--inspect-iso` and `--inspect-imports` options to obtain metadata. Do not distribute or receive complete CD images for this audit. Preserve the reference French profile and require an independent explicit edition inventory, unambiguous detector signatures, XObject/import audit, edition-specific save/state separation, appropriate interface language, and gameplay checks. Do not accept every image with a file called JEWELS.EXE or silently mix editions. The same-signature v2.0.1 demo requires extra discrimination from retail media. No compatibility claim or runtime modification yet.
