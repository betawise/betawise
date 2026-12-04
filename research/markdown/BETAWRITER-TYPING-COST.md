# BetaWriter typing cost and remaining native layout

The pending range-preview work below is now implemented; see
[edit preview and viewport profile](BETAWRITER-EDIT-PREVIEW.md). Timings and
hashes below identify the earlier build.

2026-11-30. Follow-up to [pre-insertion formatting](BETAWRITER-INCREMENTAL-FORMATTING.md).
The 363 ms formatting-sensitive append was not the cost of plain AlphaWord typing.

## Where the time went

The previous 9 KB, single-paragraph first-delimiter callback cost 363.34 ms.
Passive timing splits the formatter into setup, lexer, metadata/viewport commit,
native character handler and final bookkeeping. Approximately 250 ms of that
callback was outside those stages: a reverse per-glyph paragraph-start search
following End. The parser cost about 40 ms, the viewport flag scan about 21 ms,
and native insertion about 55 ms (subsequent native insertions about 48 ms).
The paragraph-start figure is the callback residual plus source-path inspection;
the remaining stages have explicit timestamp records.

The app now:

- Reuses the known EOF paragraph boundary after native navigation. A checked
  reverse ASCII span path replaces per-glyph traversal when it must find a boundary.
- Saves an EOF lexer checkpoint, including delimiter/escape/code state, native
  flags, line classification and URL/email exclusion state. A delimiter append
  replays only the short suffix whose lookahead can change. Ordinary appends
  advance the checkpoint without reparsing. Line-prefix classification changes
  invalidate reuse. Reset, external writes and local source replacements invalidate
  the relevant cache; failure repair reparses the actual source.
- Reconstructs checkpoint positions with reverse source traversal, including
  surrounding zero-width controls, rather than trusting raw offsets across native
  wrapping. The state uses fixed storage rather than a document-sized side buffer.
- Keeps the native viewport flags when all metadata changes are after the viewport.
- Caches URL/email exclusion state so a following Space does not search the entire
  preceding unbroken Markdown word again.
- Prepares generated list-prefix characters before their real native insertions.
  Nearby punctuation/list replacement staging uses native cursor movement rather
  than our explicit SetScanPosition calls. Native navigation can still request
  full layout internally; this is not a claim that replacement is constant-time.

This optimization currently targets EOF writing. Arbitrary interior changes and
changes to an opening fence can still require parsing the affected paragraph or
following paragraphs. Avoiding all such parsing would require additional valid
checkpoints and stopping only when parser state and existing styles converge.

## Native AlphaWord comparison

The same public ROM editor handler is observed in an original AlphaWord session
and BetaWriter, with the same 9,000-character paragraph and verified Sans Small
faces. No ROM function is patched. In original AlphaWord, eight normal character
insertions cost 55.13 ms initially and 47.02–47.50 ms subsequently **inside the
native handler**. BetaWriter callback timings include applet processing as well.
There is no Markdown parser in this stock AlphaWord comparison.

Original AlphaWord Enter at the end of this long paragraph costs **637.02 ms**
inside the native handler. The styled BetaWriter newline test also costs roughly
640 ms inside that handler. Its argument still requests incremental layout: that
mode is not a guarantee of constant-time editing or work limited to one screen.
Native End/navigation costs are outside the character timings.

## Why some other edits still reflow

Public refresh/seek/font-entry counts are insufficient to establish that an edit
avoids full native layout. The extended harness also observes the ROM layout
entry at 42B5D0 and records its actual mode argument. These are passive test-only
observers, never applet dependencies. Entry reads validate the owned descriptor
and handle the M68000's different JSR/BSR prefetch stack shapes before interpreting
arguments; unrelated editor descriptors are ignored. BetaWriter measurements use
its active outer callback message, rather than stale lexer telemetry from a prior
character.

The matched stock AlphaWord test confirms:

| Native operation | Layout request |
| --- | --- |
| Ordinary character insertion | Incremental (return site 4290E4) |
| Single-character backspace | Incremental (42E566) |
| Single-character forward delete | Incremental (42E604) |
| Selection cut/deletion | Full (42DB40) |
| Clipboard paste | Full (42DEF8) |

Consequently there are two distinct opportunities:

1. **Remove BetaWriter's second formatting reflow.** The user is correct that
   formatting can be prepared before delete/paste as well. Current prospective
   storage models one inserted character; it does not yet model an omitted range
   or a clipboard span. Those remaining post-edit formatting passes are an
   implementation gap, not a restriction of Markdown or a reason to retain them.
   The next generalization is a checked prospective splice: prefix + inserted
   source + suffix, with deletion/selection endpoints, native controls, caret,
   viewport and error restoration mapped back to the real file. Clipboard source
   can be streamed through public clipboard/file APIs. Prepare final derived
   styles, then dispatch the original real native edit once. A rejected/partial
   edit must reconcile against actual source and retain native clipboard semantics.
