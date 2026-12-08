# Backspace corruption: native gap sentinel

2026-11-27. Fixed in CoWriter BetaWise **0.2b**. This corrects a data-corruption
bug in the gap insertion optimization described in [UNDO-VIEWPORT.md](UNDO-VIEWPORT.md).
Inline BWI6 and journal BWJ5 record formats are unchanged.

## Live observation and reproduction

The running interactive MAME instance used the previous inline viewport build.
Its Neo RAM was captured read-only through the host process memory interface;
no keys, guest calls, register writes or resets were sent to that instance.
Three captures preserve the same file/editor/probe data. The editor's live gap
bounds were **start 553, end 550**, an impossible reversed range. Its file already
contained malformed records and exposed A7 filler bytes. This was file/buffer
corruption, not just a screen repaint issue. Once these bounds are invalid, a
concatenated "logical file" dump must not be treated as a valid decoded document.

Evidence: workspace `.research-work/markdown-betawise/backspace-corruption/live/`
contains the raw Neo RAM, file buffers, descriptor, process maps/command and
capture metadata. It is a forensic RAM capture, not a resumable full CPU save state
or a screenshot-based test oracle. The original interactive session is untouched.

The exact reported sentence plus eleven backspaces passed from a clean session,
which started with more unused gap space. Extending deletion deterministically
reproduced the failure: after the fifteenth backspace the gap was zero bytes;
the next backspace returned invalid text. Earlier history can reach that boundary
with fewer keystrokes. `stress-1` preserves this failing run. The earlier suite
used short consecutive backspace groups and did not cover this exhaustion point.

## Cause and correction

Our direct metadata insertion allowed `n <= gap_size`, consuming every byte of
the native editable gap. AlphaWord relies on an A7 sentinel remaining there.
The next native edit/normalization could no longer identify that gap correctly.
Unsigned gap-size arithmetic and native fallback after a failed view could then
amplify the damage into overwritten source/history records.

* Direct insertion now requires `n < gap_size` and a nonempty valid gap. At least
  one native A7 byte remains. Otherwise the established file-insertion fallback
  grows/shifts storage while preserving the existing gap.
* Bound views reject reversed gap bounds before subtracting them.
* History hooks reject editing keys on an invalid descriptor. The general editing
  handler consumes a failed view instead of handing the key back to AlphaWord.
* Capture validation checks gap bounds. New backspace regressions also require a
  positive gap and verify that **every byte** of its unused range remains A7.
* The independent host decoder checks matched N/E birth/death identities as well
  as packet framing, visible text and persisted character count for BWI6 files.

No extra heap or document-sized buffer is introduced. The invalid live buffer
is preserved for analysis; the hotfix does not claim to reconstruct already
corrupted text automatically.

## Added regressions

* The reported sentence, every backspace to its comma, retyping, undo and redo.
* Deleting all 46 characters one at a time, retyping, and three further suffix
  deletion/retyping cycles: **84 checkpoints**. The old code failed at the empty
  gap; the fixed implementation retains at least one A7 byte throughout.
* Holding Backspace through empty text, then typing and undoing/redoing the held
  deletion and new insertion.

All screen acceptance uses reviewed local glyph profiles, exact bitmap checks,
independent controller/cursor assertions, native cursor hide/restore and three
identical LCD RAM samples. No model inference or screenshot interpretation is
used. Final evidence uses `verified-*` in the same evidence directory; intermediate
experiments remain separately named.

## Final verification and fixed session

The final 0.2b source passed **537 checkpoints and 484 exact bitmap comparisons**.
Each history backend passed 263 checkpoints / 237 bitmaps; the no-history baseline
passed 11 checkpoints / 10 bitmaps. This includes the new sentence, exhaustion,
held-repeat and retyping cases, paired boundary identities, ordinary undo/redo,
viewport/scrolling, actual RAM pressure, budget retirement, rejection without
mutation, literal reserved bytes, font preservation and large-document tests.
The smallest captured inline gap was **one byte**, always A7. Each backend uses
one standard-budget binary across its cases; 512-byte budget variants differ
intentionally. Source and prepared-session image hashes were verified.

Machine-readable acceptance and source hashes are in `acceptance.json` and
`fixed-source-hashes.json` in the evidence directory.

Start the **new** inline session from the workspace root:

```sh
./mame/mame asneo \
  -rompath /tmp/cowriter-inline-gapfix-20261127/roms \
  -nvram_directory /tmp/cowriter-inline-gapfix-20261127/nvram \
  -cfg_directory /tmp/cowriter-inline-gapfix-20261127/cfg \
  -window -skip_gameinfo
```

Replace `inline-gapfix` with `journal-gapfix` for journal history. Answer Y, then
Enter on first boot. These fresh sessions contain the tested 0.2b images and do
not import the damaged live buffer or overwrite any prior interactive session.
