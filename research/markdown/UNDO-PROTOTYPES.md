# Same-file undo/redo prototypes

**Historical first-prototype measurements.** See [UNDO-OPTIMIZATION.md](UNDO-OPTIMIZATION.md)
for the optimized implementation and current timings.

2026-11-27, original Neo 3.15 / retained AlphaWord Plus. Implementation:
[CoWriter BetaWise](../../applets/CoWriterBetaWise/README.md).

Both alternatives work, including grouped typing, automatic edits, redo branches,
selection restoration and bounded history. The journal is smaller and generally
faster in these implementations. Inline history retains less duplicate text and
restores a large deletion faster. **Neither prototype is ready for ordinary use
on long files:** source-position accounting still scans text repeatedly. These
are measured implementations, not a claim that one storage design must always be
faster than the other.

## Build and controls

```sh
make -C applets/CoWriterBetaWise HISTORY=journal OS3K_FIXUPS=0
make -C applets/CoWriterBetaWise HISTORY=inline OS3K_FIXUPS=0
# Control build without undo:
make -C applets/CoWriterBetaWise HISTORY=none OS3K_FIXUPS=0
```

Images are `applets/CoWriterBetaWise/build/{journal,inline,none}/CoWriterBetaWise.OS3KApp`.
The alternatives deliberately have the same A101 ID and hidden applet name;
install one at a time. Use separate disposable files/sessions: journal and inline
history have different format signatures. A foreign history signature is rejected
instead of being interpreted as the other format. There is no migration yet.

Ctrl+Z undoes; Ctrl+Y or Ctrl+Shift+Z redoes. Native navigation bindings and font
selection remain unchanged. Consecutive typing or deletion groups while the caret
is contiguous and the gap between events is less than 1.5 seconds. Navigation,
selection replacement, Enter, paste and cut create transaction boundaries. Enter
and its generated list prefix share a transaction; punctuation substitutions share
the triggering typing transaction. Undo restores the caret/selection preceding
the transaction, so typing immediately after undoing replacement replaces that
restored selection. Move the caret first to append instead.

## Common state and record format

All durable state is in the edited file. No companion history file, malloc,
document snapshot in RAM or document-sized scratch buffer is used. Small global
flags describe only the currently executing callback; loss of them does not lose
the stored transaction history. The current file supplies its trailer, transaction
cursor, transaction IDs, grouping state and caret/selection bookmarks.

The verified native class table at 44C7E0 identifies BF as a variable-length
packet. Forward traversal at 42C27C reads its second byte as the total length;
reverse traversal at 42C3F0 reads the penultimate byte; rendering at 42A7BA skips
the packet. The experimental framing is:

```text
BF | total length | private type and payload | total length | BF
```

Packets are at most 64 bytes here; data chunks carry at most 56 source bytes.
Normal keyboard insertion of BF remains escaped as B0 BF B0. These packet
semantics are scoped to the qualified ROM, not a new public firmware extension
contract. Plain clipboard conversion is covered by the regression tests; raw
native files intentionally retain history and deleted content.

The 41-byte root packet stores a format signature, trailer length, applied
transaction ID, next ID, active group, last source caret, transaction count,
grouping kind and timestamp. A transaction packet is 37 bytes and holds its ID
and before/after caret and selection. Positions are source-character ordinals,
excluding formatting controls, native gap bytes, BF records and inserted 8F word
wraps. Markdown faces are regenerated after replay rather than logged as user
edits. This avoids making derived face controls authoritative undo state.

## Journal alternative

[History.inc](../../applets/CoWriterBetaWise/History.inc) contains the shared
transaction machinery and journal path. An operation header is 21 bytes and
records transaction ID, source position, removed count and inserted count.
Before/after source bytes follow in bounded opaque packets in the trailer.
Insertions therefore duplicate inserted text for redo; deletions retain their
removed source text. Native Delete and character handling perform ordinary
edits. Replay inserts source in 56-byte scanner chunks, rather than redrawing
once per restored character.