2. **Preserve the native editor's own layout.** Selection deletion and paste already
   ask for full layout in plain AlphaWord. Preparing styles first can make that
   one native pass sufficient; it does not turn that ROM branch into incremental
   layout. Ordinary delete/backspace do use the incremental branch and should be
   able to reuse it once the prospective view supports removals.

Compound smart punctuation can include native selection deletion, movement and
reinsertion before the triggering Space. Zero explicit public full-layout calls
in the punctuation/list suites does not mean zero internal full-layout requests.
Earlier reports' public-entry count statements should be read with that limit.
No private-call/no-op-edit workaround is introduced to bypass native choices.

## Deterministic regression

The new `markdown-incremental` case seeds the long paragraph, types emphasis and
underscore delimiters, appends ordinary text, then inserts a wrapped newline and
styles the next paragraph. Exact source, all derived face flags, independent caret
and cursor geometry, and the full LCD panel remain asserted. Parsing has an
explicit maximum budget (32 glyphs per tested delimiter/newline sequence), rather
than merely asserting correct final text. Both public and internal full-layout
observers must record no full-layout request inside those character callbacks.

All sessions use disposable flash/RAM, firmware cursor hiding with three identical
RAM samples and restoration, and local deterministic glyph/pixel comparison.
There is no screenshot/model oracle. The harness snapshots the reviewed BDFs into
each Sans evidence root before emulation so concurrent build cleanup cannot change
its reference. It prepares only the writer/font flash images; unrelated Logo or
Python builds are no longer prerequisites. `--image-dir` permits an immutable
already-built writer/ELF pair for a no-build run. Tested images, font references,
raw records, logs, timings and assertion results are retained together.

Final-build results follow below.

## Results and build identities

The main candidate passed **136 checkpoints**: Sans Markdown 10, edges 8,
EOF incremental/budget/wrapped-newline 5, large documents 4, lists 9,
punctuation 15, selection editing 12; terminal foundation 18, maximum-length
rejection 4, styled USB callbacks 18, styled System/Manager transfers 9; matched
stock/BetaWriter typing cost 7 each; private coexistence/Sans Markdown 10.
Evidence roots use `/tmp/betawriter-cost-accepted-` plus respectively
`markdown`, `markdown-edges`, `markdown-incremental`, `markdown-large`, `lists`,
`punctuation`, `editing`, `foundation`, `markdown-capacity`, `usb-styled`,
`manager-styled`, `typing-cost-stock`, `typing-cost`, and `private`.

Main candidate A000: `c113e1d9808b032fdccf775b23160064a2c34595974ac8c6e0ddda19c6a8d61e`;
FF60: `7d8a22b660b9771a4c779801c767d31693e88fa553eb1df765aa8918be0464f6`.
The explicit error exit was subsequently tightened to invalidate the new lexer
and EOF state on every failed edit. The final build adds only that guard:
28,466-byte image, 3,736-byte static RAM, both identities package without warnings.
Final A000: `d1e801bb9b3b5f85c6009db9541703f491cd575f450593806b8cc65cc7e24039`.
Final identity and targeted rerun records are appended below.

The main candidate's long-paragraph Markdown delimiter callback maximum is
**58.505514 ms** (the original large case), or **58.399668 ms** in the new
checkpoint-budget case. The initial paragraph parse records 9,000 glyphs;
`**bold**` adds only **6** parsed glyphs, ordinary append adds **0**, the following
` _italic_` adds **4**, and newline plus `**tail**` adds **8**. Exact output and
source flags remain separately checked; these budgets cannot substitute for
correctness. Neither public nor internal observers record a full-layout request
inside those character callbacks.

Enter is reported separately: styled BetaWriter callback **643.303852 ms**, of
which native handler **639.336929 ms**; matched plain AlphaWord native Enter
**637.015965 ms**. Ordinary stock character handler times are 47.02–55.13 ms.
Thus the remaining native long-paragraph newline cost is reproduced by stock
AlphaWord; the removed Markdown append overhead was ours.

Punctuation/list public-entry counts are zero on the main candidate, but their
native selection/movement full-layout requests are retained in
`native-layout-modes.json`. Delete/paste prospective splice support is pending;
this report does not claim it has been implemented or that those compound edits
have no full-layout cost. Physical USB/controller and real desktop Manager
qualification remain their separate release gates.

Final FF60 SHA-256:
`2c707ac4184b8a28b7f50d3f0260b6dcfd92c76b4096ab02527a5c6c8e27b641`.
The final error-cache guard builds passed 19 targeted rerun checkpoints:
`/tmp/betawriter-cost-final-markdown-capacity` (4),
`/tmp/betawriter-cost-final-markdown-incremental` (5), and
`/tmp/betawriter-cost-final-private` (10). Final incremental delimiter maximum:
58.399608 ms; newline callback 643.303732 ms; no full-layout request inside those
character callbacks. `git diff --check` and Python compilation checks pass.
Changes remain uncommitted.
