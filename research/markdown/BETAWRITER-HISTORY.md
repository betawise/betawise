# BetaWriter stage 5: journal undo and reconciliation

BetaWriter owns persistent transactions around the public native editor. It
uses no A-line shim, AlphaWord state lookup, private layout routine or custom
text engine. Neo and AS3000 share capture, storage, validation and replay;
AS3000 rebuilds no Markdown font controls.

## User behavior and mutation policy

- Ctrl-Z undoes; Ctrl-Y and Ctrl-Shift-Z redo. Caps Lock does not change these
  shortcuts or clipboard commands. Navigation and file/focus changes end the
  current typing/deletion group. Adjacent typing/backspaces/deletes group for
  up to 1.5 seconds between events.
- Selection replacement, paste, cut, list continuation and smart punctuation
  retain their triggering command's changes together. Copy leaves history and
  the plain clipboard unchanged. Each completed Replace All match is a separate
  transaction; cancellation retains completed matches and their undo records.
- Each file retains at most 16 transactions within a 16 KiB encoded journal.
  Old applied transactions retire to make room. A new edit after undo discards
  redo. An edit too large to record is rejected before deleting its selection;
  the app does not silently perform an untracked edit.
- Replay restores source, caret, selection and source-based viewport bookmarks.
  Derived Neo styles are recomputed from live Markdown, not saved as user edits.
  The native editor still owns wrapping and drawing. Public save/refresh/init calls
  exclude retained history from document-size policy; replay can restore text
  accepted before the size preference was lowered.
- Clear/recovery retains the native saved-extent workflow, separate from undo.
  Full recovery can restore the journal along with its text. Partial recovery
  exposes plain source without a partial journal; subsequent editing starts a
  new journal. Further editing can consume native recoverable tail storage.
- Renaming, saving, copying, USB Send and Manager retrieval preserve history.
  An externally changed file invalidates cached descriptors; a recognized
  incoming journal is discarded before editing, establishing an import barrier.
  Thus undo cannot resurrect text from before a Manager receive. Invalid or
  unsupported incoming encoding is rejected intact before editable init.

## Storage and failure handling

`History.c` coordinates transactions and replay; `HistoryStorage.c` implements
encoded storage and validation. `HistoryInternal.h` describes the BWJ6 records.
The trailing root and T/O/B/A packets use the ROM's opaque BF framing, at most
64 bytes per frame. Each frame has an FNV-1a checksum over type and payload.
Checksums detect corruption, not adversarial modification. BWJ6 intentionally
rejects experimental CoWriter BWJ5 rather than guessing a migration.

Root validation checks framing, checksums, counts, ordering, transaction links,
payload lengths and source-coordinate bounds. Live source counts are checked
against document bytes. Search, formatting, clipboard and converted transports
exclude the trailer. Raw backup may retain it; converted exports do not reveal
retained deletions. Native Ctrl-A is normalized to the live source boundary.

Journal offsets are logical encoded offsets across the native gap. Transaction
positions are source ordinals. Raw caret offsets cannot be reused as ordinal
caches across prospective formatting: a new control token can reuse an old raw
offset for a different character. Permanent regression cases cover this failure.
Checksums are read/written bytewise because packet fields may be odd-aligned on
the 68000. Replay handles quoted literal native control bytes itself instead of
using the ROM's problematic reverse plain scanner for those bytes.

Replay reserves capacity for restored bytes and worst-case derived formatting
before deleting anything. Real RAM-pressure tests require rejected replay to
preserve the exact journal and source, and allow retry after pressure is freed.
Discarding an empty, rejected transaction restores an enlarged native saved
extent only when the original file had no recoverable tail and its complete
logical extent is unchanged. This snapshots the current file only; it never
uses global saved-length compaction. Already-full character input is rejected
before creating a journal.

Large replay inserts room once and moves the suffix once, then streams payloads;
it does not repeatedly shift the whole file for each 55-byte packet.

Replace All remains foreground idle work so ordinary firmware dispatch can
handle cancellation and transport/focus changes. It temporarily disables native
idle sleep, reasserts that policy after each edit/redraw, and restores the prior
policy on completion, cancellation or focus loss. AS3000 otherwise sleeps after
the first replacement and never supplies the next idle callback.

## Reproducible acceptance

Use disposable RAM/flash only. Run commands from the workspace root. In this
workspace the unrelated full optimizer configuration fails; verified builds use
object optimization with internal ordering disabled, with relocation fixups
still enabled:

```sh
make -C betawise/applets/BetaWriter PRODUCTION=1 OS3K_OPTIMIZE=objects OS3K_INTERNAL_ORDERS=0
make -C betawise/applets/BetaWriter AS3000=1 OS3K_OPTIMIZE=objects OS3K_INTERNAL_ORDERS=0
python3 betawise/tests/mame/asneo/check-writer.py --case history --font sans --no-build --output /tmp/bw-history
python3 betawise/tests/mame/asma3k/check-writer.py --no-build --output /tmp/bw-as3000
```

