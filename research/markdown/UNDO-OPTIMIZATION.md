# Undo/redo optimization

The newer [local metadata/replay experiments](UNDO-LOCAL-EDITS.md) supersede
these performance figures and describe the current history format.

2026-11-27. This supersedes the performance measurements in
[the first prototype report](UNDO-PROTOTYPES.md). The same original Neo 3.15,
AlphaWord Plus and four-face Sans font are used. Undo/redo remains experimental;
the first-prototype compatibility and external-mutation limitations still apply.

The original delay was primarily repeated CPU work, not disk I/O. Reads already
used FileBindState, but caret/anchor/total resolution scanned from byte zero
several times per key. The inline implementation additionally walked all runs,
searched backwards using forward scans and reopened/reflowed the editor for
ordinary characters. Metadata helpers repeatedly rebound the same file, and
replay moved the journal tail once per small restored chunk.

## Changes

* Bind the file once for a read-only phase of a callback. Invalidate that borrowed
  view at callback entry and around every native edit, allocation, gap movement
  or reflow. This is a disposable 20-byte cache, not authoritative file state.
* Overwrite equal-sized metadata directly in bound RAM, respecting the gap and
  preserving the native sequential I/O cursor. File routines still resize and
  shift storage; native character handling still performs normal typing.
* Persist source count, raw/source caret pairing, active run, history usage and
  transaction offset in the edited file's root record. Do not recount the source
  or search all operation records on every sequential character.
* Extend an existing inline run using the native editor gap. A new EOF typing
  run only adds boundaries, rather than splitting/walking previous runs. Local
  EOF backspace retains its deleted glyph as a hidden run after native deletion.
* Traverse inline source backwards rather than restarting a forward source scan
  for every preceding character. When crossing a run boundary, inspect its
  insertion/deletion identity to skip inactive text.
* Avoid resolving a source position for an empty deletion payload. Capture small
  adjacent deletions from the actual caret instead of scanning from the start.
* Use native incremental editing for small journal replay. For large replay,
  size the encoded result, grow at EOF in bounded chunks, move the tail once and
  fill the hole through the binding. Reserved literal bytes are quoted correctly.
* Record the earliest affected source position in each transaction. Reformat its
  affected hard paragraph and following context, rather than restyling the whole
  document unconditionally. Avoid redundant reopen/reflow passes and restore the
  caret/selection once. Bulk/visibility changes use native redraw after positioning.

The two run boundaries are still stable BF packets; native normalization may
remove redundant style controls between them. Scratch packet/data arrays remain
at most 64 bytes. There is no malloc or document-sized RAM allocation.

## Matched 6 KiB benchmark

Complete companion-hook guest time, excluding host FPS and idle key delays.
Same input sequence as the first-prototype benchmark. Figures are rounded; these
are deterministic single-run measurements, not hardware power measurements.

| Operation | Journal before | Journal optimized | Inline before | Inline optimized |
| --- | ---: | ---: | ---: | ---: |
| Median character hook, five-character append | 1,525 ms | 45 ms | 4,497 ms | 43 ms |
| Two backspaces, total hooks | 3,101 ms | 100 ms | 11,533 ms | 282 ms |
| Undo those backspaces | 3,055 ms | 334 ms | 6,231 ms | 1,168 ms |
| Redo those backspaces | 3,074 ms | 578 ms | 5,649 ms | 648 ms |
| Replace 6,003 characters and type `new` | 2,304 ms | 1,222 ms | 14,569 ms | 3,333 ms |
| Undo that replacement | 10,306 ms | 1,226 ms | 5,298 ms | 964 ms |
| Redo that replacement | 1,050 ms | 734 ms | 4,708 ms | 1,107 ms |

The remaining inline bulk-replacement cost is visible here: replacing thousands
of characters is still slower than ordinary typing. Long hard-paragraph Markdown
changes can also require paragraph scans. These operations are not promised to
have the same latency as an ordinary appended character.

## Sustained typing and cold initialization

An additional test types 80 characters into both 6 KiB and 18 KiB documents,
including native word wrapping. It compares the complete source, screen bitmap,
cursor geometry and font pointers, and checks the persisted source count. Each
of the 79 warm character callbacks must remain below 150 ms, with median below
100 ms; these are assertions, not just report values.

| Method | Source size | Cold first character | Warm median | Warm maximum |
| --- | ---: | ---: | ---: | ---: |
| Journal | 6 KiB | 545 ms | 50 ms | 60 ms |
| Journal | 18 KiB | 1,534 ms | 50 ms | 60 ms |
| Inline | 6 KiB | 651 ms | 46 ms | 51 ms |
| Inline | 18 KiB | 1,833 ms | 46 ms | 51 ms |

Cold initialization must adopt/count an existing document and, for inline,
establish its original run. The test deliberately seeds text without a previous
history record, so it exposes that cost. Warm typing no longer grows with the
preceding document length in these tests. Cold setup and bulk operations remain
separate from that claim.

## File state and RAM

The root record grows from 41 to 61 bytes. Its additional five words store source
count, raw caret bookmark, active-run position, inline history usage and active
transaction offset. These belong to the edited file, survive file switches and
can be reconstructed by scanning when adopting a document. Native gap/reflow
changes are handled separately from source-character positions. The independent
host decoder checks the persisted count against the full actual source after
every checkpoint.

The callback-scoped borrowed view is discarded before the next message. Its
pointer is also invalidated after routines that can relocate storage; no bound
pointer is retained as a durable document reference.

Normal builds, same frozen SDK and baseline compiler/linker, allocator-test
entry points omitted:

