# Viewport-local undo and faster Markdown

**The original 0.2a build below has a gap-exhaustion corruption bug. Use the
[0.2b gap-sentinel fix](BACKSPACE-GAP-FIX.md) and its fresh MAME sessions.**

2026-11-27. This supersedes the timings and formatting policy in
[UNDO-LOCAL-EDITS.md](UNDO-LOCAL-EDITS.md). Evidence lives in workspace
`.research-work/markdown-betawise/undo-viewport/`. Final normal acceptance uses
`release-*`; stage profiling uses `profile-release-*`. Earlier experiments and
failures are retained separately. No saved user session was changed.

## Why restoration was expensive

`TextEditorSetScanPosition` performs full editable layout even when its drawing
argument is false; initializing its scan from the viewport would not avoid that.
The previous inline replay also explicitly reset the viewport and caret to byte
zero, discarding valid native wrap/viewport state. Its measured caret restoration
was 140–156 ms for the 6 KiB small-backspace benchmark.

The verified Neo 3.15 private helper at 0x42B5D0, argument zero, starts incremental
layout at the retained viewport. This mechanism was already investigated in the
[Bible reader layout research](../bible-reader/native-layout-disassembly.md).
The new path preserves that viewport and updates the live descriptor's caret via
incremental layout. The helper's entry signature is checked before calling it.
This remains a Neo 3.15-specific prototype, not a portable SDK addition.

Layout is local when text before the viewport is unchanged, the target is in or
after that viewport, and selection restoration does not require the general
path. Metadata insertion/deletion translates viewport/caret/anchor offsets.
Visibility changes before the viewport, formatting that starts before it, and
general selection restoration keep the established full-layout fallback.
Incremental native layout propagates until wrap boundaries stabilize; it is not
a promise that every edit affects exactly one line. Painting remains native
visible-viewport drawing. No pixels are patched or removed for validation.

## Formatting policy and engine

Undo and redo now **reapply Markdown formatting on every transaction**. There is
no plain-paragraph exemption. Parsing starts at the affected paragraph; line,
fence and conservative bulk changes can propagate forward. When the viewport
prefix is stable, formatting can retain raw marks and perform incremental layout
instead of reopening/reconciling and seeking from file start. Other cases keep
the source-ordinal mark restoration and native fallback.

The formatter batches ordinary letter/digit/space spans whose actual native face
already equals the desired face. These spans cannot change delimiter/escape/fence
state, so they bypass per-character Atom construction, token normalization and
counter writes. Delimiters, escapes, quotes, controls and nonmatching faces use
the full existing parser. Context/count/flag traversal uses checked scalar
control decoding and pointer-based ASCII spans in bound RAM.

On first history adoption, validating/counting a pure ASCII file with no backtick
also establishes that its inherited fence/native-face state is zero. A callback-
scoped hint shares that result with context lookup; inserting a backtick or doing
a non-simple edit invalidates it. It is not authoritative per-file state and is
reset for a new key callback. This eliminates the duplicate initial context walk
in the benchmark. Encoded and fenced documents retain the general fallback.

Initial setup still includes one length-dependent source validation/count pass,
native key handling, and small transaction/bookkeeping work. The journal root
record itself takes about 0.7 ms, not tens or hundreds of milliseconds. Warm
owned-file opening avoids a full restyle; its tests assert no parsed characters.

Reads use bound RAM. Firmware file APIs still resize/shift storage where needed;
there is no buffered file-read loop, malloc, or document-sized scratch buffer.

## Inline record improvement

Visible-run reverse traversal formerly searched the entire run body to recover
its birth/death IDs from the opening packet. Inline end packets now duplicate
those eight ID bytes. A visible end can be crossed immediately. An inactive run
still skips back to its opening boundary. Deletion, retirement, branching and
coalescence maintain the paired identities. The extra cost is eight file bytes
per run, charged to the history budget. The temporary run-boundary cache tested
along the way was removed.

Opening a run now inserts its packet and prefix in one operation, avoiding two
copies of the original text during first adoption. Bounds/count/visibility work
also skips contiguous ASCII spans rather than inspecting each glyph through the
full control-classification loop. Existing local gap-capacity insertion remains.

The inline signature is now **BWI6**; BWI5 histories are rejected. Journal remains
BWJ5. Use the prepared fresh sessions for comparison. Deleted text remains hidden
in the edited file; exact inverse style-token journaling was not introduced.

## Compiler alignment qualification