Run the Neo cases `history-pressure`, `history-search`, `history-manager`,
`history-memory`, `history-malformed`, `history-large`, `history-input`,
`history-recovery`, `history-settings`, and `history-bytes --font sans` with
separate output directories. `history-resume --session PATH` takes a completed
`history-pressure` session and checks retained-RAM restart, including redo.
`history-budget` takes a separate image built with `HISTORY_BUDGET=256`, passed
through `--image-dir PATH --no-build`; it verifies pre-mutation rejection.

The randomized driver needs `/usr/bin/python3` with GTK/GtkSourceView 4, plus
Pillow, the workspace MAME binary and existing ROM fixtures. Build its deliberately
separate, test-only image (never install it on a user's device):

```sh
make -C betawise/applets/BetaWriter PRODUCTION=1 HISTORY_TEST=1 BUILD_DIR=/tmp/bw-history-image OS3K_OPTIMIZE=objects OS3K_INTERNAL_ORDERS=0
python3 betawise/tests/mame/asneo/check-writer-history-fuzz.py --build /tmp/bw-history-image --count 250 --seed 20261203 --output /tmp/bw-fuzz-03
python3 betawise/tests/mame/asneo/check-writer-history-fuzz.py --build /tmp/bw-history-image --count 640 --seed 20261127 --carry-history --output /tmp/bw-fuzz-carry
python3 betawise/tests/mame/asneo/check-writer-history-fuzz.py --build /tmp/bw-history-image --specs betawise/tests/mame/asneo/writer-history-regressions.json --output /tmp/bw-fuzz-regressions
```

Repeat the fresh-history run with seeds 20261204, 20261205 and 20261206.
GtkSourceView independently supplies expected text/carets, including full undo,
redo, replacements and branches. Production Markdown remains enabled. The
random alphabet omits hyphens because smart-dash behavior intentionally differs
from GTK; native-key punctuation cases cover that transformation separately.
Every operation checks guest source/caret/gap state. Each case checks native
hardware cursor geometry; sampled cases additionally use the normal cursor-hide
API, three identical LCD RAM samples and exact reviewed terminal bitmaps.
`writer_history.py` independently validates every final journal and replays its
before/after payloads against the actual source, catching validly framed but
semantically wrong journals. Six curated regression specs remain permanent.

The normal native-key matrix additionally covers mixed font faces, forward and
reverse selections, source and clipboard bytes, large wrapped/multiline replay,
16-level retirement, low memory, malformed/incomplete trailers, cancellation,
file switching, settings, native recovery, USB callbacks and real ROM updater
protocol dispatch. AS3000 checks explicit 4x40 DDRAM/cursor and file/journal
state. No screenshots, vision models or inferred covered glyphs are test oracles.

Generated RAM/LCD samples, bitmaps, logs and protocol dumps are disposable
outputs. Preserve these procedures, fixtures and brief results rather than
archiving raw evidence by default. USB tests remain callback/protocol acceptance;
physical cables, actual desktop NEO Manager and power-button behavior still
require hardware release qualification.


## Qualification result (2026-12-03)

- Fresh-history seeds 20261203–20261206: 1,000 cases, 16,715 transitions,
  20 exact sampled LCD bitmaps. Carry-history seed 20261127: 640 cases,
  11,042 transitions and four sampled bitmaps. All guest and independent host
  source/caret/gap/journal replay assertions passed.
- Six retained counterexamples: 94 transitions and four sampled bitmaps passed.
  These include incorrect ordinal caching across prospective style changes and
  the earlier final-space redo/interior-insertion regressions. Final bookmark
  normalization changes also pass these six specs and a fresh 64-case
  carry-history smoke run (1,126 transitions, four sampled bitmaps).
- The native Neo matrix includes 384 checked checkpoints across both IDs,
  history and editing, files, limits, malformed input, replay pressure,
  recovery/restart, mixed fonts, pre-scroll, paste fallback and USB callbacks.
  AS3000 passes 25 explicit DDRAM/cursor/file/history checkpoints.
- Both private and A000 images package successfully for Neo and AS3000, with
  fixups enabled and the test driver absent from production symbols. Neo images
  are 49,980 bytes with 5,600 bytes static RAM; AS3000 images are 34,354 bytes
  with 5,732 bytes static RAM. Journal space grows with edits, up to 16 KiB per
  file, rather than allocating that budget eagerly.

Long-paragraph performance is not constant-time. In the 9,000-character Sans
Small case, ordinary warm typing callbacks measure about 114–136 ms (first
character 184 ms), backspace 260 ms, selection cut/paste about 2.3 seconds and
native End about 2.1 seconds. The native handler accounts for most cut/paste
and End time. A journal-specific full seek after native End initially added
another 2.1 seconds to the following Enter. Normalizing the owned caret/anchor
bookmark over the zero-width opaque trailer removes that extra reflow: the
complete Enter callback is now about 808 ms, including cold formatting and a
46 ms native edit. Its deterministic regression ceiling is 1,200 ms. This is
not a claim that the remaining long-paragraph latency has been eliminated.
