# Inline insertion cursor fix, 0.2c

A read-only capture of the user's running 0.2b inline MAME instance is preserved
in `.research-work/markdown-betawise/cursor-after-u/live`. File and editor hashes
agree across three samples. The native gap is valid: `[666,679)`, with raw caret
289. No keys, native calls, resets or writes were sent to that session.

The report was an insertion of `u` before a final visible `h`, followed by the
cursor appearing after `h`. The inline history fallback inserted the right text
but called `h_seek()` before `history_native()` persisted the new character count.
`h_seek()` treated a target equal to the **old** count as EOF. With 24 characters,
inserting at position 23 requests post-edit position 24; that is before the final
`h` in the new 25-character document, not EOF. The optimization instead jumped
to the end of the inline body, beyond `h` and any hidden history runs.

`hi_native()` now positions against the post-edit count
`old_total - removed + added`. It uses the source position for an interior target
and the body-end shortcut only for actual post-edit EOF. The record format is
unchanged (BWI6), and no persistent state, heap or large scratch buffer is added.
Journal edits do not use this inline fallback. Default Markdown features remain
on; this regression does not use the corpus's plain-editing mode.

The new `--case inline-caret` tests the reported phrase, movement before `h`,
`u` insertion, continued typing, undo and redo, and a two-character paste whose
ending ordinal equals the previous document length. It verifies complete source,
source caret, independent native cursor geometry, A7 gap sentinels, and reviewed
exact LCD bitmaps. A clipboard-selection checkpoint retains the usual RAM and
selection assertions rather than claiming a selection bitmap comparison.

The unchanged 0.2b code failed immediately after inserting `u`: native cursor
x=118, expected x=112. The extra six pixels are the verified font's width of `h`.
The 0.2c build passes that same regression. Raw failing and passing files,
descriptors, LCD RAM, build snapshots and logs are retained separately.

A fresh disposable interactive image is prepared at
`/tmp/cowriter-inline-cursorfix-20261127`:

```sh
./mame/mame asneo \
  -rompath /tmp/cowriter-inline-cursorfix-20261127/roms \
  -nvram_directory /tmp/cowriter-inline-cursorfix-20261127/nvram \
  -cfg_directory /tmp/cowriter-inline-cursorfix-20261127/cfg \
  -window -skip_gameinfo
```

Answer Y, Enter on first boot. This starts a fresh document; the original user
session was neither upgraded nor imported. It still runs its original binary.

## Final validation

0.2c passed **82 checkpoints and 76 exact bitmap comparisons**: the new
11-checkpoint insertion/paste regression on both inline and journal builds,
30 inline undo checkpoints, 17 backspace checkpoints, 6 wrapped-viewport
checkpoints and 7 history-retirement checkpoints. Each inline run and the fresh
interactive session use the identical image (SHA-256
`20106ea746cfd9991fec18ab7682fbabdb0d8d5b5a55f6d981679fb201d5e878`).
The source snapshots match the final C/inc files. Counts and evidence paths are
recorded in `cursor-after-u/acceptance.json`. The first `repro-old` attempt had
an incorrect expected caret for its navigation checkpoint; `repro-old-v2` is the
correct failing insertion regression and is the evidence for the six-pixel jump.
