# Message XLib compatibility investigation

Reference: French Windows v2.00; `game/cipher/stage/message.dll` (25219 bytes).
The observed missing handler is `Message` with one stack argument, invoked by
script 429, handler `doYouWantToSave`, from `doQuit` in
`cipher/stage/scrnsz1.dxr`. This does not establish the argument format or
return values. Do not silently substitute a Yes/No/Cancel return value.

## Collect locally, without executing the original DLL

From the portable JOTOFix directory, use the existing native runtime:

```sh
mkdir -p dumps
./JOTOFixEngine --path="$PWD/game" --config="$PWD/state/director.ini" \
  --savepath="$PWD/saves" --extrapath="$PWD/runtime-data" \
  --themepath="$PWD/runtime-data" --dump-scripts \
  --debuglevel=3 --debugflags=lingoexec director:jewels1 2>&1 | \
  grep --line-buffered -iE 'Message|doYouWantToSave|doQuit|SIGABRT|pure virtual' \
  | tee message-trace.log
```

Open the in-game quit menu, reproduce the missing confirmation, then close
the game. Extract relevant disassembled scripts:

```sh
grep -rilE 'doYouWantToSave|doQuit' dumps/ | while IFS= read -r f; do
    printf '\n--- %s ---\n' "$f"
    cat "$f"
done > message-scripts.log
```

Inspect these two logs and, if necessary, the original Message DLL locally
for its XLib declaration and return convention. Keep original game assets
and extracted scripts out of the public repository. Existing user saves must
not be modified by the diagnostic itself; avoid overwriting them in the game.

## Acceptance criteria

- Implement only established Message argument and result conventions.
- Present a genuine native modal dialogue, preserving the original text
  and available choices.
- Test both original choices (Yes and No) separately, with actual save/reload. Resource 128 is a two-button dialogue, not a three-button dialogue.
- Preserve other Director XLib behaviour and report unsupported argument
  forms rather than inventing a result.
- Validate clean native runtime shutdown independently.

## Implementation and validation — 2026-12-11

- Native Message XObject implemented in a932def: constructor, disposal and yes/no question 128 for the French Windows v2.00 reference edition.
- The original caller interprets the returned integer as a boolean; 1 requests saving, 0 skips it. Escape is not an implicit negative answer.
- Linux runtime tests on a932def: two negative responses recorded, no missing Message handler, clean process exit (status 0) in two consecutive logs. The earlier font-loading errors no longer appear.
- Two new portable save files were observed in saves/, each approximately 6 KiB. File creation is validated, but restoration of actual progression and the affirmative Message branch have not yet been explicitly confirmed.
- A single b_do warning occurred around loading. The original loader also passes its end-of-file marker to do(); this is a plausible explanation, not a proven diagnosis. Do not change the Lingo compiler merely to suppress this warning.

- Subsequent user confirmation: saved progression is restored correctly on Linux. The affirmative Message branch remains unconfirmed separately.
