# BetaWriter Markdown and editing port acceptance

Historical initial acceptance; typing reflow is superseded by
[pre-insertion formatting](BETAWRITER-INCREMENTAL-FORMATTING.md). Build hashes
and timings below identify the initial implementation.

2026-11-30. Implements the Markdown/editing-transformation portion of
[milestone 4](WRITER-REPLACEMENT-PLAN.md). Current-document Find remains
outstanding. Journal undo/redo belongs to milestone 5.

Source: [EditorFeatures.c](../../applets/BetaWriter/EditorFeatures.c),
[Markdown.inc](../../applets/BetaWriter/Markdown.inc),
[Editing.inc](../../applets/BetaWriter/Editing.inc) and
[NativeEdits.inc](../../applets/BetaWriter/NativeEdits.inc).
The streaming lexer and transformations are ported from the retained CoWriter
reference. BetaWriter supplies its own editor pointer and native event flow;
there is no CoWriter applet/protocol dependency, AlphaWord A5 lookup, private
layout address, exception-vector patch or A-line interception.

## Behavior

- Visible asterisk/underscore emphasis, bold/italic combinations, headings and
  block quotes. Source markers remain visible. Native B1/B2 face controls are
  derived metadata, not substituted document characters or hidden regions.
- Backtick spans/fences and escapes suppress applicable transformations.
  Editing an opening fence restyles following paragraphs. This is the retained
  streaming Markdown subset, not a claim of complete CommonMark conformance.
- Bullet and numbered-list continuation, indentation preservation, number-width
  changes and exit from an empty item.
- Smart quotation marks/apostrophes, leading elisions/years, en/em dashes and
  numeric ranges, with literal code and recognized URL/email exclusions.
  These transformations default on. Feature-preference UI and configurable
  bindings are deferred; the old companion toggle bindings are not copied over
  BetaWriter's document-delete shortcut.
- Native selections are replaced by ordinary characters, Enter and Tab. Native
  copy/cut/paste retain source and supported formatting. Clipboard source is
  asserted separately from its raw native formatting tokens.
- Source bookmarks preserve interior caret, selection and viewport across
  restyling/reflow. At EOF without selection, a single public
  `TextEditorSetFonts(..., NULL, NULL, NULL, NULL, true)` reconciles changed face
  widths while preserving the user's four selected faces. Interior/selection
  paths retain the public refresh-and-seek restoration. No private layout helper
  is used. The seek requests drawing so hardware and descriptor carets agree.
- Save, workspace activation, clear/recovery and native font refresh invalidate
  lexical/buffer caches. Derived metadata growth refuses an allocator call
  without conservative headroom if existing capacity is insufficient.
- Styles remain native file controls; no journal/undo packets are emitted.
  Existing unsupported-document and external-write policies remain in force.

## Final builds

Both identities package through the normal optimizer, without compiler warnings.
Image size is **24,686 bytes**, static RAM **3,628 bytes**.

| Identity | SHA-256 |
| --- | --- |
| A000 | `6e65a0067c5e55003adac02312ab45b603ac57464154f2fa880b63e84013bc2b` |
| FF60 | `296096d98494e4e1c4f80b24431942d229d63f5868fb5bbe1ef1c6496f34dd25` |

The final 21 cases below retain byte-identical copies of the corresponding
build, its ELF, raw LCD/file records, expected bitmaps and input hashes.
Evidence root: `/tmp/betawriter-markdown-accepted/`.

| Case | A000 checkpoints | FF60 checkpoints |
| --- | ---: | ---: |
| Existing foundation/files/memory/protection/viewport | 61 | 18 (foundation) |
| Existing USB/settings/Manager | 35 | 35 |
| Markdown, including styled selection across workspace switches | 10 | 10 |
| Selection replacement/clipboard, including Enter and Tab | 12 | — |
| List continuation | 9 | — |
| Smart punctuation | 15 | — |
| Fence edits, escapes, reserved literal byte, styled recovery | 8 | — |
| 6 KB prefix / 9 KB paragraph | 4 | — |
| Styled USB Send / System-updater round trip | 27 | — |

**244 checkpoints pass**, with independent source/style/caret checks and exact
screen/region comparisons. Final binary identities and totals are checked in
`qualification-summary.json` under the evidence root.

