# Selected journal implementation and fixed-trailer experiment

2026-11-27, CoWriter BetaWise 0.2e, original retained Neo 3.15 / AlphaWord Plus,
frozen SDK. **Journal is selected.** Inline and hybrid remain research builds;
they are not interchangeable history formats. No user session was modified.

## Why the ROM is this size

Normal `-Os`, garbage-collected builds, without profiling, pressure-test entry
points or fuzz code:

| Build | Image bytes |
| --- | ---: |
| Plain editing companion, no history (`PLAIN=1`) | 3,754 |
| Markdown/typing assistance, no history | 15,960 |
| Plain editing with journal history | 17,452 |
| Markdown/typing assistance with journal history | 27,244 |

Thus Markdown, context/token scanning, style maintenance, smart punctuation and
lists add about 12.2 KiB over the plain no-history companion; journal capture,
transaction bookkeeping and replay add about 11.3 KiB to the full formatter.
These deltas overlap shared helpers and must not be added as independent modules.
Linked public SDK/utility function symbol sizes total 1,570 bytes in journal.
No font or dictionary is embedded in these images. Debug symbol tables are not
part of the packaged binary.

Largest journal function symbols: ProcessMessage 6,572 bytes (several helpers are
inlined into it), format_from 2,512, history_native 2,348, context 1,244,
h_apply_data 1,170, h_begin 1,082, h_apply_op 800, line_info 788. The companion has
become a formatter and persistent editing subsystem, rather than just a shortcut
translator. Diagnostic prefix capture also costs code: disabling live_observe in
an isolated, unshipped build reduced the image from 27,244 to 26,738 bytes. That
experiment does not remove all diagnostics and was not applied to release code.

## Hybrid design

`make -C betawise/applets/CoWriterBetaWise HISTORY=hybrid OS3K_FIXUPS=0`

The BWH1 prototype reserves **1,085 bytes** at EOF: sixteen 64-byte slots and the
61-byte root. Each occupied slot contains a transaction packet and an opaque pad;
unused slots are valid opaque packets, so native scanners can skip them in both
directions. Appending a transaction overwrites padding. Retirement shifts at most
the bounded metadata region and repads the freed slots. No metadata resize is
required after setup. Root count supplies the constant-time slot write cursor;
a first version that scanned padding was replaced by this simpler bookkeeping.

The source-body representation reuses the existing inline implementation:
inserted/deleted runs carry paired birth/death records, deletion hides retained
source, and undo/redo changes visibility. This is a low-complexity test of fixed
metadata allocation with inline retained deletions; it is not a new implementation
that removes insertion-run markers. Source and run-marker edits can still resize
the file. Static scratch is not document-sized and no heap is used.

The overall 16 KiB history budget and sixteen-level limit remain. The fixed
reservation itself is charged to the budget. Budgets smaller than the reservation
plus setup headroom are rejected; the old 512-byte-budget fixture is not a
supported hybrid configuration. All alternatives require disposable files when
switching formats; there is no format migration.

## Matched measurements

Guest milliseconds of complete companion callbacks; keyboard polling and the
subsequent outer AlphaWord redraw are excluded. Profile builds supply timings;
normal builds supply sizes. Each typing median excludes the first character and
has 79 samples per document size.

| Metric | Selected journal | Inline comparison | Hybrid, revised |
| --- | ---: | ---: | ---: |
| ROM bytes | 27,244 | 29,834 | 30,264 |
| Static RAM incl. GOT/diagnostics | 1,244 | 1,288 | 1,288 |
| First key, 6 / 18 KiB | 56.2 / 84.5 | 67.5 / 106.7 | 98.7 / 137.9 |
| Warm typing median / worst | 40.5 / 50.6 | 36.9 / 42.2 | 37.2 / 44.1 |
| Undo two backspaces | 59.9 | 59.9 | 65.2 |
| Redo two backspaces | 59.6 | 74.3 | 77.5 |
| Replace 6 KiB selection | 985.9 | 1842.9 | 1857.8 |
| Undo that replacement | 820.7 | 533.6 | 539.6 |
| Redo that replacement | 495.0 | 545.3 | 552.2 |

The fixed reservation adds 430 ROM bytes over inline in the revised build; no
extra static RAM remains after removing the padding scan. It adds 975 file bytes over inline
in the initial benchmark state. There are roughly fifty added lines of
conditional implementation around initialization, append, trim and slot offsets,
plus test validation. It retains the more complex inline run/scanner machinery
relative to journal.

## Allocation pressure and result

The original real-RAM-pressure `memory` fixture passed for the growing-trailer
implementations but failed for this hybrid: after retiring all transactions,
unused fixed slots still occupy 1,085 bytes. The edit is rejected with NO_SPACE.
Independent decoding confirmed the original source and persisted count were
unchanged, and all transactions had been retired. This is a meaningful functional
regression, not a full-memory acceptance pass. A separate expected-rejection case
checks rejection, release of the filler and subsequent editable undo/redo.

The fixed-trailer variant supplies no speed advantage over ordinary inline in
these workloads. Its large-undo advantage over journal is inherited from inline
retention; fixing metadata allocation did not improve it. **Do not promote the
hybrid. Keep journal selected**, with inline/hybrid retained for reproducible
research. A more elaborate variant without insertion-run markers would be a
separate design, not a demonstrated improvement of this experiment.

## Evidence and limits

Workspace `.research-work/markdown-betawise/hybrid-20261127/` contains source
snapshots, complete raw files, cursor/editor RAM, native LCD samples, exact BDF
comparisons, timing events, binaries and hashes. `comparison.json` contains final
measurements; `sizes.json` and the `size-hybrid-v2` image contain footprint data.
`acceptance.json` separates stages and the expected allocation failure.

The revised fuzzer's **completed 300-case prefix** passed 5,002 transitions,
including 300 resets (4,702 edit/undo/redo operations), and three exact screen
samples. Each operation checks text, caret, gap sentinels and persisted counts;
each final file independently checks paired inline identities and the complete
fixed-slot structure. The original 1,000-case target was deliberately stopped
once the candidate showed no speed benefit and the allocation regression; it is
not reported as a 1,000-case pass. The earlier padding-scan version has a separate
validated 200-case prefix. Both use the pinned GtkSourceView/fast-check corpus;
they are single-line ASCII runs with Markdown disabled.

Native-key suites additionally exercise Markdown/automatic edits, selection and
paste, branches, file switches, sixteen-level retirement, and native Find across
hidden records. Cursor hiding uses the normal firmware API with register/scratch
preservation and three identical LCD RAM samples. No screenshot/model inference
is an oracle. Journal remains an experimental implementation needing broader
native-mutation and allocation-failure qualification; selection of its design is
not a production-release claim.
