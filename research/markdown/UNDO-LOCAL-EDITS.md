# Local metadata and replay experiments

The newer [viewport-local undo report](UNDO-VIEWPORT.md) supersedes these
measurements and describes the current inline format and reparsing policy.

2026-11-27. Follow-up to [UNDO-OPTIMIZATION.md](UNDO-OPTIMIZATION.md).
Evidence is under `.research-work/markdown-betawise/undo-local/` in the workspace.
Use the `ready-*` runs for final normal-build qualification and `profile-ready-*`
for instrumented stage timings. Intermediate experiments, including failures,
remain separate. No user session was changed.

## Implemented

* Context scans no longer build an Atom and update diagnostic glyph counters for
  each source character. A checked scalar decoder handles native controls;
  contiguous ASCII spans use direct bound RAM. A prefix with no visible backtick
  cannot contain a Markdown fence, so its common path does not classify every
  paragraph. Backtick-containing prefixes use the full fence-aware pass.
* Source counts, source-position conversion, native flag lookup and the bounded
  diagnostic prefix use specialized traversal. Gap boundaries, native wraps,
  literal-byte escaping, BF records and hidden regions remain explicit.
* Metadata inserted exactly at the existing gap consumes its free capacity.
  Editor caret/selection/viewport offsets are translated to retain their logical
  positions. Other insertions retain the existing file-API fallback. The gap is
  not shuttled to EOF for every journal append. This is a local gap-insertion
  prototype, not a reserved-capacity EOF journal.
* Transaction headers contain persisted previous/next relative links. The root
  bookmarks the applied transaction. Undo and redo use these links instead of
  repeatedly scanning the journal. Retirement of the journal prefix preserves
  relative distances; truncating redo is checked against the current end.
* Transactions record whether Markdown parsing is needed and whether effects can
  cross a paragraph. Cached plain paragraphs allow ordinary character edits to
  replay without parsing; potentially meaningful edits remain conservative.
  Delimiters/headings/list syntax need local parsing; line/fence changes, pastes
  and general selection deletions can require forward propagation.
* Journal replay avoids repositioning an already positioned caret. Local EOF
  character deletion uses native Backspace, retaining native incremental layout.
* Opening a file with a valid owned history root does not request a full restyle.
  Local lexical cache is rebuilt lazily. File-return tests independently assert
  that the parser's RAM diagnostic work count does not increase.

All reads above use bound RAM. File APIs still allocate, resize and shift for
fallback insertions, deletions and bulk replay; these are RAM-backed firmware
file operations, not disk reads. There is no malloc or document-sized scratch.

## Visibility / style experiment

A fixed six-byte visibility prefix per inline run was tested and rejected:
native editing removes redundant B1/B2 controls, so the proposed fixed slots did
not survive ordinary typing. `inline-undo-2` preserves the failure and raw file.
The final implementation retains the established visibility representation and
reparses only where required. It does not assign an unverified meaning to 0x10.
Hidden text is skipped by the formatter; exact byte-level style inversion has
not been introduced. Native visibility changes still require layout/caret work.

## Profiling

`PROFILE=1` enables volatile stage stores, observed by passive MAME RAM write
taps. Normal builds omit the stores and stage variable. No profiling syscall or
network/model inference is used. Stages: 10 root lookup, 11 source count, 12 root
insertion, 13 initialization done; 20/21 context start/end; 30 transaction lookup,
31 replay, 32 inline visibility, 33 formatting, 34 caret/selection restoration,
35 refresh, 36 done; 40/41 companion focus processing. Timings are guest time.
The legacy shift_bytes counter remains a requested-shift estimate; gap-local
inserts can now avoid the movement it estimates. It is not an actual byte-copy
count. Stages inside formatting are nested, so adjacent events are not automatically
exclusive costs. Complete key timings remain the separate hook entry/exit taps.

Initial stage measurements showed journal lookup around 1–2 ms, but small replay
around 298 ms. Avoiding unnecessary positioning and using native Backspace cut
small replay to about 48 ms. Inline small replay spends about 41–43 ms in
visibility traversal and about 140–156 ms restoring caret/layout, even after
skipping formatting. This identifies the next remaining inline bottleneck.
Root creation itself is about 0.7 ms; initial source counting and Markdown context
are the length-dependent work. The first-setup label must not conflate these.

## Compatibility and limits

History signatures are now BWJ5 / BWI5. Prior experimental histories are rejected;
use a fresh disposable session. The root remains 61 bytes. Transaction headers
add 12 bytes (parse flags and relative links), at most 192 bytes across sixteen
transactions. Undo grouping, bounded history and reclamation remain enabled.
The earlier limitations around foreign bulk mutations, forms/protected regions
and partial firmware-write failures still apply. A valid owned root assumes its
source/formatting have been maintained through this companion; external changes
without notifying it are not qualified.