New typography tests select the already characterized **BetaWise Sans Small**
four-face font (13 pixels). Explicit face spans and reviewed BDF glyph data
form independent complete 264x65 references. Raw native style flags are checked
per source character in addition to pixels. Terminal tests retain the verified
6x8 profile and canonical exact glyph decoder. There is no fallback from unknown
glyphs to model vision or guessed text. An initial terminal smart-punctuation
run failed exact glyph decoding; this port does not claim terminal-profile
qualification for those extended glyphs. Sans punctuation pixels pass exactly.

Source bytes, gap bounds, selection, caret and hardware cursor geometry are
asserted independently. The normal cursor-hide API and three identical RAM
samples precede exact bitmap comparison. Native clipboard controls are decoded
for the clipboard-source assertion; raw clipboard bytes remain retained.
Expected trailing whitespace remains in bitmap/source assertions even though
canonical text decoding trims it. Public-call fixtures preserve CPU/scratch
state and use disposable RAM/flash only.

## Performance evidence and remaining limit

The final simple ASCII foundation workload records median character callback
**14.43 ms**, maximum **15.46 ms** in emulated time, with **844 bytes observed
callback stack use**. These measurements are workload observations, not bounds
for all ROM calls or reentrant paths.

The large-file case independently asserts that an ordinary append after
formatting does not increase the formatter's parsed-character counter. Its
append callbacks are 22.61 ms after the 6 KB paragraph prefix and 49.05 ms in
the 9 KB paragraph. Formatting after the 6 KB prefix peaks at 197.29 ms.
Changing Markdown in the **unbroken 9,000-byte paragraph still peaks at
2,493.76 ms**. An initial public refresh-plus-seek implementation peaked at
5,107.55 ms; eliminating redundant EOF reflows roughly halves that stress cost.

A later [paired AlphaWord comparison](BETAWRITER-LAYOUT-COMPARISON.md) measures
these same public calls at effectively identical cost in both applets.

Large-paragraph restyling latency remains a release/performance issue. The port
keeps the public API and native engine rather than concealing that cost behind
a private ROM call. Ordinary append, rendering correctness and large-source
preservation are demonstrated; fast worst-case formatting is not claimed.

## Reproduction and limits

From the workspace root, build once, then use fresh output directories:

```sh
make -C betawise/applets/BetaWriter PRODUCTION=1
make -C betawise/applets/BetaWriter
python3 betawise/tests/mame/asneo/check-writer.py --case markdown --font sans --output /tmp/betawriter-md-new
python3 betawise/tests/mame/asneo/check-writer.py --no-build --case editing --font sans --output /tmp/betawriter-edit-new
python3 betawise/tests/mame/asneo/check-writer.py --no-build --case lists --font sans --output /tmp/betawriter-lists-new
python3 betawise/tests/mame/asneo/check-writer.py --no-build --case punctuation --font sans --output /tmp/betawriter-punct-new
python3 betawise/tests/mame/asneo/check-writer.py --no-build --case markdown-edges --font sans --output /tmp/betawriter-edges-new
python3 betawise/tests/mame/asneo/check-writer.py --no-build --case markdown-large --font sans --output /tmp/betawriter-large-new
python3 betawise/tests/mame/asneo/check-writer.py --no-build --case usb --styled --output /tmp/betawriter-styled-send-new
python3 betawise/tests/mame/asneo/check-writer.py --no-build --case manager --styled --output /tmp/betawriter-styled-manager-new
```

`--private` selects FF60 beside original AlphaWord. Transfer tests qualify native
callbacks and the real ROM System/updater protocol, not desktop Manager,
USB packet/controller or physical-device interoperability. The
[transfer acceptance boundary](BETAWRITER-TRANSFERS.md) still applies.

Storage exhaustion invalidated an intermediate build/regression batch; its
empty logs are not counted. Earlier disposable evidence was losslessly gzipped
and hash-verified under workspace
`.research-work/betawriter-compressed-20261130/moves.json`, preserving original
paths and SHA-256 values. The final acceptance root remains uncompressed.

Current-document Find, the owned OS-small-font dialogs/font picker, feature
preferences, shortcut/layout configuration and journal undo/redo remain work
for subsequent iterations. No shared SDK, CoWriter reference or optimizer
source changes are part of this port.