The hook clamps native End/Select All positions to the source/trailer boundary
before editing, so selection replacement cannot delete the journal. Packet
positions are relative to the trailer head; native gap movement, font reflow and
source growth cannot invalidate those relative offsets. The formatter skips
private records and places end-of-source face controls before the trailer.

This implementation has the simpler integration and reverse traversal. Its main
costs are copying before/after text and resolving source positions. A large undo
can need extra allocation because retained text is copied back into the source.
Restoration under arbitrarily tighter allocation limits still needs transactional
space reservation/recovery work; the allocator-pressure test releases its filler
before testing subsequent undo/redo.

## Inline alternative

[InlineHistory.inc](history-prototypes/InlineHistory.inc) adds 139 lines
to the shared machinery, plus revision-aware scanner handling. Each non-nested
run has an insertion ID, an optional deletion ID and paired BF boundaries. A run
is visible when its insertion has been applied and its deletion has not. Its
native hidden flag is derived from those IDs and the current transaction cursor.

Edits split runs at source-character boundaries. Inserted source extends an
adjacent run belonging to the same transaction. Deleting marks existing runs;
undo/redo changes visibility instead of copying retained payload into/out of the
trailer. New editing after undo removes abandoned inserted runs and clears
abandoned deletion IDs. Expiring history removes permanently deleted runs,
commits old insertion identities and coalesces adjacent committed runs.

Native refresh can remove redundant B1/B2 controls. The implementation therefore
locates runs using stable BF boundaries, not assumed fixed offsets of visibility
or font controls. Native hidden regions are set/clear bits, not nested scopes;
the runs never depend on nested hidden wrappers.

This costs more code and more scanner integration. In particular, the current
reverse source helper uses forward visible traversal; repeated backward context
searches can become quadratic. The inline edit path also refreshes layout
differently from the native journal edit path. The timing comparison includes
those concrete implementation choices, not just differences in storage.

## Reclamation and failure policy

Both retain up to 16 transactions with a default 16 KiB history budget. Before an
edit, redo is discarded and old applied history is retired as necessary. The
space check conservatively uses the greater of reported pool space and reusable
capacity in the current file, rather than adding potentially overlapping figures.
It includes a reserve for upcoming edits/metadata; journal Enter reserves space
for its bounded automatic prefix.

A request larger than the history budget is rejected before source mutation.
Rejected new transactions are removed. Both prototypes pass a 512-byte-budget
rejection test with the original selected text unchanged and no spurious undo.
This is not a proof of crash consistency or rollback under every possible partial
firmware I/O failure. Unsupported native forms/protection and mutations performed
outside these intercepted edit paths (for example another applet or a native
bulk-edit command) need additional qualification/history invalidation.

In the actual allocator-pressure test, a test-only entry point creates a reserved
disposable file through FileCreate. Remaining reported pool space was 228 bytes
for journal and 200 for inline. The next edit succeeded after retiring three and
nine transactions respectively and reusing space in the edited file allocation.
The filler was then deleted and the new edit was undone/redone successfully.

## Footprints

Normal builds, same frozen SDK, GNU baseline compiler/linker, allocator-test
entry points garbage-collected. RAM is the linker's actual `__os3k_ram_size`,
not `size`'s data total, which also includes flash header/fixup sections.

| Build | ROM bytes | Static RAM bytes | GOT bytes | Largest compiler frame |
| --- | ---: | ---: | ---: | ---: |
| No history | 12,448 | 960 | 304 | 260 |
| Journal | 19,448 | 1,168 | 464 | 292 |
| Inline | 20,774 | 1,196 | 492 | 300 |

History adds 208 bytes static RAM for journal and 236 for inline. Of these,
160/188 bytes are additional address-table entries, 40 are additional test
counters and eight are temporary transaction/error flags. Existing diagnostic
buffers remain included. Packet and payload scratch arrays are 64 and 56 bytes;
neither scales with document/history length. Compiler frames are per function,
not an aggregate bound on nested calls or firmware stack consumption. Stack
usage reports and symbol inventories are retained with the evidence.

## Guest timing and file storage

