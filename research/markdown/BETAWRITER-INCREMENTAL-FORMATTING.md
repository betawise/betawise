# BetaWriter formatting before native character insertion

Historical first implementation. Subsequent costs, EOF parser checkpoints and
the distinction between public API counts and internal native layout are covered
in [typing cost](BETAWRITER-TYPING-COST.md). Hashes and timings below identify
the earlier build.

2026-11-30. Supersedes the character-typing layout strategy in
[BETAWRITER-MARKDOWN.md](BETAWRITER-MARKDOWN.md). No private ROM call, A-line
shim, staged character or fake/no-op edit is introduced.

## Result and public API boundary

Prepare derived face controls before `TextEditorHandleMessage(MSG_CHAR)` rather
than restyling after it. The real character is inserted exactly once by that
public handler. The native editor then performs its normal incremental layout
and redraw with the final controls already present.

There is no newly discovered public “incrementally reflow arbitrary changed
formatting” entry point. `TextEditorRefresh`, `TextEditorSetScanPosition` and
`TextEditorSetFonts(..., true)` still perform the expensive full operations
measured in [the stock comparison](BETAWRITER-LAYOUT-COMPARISON.md). This solution
changes event order to reuse a real insertion through the public editor API.
ROM inspection explains that handler's incremental branch; applet code never
calls its internal layout helper. Test-only ROM entry observers are passive.

The formatter uses a one-byte prospective source view. It parses as if the
pending character existed, translating virtual offsets to the actual file and
normalizing only B1/B2 derived metadata. It places the insertion point between
the appropriate prefix/suffix controls and sets its native scan flags. No user
source byte is temporarily inserted, removed or substituted for this purpose.
Gap access, file APIs and editor descriptor fields remain those already used by
the owned native-editor foundation. Storage does not scale with document size.

After the real insertion, EOF bookkeeping skips trailing zero-width controls
without layout or changing the native caret's screen geometry. Ordinary append
continues to use the existing no-parse fast path. Reset invalidates the prospective
view as well as the lexical cache.

This is validated against Neo 3.15, not a blanket compatibility claim for other
ROMs or arbitrary native embedded/protected content. Those documents retain the
existing rejection policy.

## Fallbacks and failures

The prospective path covers eligible ordinary characters, transformed smart
quotes/dashes, Enter and Tab when no generated list prefix remains. A selection
can be deleted natively first, then its replacement character uses this path.
Selection deletion and earlier smart-punctuation replacements may themselves
require public seeks. Paste/cut/backspace/delete, generated list-prefix handling,
activation/restyling and font changes retain the existing full-layout fallback
where needed. Native Home/End navigation costs are unchanged.

Maximum-length rejection occurs before preparing controls. Metadata allocation
keeps space for the real character in the gap. If preparation or actual native
insertion fails after metadata changed, reconcile against the actual source and
restore the caret through public refresh/seek; this exceptional path deliberately
prioritizes restoration over incremental timing. Existing allocation headroom
checks and unsupported-document guards remain in place.

## Measurement and acceptance

The 9,000-character single-paragraph case types `**bold**`, checks all source
styles, the exact visible panel, source caret and independent native cursor
state, then appends an ordinary character and asserts no additional parsing.
Passive observers count character callbacks entering the three public full-layout
APIs at Neo 3.15 addresses 428366, 429818 and 4298AE. `markdown-large` now fails
if that count is nonzero; the addresses are test instrumentation, not app code.

The initial prototype reduced the worst Markdown character callback from
2,493.76 ms to 363.34 ms (about 85%). Ordinary appends remain about 49 ms.
Native End still costs approximately 1.74 seconds on this paragraph; this change
removes the additional formatting reflow, not the cost of native navigation.
Final-build measurements and retained acceptance paths follow below.

Both A000 and FF60 package without compiler warnings. Image size: 25,810 bytes.

| Identity | SHA-256 |
| --- | --- |
| A000 | `cda992b0cf017d0f6d76d043afddec885d3dd7aa99298ed14ce3da42d1c08a2a` |
| FF60 | `af06b54f44f9c3054aeb3792ad3899420a7241eec107d641cb745c8887bd0230` |

All tests use disposable flash/RAM, exact independently rendered bitmap
expectations and source/style assertions. Cursor geometry is checked before the
normal firmware hide call; three identical raw LCD samples are retained and the
original cursor mode restored. No screenshot/model oracle is used.

Transfer regression uses the verified terminal profile. A trial using Sans for
application notices exposed a harness limitation: the current global single-font
reference does not model the firmware console font used by those screens. Those
mixed-font notice captures are not claimed as passing; terminal-profile transfer
checks and Sans editor-only checks supply the accepted evidence. The styled
transfer expectations now independently specify the bold source characters.

## Final retained evidence

117 checkpoints pass on the final builds:

| Scope | Checkpoints | Evidence root |
| --- | ---: | --- |
| Sans Markdown | 10 | `/tmp/betawriter-preformat-final-markdown` |
| Sans editing/selections | 12 | `/tmp/betawriter-preformat-final-editing` |
| Sans lists | 9 | `/tmp/betawriter-preformat-final-lists` |
| Sans smart punctuation | 15 | `/tmp/betawriter-preformat-final-punctuation` |
| Sans Markdown edges | 8 | `/tmp/betawriter-preformat-final-markdown-edges` |
| Sans large documents | 4 | `/tmp/betawriter-preformat-final-markdown-large` |
| Native maximum-length rejection | 4 | `/tmp/betawriter-preformat-capacity` |
| Foundation/native editing | 18 | `/tmp/betawriter-preformat-3-foundation` |
| Styled USB callbacks | 18 | `/tmp/betawriter-preformat-4-usb` |
| Styled System/Manager transfers | 9 | `/tmp/betawriter-preformat-4-manager` |
| FF60 coexistence/Sans Markdown | 10 | `/tmp/betawriter-preformat-private-markdown` |

Final large-document worst character callback: **363.336978 ms**; subsequent
ordinary append: **49.153686 ms**. Full-layout public API counts during character
callbacks are zero for Markdown, editing, edges, and large-document suites.
List and punctuation suites still record 2 and 20 calls respectively, matching
the retained native replacement/list fallback scope. No claim that every edit
avoids full reflow is made.

Each accepted session retains the tested image, source manifest, decoded file
records, raw RAM/LCD/cursor records, independent bitmap comparisons, assertion
results, callback timing and passive full-layout call records. These are targeted
regressions for this change, not a rerun of every earlier installation/rollback
case. Physical USB/controller and actual desktop Manager qualification remain
separate release gates.
