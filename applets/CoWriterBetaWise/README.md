# CoWriter BetaWise

**Selected history implementation: journal.** Inline and fixed-trailer hybrid sources are archived under
`research/markdown/history-prototypes`; the normal applet supports journal and
the history-free control only.

An initial AlphaWord companion for Neo 3.15 and the retained AlphaWord Plus
image. It previews Markdown as you type while **keeping every source marker
visible**, adds list assistance, English smart punctuation and selection replacement.
Persistent undo/redo uses the selected journal implementation; see
[the optimized comparison](../../research/markdown/UNDO-OPTIMIZATION.md).

The hidden applet is named **CoWriter BetaWise**, ID **0xA101**. Installing it is
an intentional replacement for the original CoWriter executable, not a second
companion that competes for name-prefix lookup. It does not use CoWriter's
dictionary or topic packages. The vendor ID remains historically assigned to
CoWriter; this applet reuses it specifically to replace that integration.

## Build and use

From the repository root:

```sh
make -C applets/CoWriterBetaWise HISTORY=journal
# Control build: HISTORY=none; historical comparisons use research sources
make -C fonts READER_FAMILY=Sans READER_LINES=5 OS3K_FIXUPS=0
```

Install `build/journal/CoWriterBetaWise.OS3KApp` from this folder. Research
builds use the same applet ID and require separate disposable files. For distinct bold and italic glyphs, also install a four-style BetaWise reading font, for example
`fonts/build/BetaWiseSans-Small/BetaWiseSans-Small.OS3KApp` (ID AFF6), and select
it explicitly through AlphaWord's font dialog. The companion never changes the
selected font. System and other single-face fonts remain usable; their native
face fallback determines the appearance of emphasis.
Remove earlier `CoWriter`-named research probes as well: AlphaWord selects the
first matching name prefix even when those probes have different applet IDs.

The applet works inside AlphaWord; it has no Applets-menu screen. Markdown
formatting and smart quotes/dashes are initially enabled. Settings currently
live for the applet session and are not written to a preference file.

## Writing

* `**bold**`, `*italic*`, `***both***` and their underscore equivalents show all
  delimiters while styling the content. Intraword underscores stay literal.
* `# heading` through `###### heading` use same-size bold, with the prefix still
  visible. `> quote` keeps its prefix and uses italic text.
* Enter continues `-`, `+`, `*` and numbered lists, retaining indentation and
  the original ASCII markers. Enter on an empty item exits it. Numbered lists
  increment up to six digits; existing items are not renumbered.
* Backtick spans/fences remain literal and suppress formatting, punctuation
  conversion and list continuation. This is a bounded Markdown subset, not a
  full CommonMark parser. Tables, hanging indents and different heading sizes
  are not implemented.
* Typing a character, Enter or Tab replaces the current selection. Visible
  source positions are used, including when only styled letters are selected.

## Smart punctuation

Straight single/double quotes become English typographic quotes using nearby
source context. Apostrophes inside contractions become `’`. Nested quotations
and quotes immediately inside emphasis markers use opening quotes correctly.
A small explicit elision list (`’tis`, `’twas`, `’em`, etc.) and abbreviated years
such as `’90s` are corrected at a following boundary. This is not a linguistic
parser and does not distinguish feet/inches measurements automatically.

At trailing whitespace, `word - word` and `word -- word` become spaced en dashes;
`word--word` becomes an em dash; `1--10` becomes an en dash. Single hyphens in
compound words and leading minus signs stay literal. The conversion considers
word/digit endpoints; it does not implement every LibreOffice punctuation case.
Code, escaped punctuation and URL/email-like tokens are left alone.

| Shortcut | Action |
| --- | --- |
| Ctrl+Alt+Q | Toggle smart quotes |
| Ctrl+Alt+D | Toggle smart dashes |
| Ctrl+Z | Undo a transaction |
| Ctrl+Y / Ctrl+Shift+Z | Redo a transaction |
| Ctrl+Find | Disabled while companion undo history is enabled |

All navigation bindings remain native: Alt/Option+Left/Right moves by word,
Ctrl+Left/Right by sentence, Cmd+Left/Right to line boundaries, and Home/End to
document boundaries. Ctrl+Backspace remains native forward Delete.

## Scope and implementation

There is **no applet-imposed document-size limit** and no malloc. The formatter
streams the open file, changing only local style-control groups with at most six
scratch bytes per group. It does not materialize or rewrite source text. Native
file/editor capacity still applies, including space needed for style controls.
Static RAM remains fixed-size and includes test diagnostics; the exact per-build
ROM/RAM and stack measurements are in the prototype comparison. Temporary stack
storage is bounded independently of document length.