| Build | ROM bytes | Static RAM bytes | GOT bytes | Largest compiler frame |
| --- | ---: | ---: | ---: | ---: |
| No history | 12,764 | 1,004 | 328 | 264 |
| Journal | 22,384 | 1,220 | 492 | 308 |
| Inline | 24,242 | 1,256 | 528 | 328 |

Static totals include existing diagnostics, SDK state and compiler address
tables. Versus the first prototypes, journal adds 52 bytes RAM and inline adds
60; this includes the borrowed-view cache and additional address entries. The
20-byte growth of the per-file root is file storage, not another static buffer.
Compiler frames are per function, not total nested/firmware stack consumption.

The history budget remains 16 KiB / 16 transactions, and reclamation is still
tested both with a 512-byte budget and actual firmware allocator pressure.
An edit that cannot retain its undo is rejected without changing the source.

## Regression evidence

The frozen optimized builds pass **134 checkpoints and 109 exact LCD comparisons
each**. Including the no-history baseline, that is **271 checkpoints and 221
exact LCD comparisons**. They are tested with grouped typing, selection replacement,
smart punctuation, lists, undo/redo branching, file switches, native navigation,
font preservation, 9 KiB paragraphs, literal reserved-byte replay, allocator
pressure, history retirement and rejected edits. The sustained typing test adds
explicit timing limits at two document sizes. All screen comparisons use source
font bitmaps and raw Neo LCD records; no vision/model oracle is used.

Evidence is under workspace `.research-work/markdown-betawise/undo-optimized/`.
`verified-*` directories are the complete frozen-code runs. Earlier numbered and
`final-*` directories retain intermediate experiments; do not mix their binaries
when comparing timings. SDK/font inputs are pinned to the earlier
`undo-prototypes/frozen-sdk/` snapshot. Raw RAM, source snapshots, binary hashes,
compiler stack reports and guest timing taps are retained. The summary is
`comparison.json`, produced by:

```sh
python3 betawise/tests/mame/asneo/compare-cowriter-history.py \
  .research-work/markdown-betawise/undo-optimized --prefix verified
```

## Running the optimized builds

The normal applets are in
`betawise/applets/CoWriterBetaWise/build/journal/CoWriterBetaWise.OS3KApp` and
`betawise/applets/CoWriterBetaWise/build/inline/CoWriterBetaWise.OS3KApp`.
Build with `HISTORY=journal` or `HISTORY=inline`; use one at a time.

The new count/bookmark fields change the history format. Older prototype history
files are not migrated; use the prepared fresh disposable sessions. Existing
interactive sessions have not been modified.

From the workspace root:

```sh
./mame/neodiag asneo \
  -rompath /tmp/cowriter-journal-fast-20261127/roms \
  -nvram_directory /tmp/cowriter-journal-fast-20261127/nvram \
  -cfg_directory /tmp/cowriter-journal-fast-20261127/cfg \
  -window -skip_gameinfo
```

For inline, replace `journal-fast` with `inline-fast` in all three paths.
Answer Y then Enter on first boot. The font choice remains native; select a
four-face BetaWise font explicitly for distinct emphasis. Ctrl+Z undoes;
Ctrl+Y or Ctrl+Shift+Z redoes. Navigation bindings are unchanged.


## Follow-up: native baseline and cold setup (2026-11-27)

The earlier `HISTORY=none` comparison still ran the Markdown companion. A new
`--companion-disabled --history none --case typing` run clears AlphaWord's cached
companion lookup, asserts it stays disabled, and asserts the companion event
counter does not change. The installed dormant image supplies test setup/storage.
All three checkpoints passed source, exact bitmap, and independent cursor checks.
Evidence: `.research-work/markdown-betawise/undo-optimized/native-disabled-typing-4`.

Guest time in milliseconds, 80 appended characters per file; warm excludes first:

| Mode | 6 KiB first / warm median / worst | 18 KiB first / warm median / worst |
| --- | --- | --- |
| Native, companion disabled | 20.57 / 24.30 / 29.47 | 20.55 / 24.28 / 29.47 |
| Markdown, no history | 341.39 / 33.21 / 38.40 | 963.57 / 33.12 / 38.40 |
| Journal | 544.76 / 49.52 / 59.68 | 1534.06 / 49.52 / 59.58 |
| Inline | 651.19 / 46.19 / 51.47 | 1832.96 / 46.19 / 51.37 |

Native timing uses passive taps around AlphaWord's native editor call, including
instruction fetch at its call/return boundaries. Companion timing surrounds its
callback. Neither measures the caller's subsequent redraw or keyboard polling;
these are processing timings, not complete key-to-screen latency. Native taps
account for 80 matched calls per file. Markdown-only evidence is
`no-history-typing-1`; history evidence is `verified-{journal,inline}-typing`.

“Cold history setup” was an imprecise label: the first key follows fixture seeding
through the native scanner, before the companion has adopted/formatted that file.
It includes initial Markdown context work and, for history variants, counting the
source and installing root/run metadata. The no-history first-key results show
that it is not purely journal allocation time.

Complete decoding and comparison of persisted source counts happen in host
Python after capture (`check-cowriter.py`), outside timed callbacks. The firmware
also has a bounded diagnostic prefix observation; that is distinct from the
host's whole-file count validation.

Code inspection, rather than a validated stage-by-stage profile, identifies
remaining replay work: repeated journal lookup, inline run traversal, source/raw
position conversion, formatting from the affected paragraph through EOF, and
native layout/caret restoration. Reserving journal capacity can reduce resizing,
but does not by itself remove these passes.