A changed stack layout exposed a compiler-generated odd-address word store when
initializing a three-byte token buffer. Packed ID copying could likewise become
an unaligned long store. Token byte buffers now have explicit two-byte alignment, and
packed node payloads use volatile byte writes. The failures and raw exception
state remain under `paired-inline-undo-1` and `paired-inline-undo-2`; the corrected
implementation passed the same grouped/styled undo test before final acceptance.

## Measurements

Same Neo 3.15, AlphaWord Plus, frozen SDK and verified Sans glyph profile as the
previous experiment. Guest milliseconds of complete companion callbacks;
keyboard polling and AlphaWord's subsequent outer redraw are excluded. Warm
medians exclude the first key (79 samples in each document).

| First key | Previous | Current |
| --- | ---: | ---: |
| Markdown only, 6 / 18 KiB | 44 / 83 | 39 / 68 |
| Journal, 6 / 18 KiB | 81 / 160 | 56 / 84 |
| Inline, 6 / 18 KiB | 144 / 330 | 67 / 107 |

Warm typing remains about 40 ms median for journal and 37 ms for inline in either
size; Markdown without history is about 28 ms, versus the prior matched native
companion-disabled baseline of 24 ms. In first-key stage profiling the single
source validation/count pass costs 14.55 / 43.44 ms, root insertion 0.7 ms,
native key handling approximately 21 ms journal / 25 ms inline, and the inherited
context lookup is effectively zero after sharing the initial scan. There is no
second document walk in that ASCII-adoption case. Initial inline wrapping still
has one prefix insertion/copy; that cost is not disguised as journal allocation.

| 6 KiB operation | Previous journal / inline | Current journal / inline |
| --- | ---: | ---: |
| Undo two backspaces | 58 / 227 | 60 / 60 |
| Redo those backspaces | 58 / 212 | 60 / 74 |
| Undo whole-file replacement | 1004 / 808 | 820 / 533 |
| Redo whole-file replacement | 495 / 685 | 495 / 545 |

Current values include reparsing on every undo/redo. The old small-plain-edit
values excluded parsing. Larger replacements retain the conservative native
layout/selection fallback and are not claimed to have constant-time undo.

Normal build footprints, without test-only pressure entry points or profiling:

| Mode | ROM | Static RAM including GOT/diagnostics | Largest compiler frame |
| --- | ---: | ---: | ---: |
| No history | 15940 | 1008 | 256 |
| Journal | 27084 | 1244 | 320 |
| Inline | 29566 | 1288 | 328 |

Relative to the immediately previous prototype this is +908 ROM / +16 static
bytes for journal, and +1690 ROM / +28 static bytes for inline. Frame sizes are
individual compiler frames, not a bound on a complete native/app call chain.

The final 6 KiB inline small-undo profile separates the remaining work:
transaction lookup 1.3 ms, visibility updates 18.1 ms, formatting 8.9 ms,
caret/layout restoration **1.7 ms**, native drawing about 20.1 ms, plus small
root/bookkeeping and key-notification work. Redo also needs a 14.6 ms inherited
context scan in that case. These stages are nested around some native calls;
wall-clock waits and subsequent callbacks must not be attributed to a stage.

## Disposable MAME sessions

From the workspace root:

```sh
./mame/neodiag asneo \
  -rompath /tmp/cowriter-inline-viewport-final-20261127/roms \
  -nvram_directory /tmp/cowriter-inline-viewport-final-20261127/nvram \
  -cfg_directory /tmp/cowriter-inline-viewport-final-20261127/cfg \
  -window -skip_gameinfo
```

Replace `inline-viewport-final` with `journal-viewport-final` for journal history.
Answer Y, then Enter on first boot; select a four-face font through the native
font dialog for distinct emphasis. Ctrl+Z undoes; Ctrl+Y or Ctrl+Shift+Z redoes.
These sessions are separate from prior interactive sessions and acceptance data.

## Final qualification

The final builds passed **313 checkpoints and 261 exact LCD bitmap comparisons**:
155 checkpoints / 129 bitmaps per history backend, plus the three-checkpoint
no-history typing baseline. Each backend uses one identical standard-budget image
across its cases; 512-byte rejection/budget variants intentionally differ. Applet
source hashes were checked across every final normal run. Prepared interactive
images match those standard-budget acceptance images.