The journal and history-free builds replace text by selecting a local range and
synchronously invoking the native editor's Delete and character handlers. The
inline alternative updates revision runs and refreshes native layout. List assistance uses a 64-byte
scratch prefix, assisting prefixes up to 48 bytes and six numeric digits; longer
prefixes remain editable normally. No navigation keys are translated.

The formatter and history layer use cached per-file counts/bookmarks for ordinary
append typing. The first adoption of a document initializes these by scanning
once. Sequential inline typing then extends its current run through the native
gap; neither backend recounts the preceding document on each character. Markdown changes rescan the current
hard paragraph; structural changes can require a forward scan, and opening a file
scans it once. Long paragraphs therefore cost more when changing markup, although
no paragraph buffer limits their size. Source-ordinal bookmarks preserve the
caret and selection when native reflow inserts/removes word-wrap controls.
Native forms/protected regions are outside this prototype's
supported text subset.

It still locates the live editor through AlphaWord-specific A5 layout. A basic
image size/entry fingerprint rejects different AlphaWord images; only the
retained Neo 3.15 / AlphaWord Plus combination is qualified. A complete version
compatibility layer remains future work. Raw text bytes use Neo-US identities,
including the Windows-1252 smart punctuation positions; shared fonts provide
the matching glyphs. End-to-end keyboard Send, Manager transfer, hardware power
use, and arbitrary third-party document round trips remain separate checks.

Original BetaWise code is public domain. Shared fonts retain their upstream
notices in [fonts/LICENSE.md](../../fonts/LICENSE.md).

## Deterministic verification

From the workspace root, use fresh output directories:

```sh
python3 betawise/tests/mame/asneo/check-cowriter.py --case markdown --output /tmp/cowriter-markdown
python3 betawise/tests/mame/asneo/check-cowriter.py --case punctuation --output /tmp/cowriter-punctuation
python3 betawise/tests/mame/asneo/check-cowriter.py --case editing --output /tmp/cowriter-editing
python3 betawise/tests/mame/asneo/check-cowriter.py --case navigation --output /tmp/cowriter-navigation
python3 betawise/tests/mame/asneo/check-cowriter.py --case lists --output /tmp/cowriter-lists
python3 betawise/tests/mame/asneo/check-cowriter.py --case wrap --output /tmp/cowriter-wrap
python3 betawise/tests/mame/asneo/check-cowriter.py --case large --output /tmp/cowriter-large
```

The suites use original AlphaWord and disposable flash/RAM. Explicit expected
source text, independent caret checks and source-font exact LCD comparisons are
required. Captures use the normal firmware cursor hide/restore API and three
identical controller RAM samples. No screenshots or model inference are used as
an oracle. Raw records, logs, assertions, binaries and hashes remain with each run.

The applet and runner default to the non-optimized reference build. This also
overrides the parent build's exported optimizer default, so CI can package this
checkpoint without the separately pending linker reservation. Use `--optimized`
to test the optimizer/package path with that pending linker fix. To exercise an already built production binary
unchanged, pass `--app-build` with the directory containing its matching
`CoWriterBetaWise.elf` and `CoWriterBetaWise.OS3KApp`:

```sh
make -C betawise/applets/CoWriterBetaWise
python3 betawise/tests/mame/asneo/check-cowriter.py --case undo \
  --app-build betawise/applets/CoWriterBetaWise/build/journal \
  --output /tmp/cowriter-production-undo
```

The supplied build must match `--history` and `--history-budget`; neither option
changes a prebuilt image. The `memory` case requires a build with `HISTORY_TEST=1`.
The `reject` case requires `HISTORY_BUDGET=256`, paired
with `--history-budget 256`. A prebuilt run cannot request corpus/fuzz/profile
build changes. `--font-image` can reuse an independently built font image.

The [reference build verification](../../research/markdown/COWRITER-REFERENCE-BUILD.md)
records the packaging failure, pending optimizer fix, fallback build and tested
image hashes before starting the standalone writer.

The local-edit regression also exercises documents beyond 4 KiB, including a
9,000-byte unbroken paragraph and a 6,000-byte multi-paragraph prefix, complete
source preservation and ordinary-append work counters. A separate 48 KiB stress
experiment exceeded its checkpoint deadline and is not qualified by this suite. Evidence is retained under workspace
`.research-work/markdown-betawise/local-edit-v2/acceptance.json`. The final run
passes **66 checkpoints and 60 exact LCD comparisons** on one applet binary.

To prepare an interactive disposable MAME session from the workspace root:

```sh
python3 betawise/tests/mame/asneo/check-cowriter.py --prepare-only --output /tmp/cowriter-betawise
./mame/neodiag asneo -rompath /tmp/cowriter-betawise/roms \
  -nvram_directory /tmp/cowriter-betawise/nvram \
  -cfg_directory /tmp/cowriter-betawise/cfg -window -skip_gameinfo
```

