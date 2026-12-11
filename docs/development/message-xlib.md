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
- Test save, discard and cancel separately, with actual save/reload.
- Preserve other Director XLib behaviour and report unsupported argument
  forms rather than inventing a result.
- Validate clean native runtime shutdown independently.