Coverage includes independent viewport source-anchor assertions before and after
plain/styled undo and redo, grouped edits, branches, copied/pasted text, literal
reserved bytes, smart punctuation, lists, native navigation, selected fonts,
soft wraps, a 9000-byte paragraph, 6/18 KiB typing, warm file returns, sixteen-level
eviction, real firmware RAM pressure, and rejection without source mutation.
A further viewport-edge case copies 120 wrapped characters, pastes them at EOF,
undoes and redoes; exact text, cursor geometry and expected viewport anchors
5992 / 6044 prove correct scrolling when redo grows beyond the old viewport.

Every checkpoint independently decodes the entire captured file and checks its
persisted source count on the host. Cursor/controller assertions precede native
cursor hiding; three identical controller RAM records support each bitmap
assertion. No screenshot interpretation or model inference is used. Profile
builds qualify the measured stages separately. Evidence summaries are
`comparison.json`, `acceptance.json`, `size-comparison.json` and
`release-source-hashes.json` in the evidence directory.

## 0.2d refresh: Clear File and implementation choice

Current measurements and deterministic evidence are in workspace
`.research-work/markdown-betawise/history-stats-0.2d-20261127/comparison.json`.
Normal images use the frozen SDK and exclude test/profile entry points; timing
runs include profiling and measure complete companion callbacks in guest ms,
excluding keyboard polling and subsequent outer AlphaWord redraw.

| Metric | Journal | Inline |
| --- | ---: | ---: |
| Normal ROM/image bytes | 27,178 | 29,778 |
| Static RAM incl. GOT/diagnostics | 1,244 | 1,288 |
| First character, 6 / 18 KiB (ms) | 56.2 / 84.5 | 67.5 / 106.7 |
| Warm typing median / worst (ms) | 40.5 / 50.6 | 36.9 / 42.2 |
| Undo two backspaces (ms) | 59.9 | 59.9 |
| Redo two backspaces (ms) | 59.6 | 74.3 |
| Replace 6 KiB selection (ms) | 985.9 | 1842.9 |
| Undo that replacement (ms) | 820.7 | 533.6 |
| Redo that replacement (ms) | 495.0 | 545.3 |

Each warm typing measurement has 79 samples at each document size. These are
matched scripted workloads, not whole UI latency guarantees. The four refreshed
typing/bench suites passed 24 checkpoints and 22 exact bitmap comparisons.

The journal is a **growing same-file trailer**, not a fixed reservation or a
hybrid: operation records and both before/after source bytes are stored at EOF.
Deleted source is removed from the live body; insertions are duplicated for redo.
Inline retains deleted runs at their original positions and hides them; its
trailer primarily holds transaction metadata. Both have sixteen-transaction /
16 KiB history budgets and reclaim old history under editing pressure. Stored
history consumes file RAM in addition to the static allocations above.

### Native Clear File policy and qualification

Clear File remains a native command, outside companion undo transactions. For
an unnamed workspace, confirmation empties the active logical text and journal;
Ctrl+Z does not undo the clear. Native Option+Command+R recovery, before typing
new text, restores both source and history in the qualified tests. Existing
undo/redo then works. Clearing and typing new text starts fresh history.

`--case clear-recovery` passed eleven checkpoints per backend, with exact LCD
comparisons at each checkpoint, including cancellation, recovery after Ctrl+Z,
recovered undo/redo and isolation of new history. Source/history packet comparison
after recovery also passed. Inline derived face controls can be normalized by
reopening, so byte-for-byte equality of those controls is not required. Evidence:
`.research-work/markdown-betawise/clear-file-20261127/acceptance.json`.

The vendor Neo User's Guide (Maintaining your files, pp. 54–58) distinguishes
clearing unnamed text from Clear File on a named file in a workspace: the latter
closes the named file rather than emptying it. Named-file close/reopen behavior
was not newly qualified by this test. Native recovery is conditional on not
deleting the file or entering new text; it is not a persistent extra undo level.

Recommendation: retain native Clear File/recovery semantics; use selection Delete
for an ordinary undoable erase within the history budget. Do not retain a second
cleared-document copy in the new empty file.

### Choice

Prefer **journal as the default architecture** (it is already the build default):
smaller code, slightly less static RAM, simpler metadata/scanner integration,
faster initial adoption and bulk replacement. Inline's warm typing advantage is
about 3.6 ms here; its stronger advantages are less duplicated file data and faster
large restoration. Keep inline as a comparison until the choice is finalized.

This is enough evidence to select a direction, not to declare a production-final
release. In particular, replay under genuinely exhausted RAM still needs
transactional failure qualification: the prior pressure fixture frees its filler
before undo/redo. Other native mutation paths, such as spell-check replacements,
need an audit, and the random corpus remains single-line ASCII with Markdown off.