Answer Y then Enter on first boot. Type Markdown normally in AlphaWord.

The font-selection fix removes automatic substitution of Sans. Its regression
uses the native font dialog, asserts all four selected font pointers remain
unchanged during edits and file switches, and reruns exact Sans rendering checks.
Evidence: `.research-work/markdown-betawise/respect-font/` in the workspace.

## Undo prototype builds

History is stored in the edited file, never in a document-sized static buffer or
companion file. The journal build stores inverse/forward source edits in opaque
trailer records. The inline build stores non-nested text runs with insertion and
deletion identities; inactive text uses native hidden regions. Both keep a
per-file transaction cursor and saved caret/selection positions in the trailer.
Typing and consecutive deletion group until navigation, a different operation,
or a 1.5-second pause. Enter and its automatic list prefix are one transaction;
smart punctuation belongs to its triggering typing transaction. New editing
after undo discards redo. History is bounded by 16 transactions and a 16 KiB
history budget, with oldest applied transactions reclaimed under pressure.

Use separate disposable files/sessions when comparing builds: the two history
formats have different signatures and cannot be interchanged on a live history
file. Normal plain-text clipboard conversion is regression-tested; raw native
files intentionally contain revision history, including deleted text. These are
research prototypes, not a qualified crash-recovery or general rich-document
history format.

The current local metadata/replay prototype and measurements are documented in
[UNDO-LOCAL-EDITS.md](../../research/markdown/UNDO-LOCAL-EDITS.md). History format
BWJ5/BWI5 requires fresh files relative to previous experimental builds.

Current performance work: [viewport-local undo and faster Markdown](../../research/markdown/UNDO-VIEWPORT.md). The current inline format is BWI6; journal remains BWJ5.

**Use 0.2f** (journal selected; research backends archived). It includes the **0.2c** [inline cursor fix and current MAME session](../../research/markdown/INLINE-CARET-FIX.md). It also includes the [0.2b gap-sentinel corruption fix](../../research/markdown/BACKSPACE-GAP-FIX.md). The older 0.2a gap-insertion build can corrupt text after repeated backspacing.

Version 0.2c corrects [inline insertion cursor restoration](../../research/markdown/INLINE-CARET-FIX.md).

## Find and Replace safety (0.2d)

Ordinary native Find remains available. The `find-history` regression checks
matching across revision boundaries, skipping retained deletions and redo-only
insertions, and preserving source, retained bytes and undo/redo.

In both history builds, the existing companion key hook consumes Ctrl+Find
(and modified Ctrl/Cmd+Find variants). It opens no dialog and changes no text.
AlphaWord's native Find/Replace edits through scanner APIs outside our recorded
editing path, so it must remain disabled until safely integrated. History-free
builds retain the native command. This guard adds no ROM/RAM addresses, firmware
patches or syscall interception.

**TODO:** safely wrap native Find/Replace using a firmware-independent interface,
if one is available, preserving its dialog, matching options, case conversion
and selection scope. A wrapper must record accepted replacements, exclude hidden
revisions and journal data, handle cancellation/capacity failure, and keep earlier
undo/redo valid. No supported per-replacement companion callback has been found;
calling private native function addresses is not an acceptable implementation.
See [Find/Replace investigation](../../research/markdown/FIND-REPLACE.md).

Clear File keeps native behavior: it is not a companion undo transaction.
Unnamed-file native recovery (Option+Command+R before entering new text) was
verified with both history methods, including recovered undo/redo. Typing after
clearing starts fresh history. Named-file Clear File has native close semantics.
See the [0.2d measurements and Clear File qualification](../../research/markdown/UNDO-VIEWPORT.md#02d-refresh-clear-file-and-implementation-choice).

Version **0.2e** also blocks native Spell Check and Ctrl/Cmd+T thesaurus entry
while history is enabled: their replacement helpers call scanner delete/insert
directly and bypass our transaction wrapper. Plain Find remains enabled.
The guard uses the existing key hook and adds no firmware entry addresses.

Archived `HISTORY=hybrid` (under `research/markdown/history-prototypes`) uses a distinct BWH1 format and requires fresh
disposable files. It reserves 1,085 bytes at EOF for sixteen metadata slots and
retains revisions inline. It is not selected for ordinary use.

[ROM breakdown and hybrid comparison](../../research/markdown/HYBRID-HISTORY.md): journal remains selected; the fixed-size hybrid did not improve speed and retained more RAM under pressure.

[Research index, archive and regeneration instructions](../../research/markdown/RESEARCH-RETENTION.md). Scanner interception remains a separate research probe; native tool guards stay enabled in this applet.

A [pre/post scanner observer](../../research/markdown/scanner-hook/README.md) demonstrates an architectural interception route without firmware entry addresses. It is not installed by this applet and does not yet record native-tool undo.