A deterministic 6 KiB source file of hard paragraphs, the same five typed
characters, two backspaces and a replacement of 6,003 source characters by `new`.
The instrumentation brackets the complete companion callback, including history
preparation and commit. Idle key delays and host emulator FPS are excluded.
These are single-run guest measurements, not hardware power measurements.

| Operation | No history | Journal | Inline |
| --- | ---: | ---: | ---: |
| Median character hook, five-character append | 30 ms | 1,525 ms | 4,497 ms |
| Two backspaces, total hooks | 65 ms | 3,101 ms | 11,533 ms |
| Replace 6,003 characters and type `new`, total hooks | 480 ms | 2,304 ms | 14,569 ms |
| Undo the large replacement | — | 10,306 ms | 5,298 ms |
| Redo the large replacement | — | 1,050 ms | 4,708 ms |

Empty-file `hello` typing had median character hooks of 48 ms journal and 66 ms
inline. Long-file typing needs optimization in both: journal source-count/caret
resolution repeatedly scans the file; inline adds run/visibility and reverse
context scans. Avoiding these scans with validated disposable position caches or
per-file count/bookmark metadata is the next performance step. This prototype
does not claim to preserve the earlier formatter's no-rescan append performance.

Whole encoded file sizes excluding the native gap (including all retained
history, formatting and wrap controls) illustrate the storage difference:

| State | Visible source bytes | Journal encoded bytes | Inline encoded bytes |
| --- | ---: | ---: | ---: |
| After initial five-character append | 6,005 | 6,218 | 6,119 |
| After large replacement | 3 | 6,989 | 6,274 |
| After undoing that replacement | 6,003 | 12,989 | 6,268 |

## Evidence and replay corpus

Each engine passes **116 checkpoints and 98 exact LCD comparisons**. Together
with the no-history benchmark: 235 checkpoints and 199 bitmap comparisons.
Assertions include complete independently decoded source, native cursor state,
selected font pointers, clipboard text, transaction retention, branch discard,
rejection without source mutation and actual allocator pressure. Captures use
three identical LCD RAM samples and native cursor hide/restore. No model vision
or screenshots are used as an oracle.

Workspace evidence: `.research-work/markdown-betawise/undo-prototypes/`, including
`comparison.json`, `acceptance.json`, `size-comparison.json`, raw records, source
and SDK snapshots, hashes, guest timing taps, exact references/comparisons and
stack reports. Tests use disposable flash/RAM; existing interactive sessions are
not modified. Test binaries retain two allocator helpers and a flash return loop;
normal footprint builds omit these helpers.

```sh
python3 betawise/tests/mame/asneo/check-cowriter.py --history journal --case undo --output /tmp/cw-journal-undo
python3 betawise/tests/mame/asneo/check-cowriter.py --history inline --case undo --output /tmp/cw-inline-undo
python3 betawise/tests/mame/asneo/check-cowriter.py --history inline --case pressure --history-budget 512 --output /tmp/cw-inline-pressure
python3 betawise/tests/mame/asneo/compare-cowriter-history.py .research-work/markdown-betawise/undo-prototypes
```

For broader realistic workloads, [Joseph Gentle's editing traces](https://github.com/josephg/editing-traces/blob/master/sequential_traces/README.md)
provide positional insert/delete patches, including a Markdown blog-writing
session and an ASCII paper-writing trace. They are not physical-key recordings;
keyboard actions and intended undo grouping cannot generally be reconstructed
from patches alone. The ASCII variants avoid Unicode/codepoint versus Neo-byte
index mismatches. These external traces have **not** been imported into the
acceptance suite above; the current suite uses explicit authored key sequences.

## Trying the prepared sessions

From the workspace root, for journal:

```sh
./mame/neodiag asneo \
  -rompath /tmp/cowriter-journal-20261127/roms \
  -nvram_directory /tmp/cowriter-journal-20261127/nvram \
  -cfg_directory /tmp/cowriter-journal-20261127/cfg \
  -window -skip_gameinfo
```

For inline, replace `cowriter-journal-20261127` with
`cowriter-inline-20261127` in all three paths. Answer Y then Enter on first boot.
Select a four-face font explicitly if desired; the companion never substitutes
one for System. The two sessions are separate and disposable.