The current pass deliberately keeps a conservative full forward reparse for
large replacement and fence/line changes. Large undo and inline cursor/layout
work remain slower than ordinary typing. A reserved EOF metadata arena and a
native layout checkpoint/index remain separate possible follow-ups.


## Measured results

Same Neo 3.15, AlphaWord Plus, frozen SDK and reviewed Sans glyph references as
before. Milliseconds of emulated guest processing; hook measurements exclude
AlphaWord's subsequent outer redraw and keyboard polling. Warm typing excludes
its first character and contains 79 samples in each document.

| Mode | 6 KiB first / warm median / worst | 18 KiB first / warm median / worst |
| --- | --- | --- |
| Native companion disabled (prior matched baseline) | 20.57 / 24.30 / 29.47 | 20.55 / 24.28 / 29.47 |
| Markdown, no undo | 44.43 / 28.05 / 33.23 | 83.26 / 28.04 / 33.23 |
| Journal | 81.22 / 40.39 / 50.45 | 159.84 / 40.37 / 50.45 |
| Inline | 144.15 / 36.81 / 42.00 | 329.93 / 36.82 / 41.90 |

The matched previous first-key measurements were 341/964 ms without history,
545/1534 ms for journal, and 651/1833 ms for inline. In final journal profiling,
initial source count is 20.25/60.55 ms, context is 19.46/58.36 ms, and root record
insertion is 0.68 ms in either size. These are separate, measured stages.

| 6 KiB operation, complete callbacks for key sequence | Previous journal / inline | Current journal / inline |
| --- | --- | --- |
| Undo two backspaces | 334 / 1168 | 58 / 227 |
| Redo those backspaces | 578 / 648 | 58 / 212 |
| Undo replacement of whole file | 1226 / 964 | 1004 / 808 |
| Redo replacement of whole file | 734 / 1107 | 495 / 685 |

Current non-profile normal build footprints (test-only pressure functions omitted):

| Mode | ROM | Static RAM, including diagnostics/GOT | Largest compiler frame |
| --- | ---: | ---: | ---: |
| No history | 15478 | 1000 | 264 |
| Journal | 26176 | 1228 | 324 |
| Inline | 27876 | 1260 | 340 |

Compiler frame sizes are not a whole-call-chain stack bound. Stage profiling is
compiled out of these builds. Normal acceptance images retain test-only pressure
entry points, so their ROM hashes/sizes differ from the normal footprint images.

## Disposable interactive sessions

Prepared separately from acceptance captures, with fresh flash/RAM:

```sh
./mame/neodiag asneo \
  -rompath /tmp/cowriter-journal-local-20261127/roms \
  -nvram_directory /tmp/cowriter-journal-local-20261127/nvram \
  -cfg_directory /tmp/cowriter-journal-local-20261127/cfg \
  -window -skip_gameinfo
```

Replace `journal-local` with `inline-local` for the inline prototype. Answer Y,
then Enter on first boot. Ctrl+Z undoes; Ctrl+Y or Ctrl+Shift+Z redoes. Select a
four-face font through the native font dialog to see distinct emphasis.


## Final qualification

Both final normal acceptance images passed 140 checkpoints and 115 exact LCD
bitmap comparisons each. The no-history typing baseline passed 3 more of each:
**283 checkpoints and 233 exact bitmap comparisons** in total. Each backend uses
one identical standard-budget image across its cases; 512-byte rejection/budget
variants intentionally differ. Source hashes were checked across every final run.
The fresh interactive sessions contain these same tested standard-budget images.

Coverage includes grouped undo/redo, branches, selection replacement, smart
punctuation, automatic lists, native navigation/copy/paste, literal reserved bytes,
font preservation, soft wraps, a 9000-byte paragraph, 6/18 KiB typing, reopening
owned files without parsing, sixteen-level eviction, actual firmware RAM-pressure
reclamation, rejection without mutation, and adoption inside an existing fenced
block. Each checkpoint independently decodes the captured source on the host and
checks the persisted count. Cursor/controller assertions precede native cursor
hiding; three identical controller RAM samples support each bitmap assertion.
No model inference or screenshot interpretation is used for acceptance.

Machine-readable summaries: `comparison.json`, `acceptance.json`,
`size-comparison.json`, and `final-source-hashes.json` in the evidence directory.
Additional instrumented runs qualify the stage measurements separately.
