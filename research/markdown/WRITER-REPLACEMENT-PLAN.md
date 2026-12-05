# Native editor replacement implementation plan

2026-11-30. Agreed direction: build an AlphaWord replacement with production
applet ID **0xA000**, using the ROM `TextEditor` and our own application
controllers. Preserve USB keyboard Send and NEO Manager file transfers. Add
our editing features without CoWriter integration, A-line interception or a
custom text/layout engine. **Get Utility compatibility is excluded.**

The applet name is **BetaWriter**.
The native editor and core file/workspace foundation are now implemented.
See [foundation acceptance](WRITER-FOUNDATION.md) for tested behavior and limits;
the complete replacement release remains unqualified.

## First release scope

Ship a useful replacement writer with these behaviors:

- Open existing supported AlphaWord documents in the A000 namespace; retain
  eight File-key workspaces, automatic saving, last-file/position resume and
  native navigation, selection, clipboard, fonts and ordinary editing.
- Create, name, list, open, close, clear and delete documents. Preserve the
  distinction between closing a named file and clearing unnamed text. Preserve
  ordinary cleared-file recovery and account for saved-length storage.
- Preserve normal USB keyboard operation and Send, source-file switching while
  connected, cancellation, transfer speed and correct plain-source export.
- Preserve NEO Manager retrieval, incoming text, supported file attributes and
  relevant settings. Preserve password protection when existing files/settings
  require it; defer unrelated administration UI rather than bypass protection.
- Provide visible-source Markdown emphasis/headings/quotes, list continuation,
  smart punctuation, typing over selections and journal undo/redo.
- Provide persistent shortcut preferences, native layout selection and custom
  layouts. Start custom-layout qualification with Colemak and a user-defined
  table; retain native modifiers, navigation and existing special characters.
- Provide Find/find-again and Find/Replace for the current document and help/settings sufficient
  to discover the supported commands.

Spelling and thesaurus controllers are now included, using the installed native
providers. A000 is the default development and acceptance identity; FF60 is an
explicit comparison-only build.

Defer cross-file Find, section navigation, direct printing, Beamer/wireless transfers, typing timer and
advanced file-administration/statistics screens. Get Utility, linked-file UI,
app-owned speech integration, original CoWriter compatibility and a custom editor are
outside the initial scope. These omissions are explicit product scope, not
claims of complete AlphaWord parity.

Unsupported embedded forms, protected structures or unknown history formats
must be detected before enabling mutation. Preserve the original bytes and
offer a clear unsupported-document outcome; never silently strip unknown
content. This does not require implementing the linked-file viewer.

## Architecture and reusable code

The applet owns one active `TextEditor_t`, workspace/document state and a
command dispatcher. The ROM owns ordinary editing/layout/rendering, native
clipboard operations, file storage and USB hardware/protocol servicing.

| Planned source | Responsibility |
|---|---|
| `applets/BetaWriter/BetaWriter.c` | Header, entry point, init/focus/refresh/idle/transfer dispatch and application modes. |
| `Documents.c/.h` | A000 files, workspace tags, names, positions, reservations, passwords, document adoption and recovery. |
| `Commands.c/.h` | Command IDs, default/custom bindings, command availability, mutation transactions and history barriers. |
| `Input.c/.h` | Exactly-once key/character delivery, layout translation, modifier/composition rules and shortcut matching. |
| `Preferences.c/.h` | Bounded, versioned, persistent settings with validated defaults and recovery from incomplete writes. |
| `Editing.c/.h` | Native editor adapter and selected-range replacement. |
| `Markdown.c/.h` | Incremental visible-source formatting, lists and punctuation. |
| `History.c/.h` | Selected journal, grouping, replay, retirement, source positions and failure policy. |
| `Transfers.c/.h` | ROM editor transfer callbacks, connected keys, lifecycle and external-write reconciliation. |
| `UI.c/.h` | Document lists, Find, preferences, notices and help using native drawing/editor facilities. |

Use this separation to assign ownership, not to build a general framework.
Keep interfaces small; combine trivial files if the implementation is clearer.
No mandatory malloc or document-sized scratch buffers.

Reuse the selected journal and formatter from `CoWriterBetaWise/History.inc`,
`Markdown.inc` and `Editing.inc`. Extract only what the owned applet needs.
Replace the borrowed global `ed` pointer/private `locate()` with an explicitly
supplied owned editor/context. Remove the ten-byte CoWriter control record and
synthetic companion event assumptions. Retain the current companion as a
behavior/performance comparison, without expanding its feature scope.

Each mutation enters through a known command or native-editor adapter. Begin a
transaction, apply the native operation and associated automatic edits, then
commit history and restore cursor/selection/viewport. Keep one replay suppression
mechanism inside the application. There is no global syscall observer.

Navigation, selection, native UI/settings and transfer events do not become
text transactions merely because they pass through the dispatcher. Layout
translation and shortcut resolution happen before editing/automatic punctuation;
paste, host imports and replay must not be treated as newly typed characters.

## Document and history contract

Use native AlphaWord-compatible file storage and the existing selected
same-file journal as the initial implementation, subject to the export and
external-write gates below. Keep the existing 16-transaction/16 KiB history
budget initially. Record source edits, with native formatting treated as derived
state. Keep visible Markdown delimiters; retain the native four-face constraint.

Validate the complete supported token/history structure at adoption. Introduce
a format version if changed invariants require one; do not silently reinterpret
older experimental inline/hybrid formats. Existing recognized journal documents
need an explicit tested adoption/migration path. Unknown formats remain intact.

Ordinary document switching can retain history. A successful external document
replacement, such as incoming Manager text, starts a new history baseline.
Never replay an old journal over externally replaced content. On focus/transfer
return, reacquire file IDs/storage, invalidate borrowed pointers and caches,
and validate the document before editing. Do not assume every host write produces
a notification while our applet is active; trace the real updater lifecycle and
define the reconciliation points from that evidence.

Normal Send and Manager text exports must contain live source only: no style
controls, gap bytes, journal framing or retained deleted text. Native raw backup
is a separate contract and can retain history, including deleted text. Manager
retrieval must be read-only with respect to the document and its undo state.

Keep ordinary native Clear/recovery distinct from Ctrl-Z. A named-file clear
closes the document. An unnamed-file clear uses the qualified recovery behavior;
typing afterward starts fresh history. Do not use global length snapshots or
compaction that destroys retained recovery extents as routine maintenance.

## Milestones and acceptance gates

### 1 Establish the owned editor and A000 fixture

Create the source/build target with a development-only private ID chosen from
the local registry and a production A000 build flag. Record the chosen private
ID when implementation starts. Private-ID tests use copies of fixtures, not
the live AlphaWord directory. Run A000 compatibility tests early in a separate
disposable image containing the replacement instead of stock AlphaWord.

Implement native applet lifecycle, file-backed TextEditor initialization,
ordinary key/character/idle/refresh forwarding and font reload. Preserve system
event dispatch and automatic power behavior. Use public SDK entry points for
application calls; do not carry over the companion's private incremental-layout
helper or AlphaWord A5 lookup.

**Gate:** launch through the real Applets/startup flow; type/edit/navigate/select;
switch away/back and off/on; verify source, caret/selection and viewport. Record
ROM/static RAM/stack use and a native-editor latency baseline. Confirm no applet
code installs an exception vector or calls the old private layout helper.

### 2 Preserve existing files and workspace behavior

UI decision: own the file-list/delete and font-picker controllers. On Neo,
render application dialogs with the OS small (seven-line) font independently
of the document font, restoring the document view on exit. Reuse the existing
BetaWise font-picker component where suitable; do not delegate font selection
to the blocking stock chooser. The ROM generic list builder is optional drawing
mechanism, not an AlphaWord file-management controller.

Implement discovery by native workspace tags, slot creation when absent,
saved active-slot state, independent positions, named-file lists, naming/opening,
named close, unnamed clear, delete and ordinary recovery. Handle IDs renumbered
by deletion. Integrate existing password checks and reservation/size settings.
Keep preferences/internal records distinct from documents and exclude them from
our document lists and workspace assignments.

Prepare fixtures from original AlphaWord: eight populated slots, unopened named
files, scrolled/cursor positions, password-protected documents, special bytes,
near-capacity documents and unsupported forms. Establish the actual installation
and file-table preservation behavior rather than assuming A000 is sufficient.

**Gate:** disposable stock-to-replacement installation retains files, names,
tags, passwords and supported text; workspace operations do not corrupt other
files; cancellation/failure preserves original source. Demonstrate rollback to
stock AlphaWord with readable source before defining a user installation path.

### 3 Prove USB Send and NEO Manager before editing enhancements

Implementation status: the owned USB callback adapter, File-key header routing,
external-change reconciliation and three native settings are implemented.
[Transfer acceptance](BETAWRITER-TRANSFERS.md) records callback and real-ROM
System/updater tests. Packet/controller, actual desktop Manager and physical
USB acceptance below remain open; this milestone is not fully qualified.

Adapt `TextEditorTransferInit` / `TextEditorTransferHandleMessage` for all relevant
300xx callbacks and native request/reply sizes. Preserve ordinary attached-keyboard
passthrough, PC/Mac source-file switching, Send progress, Escape, detach,
busy-output and suspend/resume behavior. The ROM keeps descriptor/HID ownership.
Do not implement the legacy Get Utility parser; reject unsupported direct
commands according to the validated native callback contract.

Exercise NEO Manager's actual System/updater path for the A000 directory:
retrieve each slot, send replacement text, apply supported attributes/settings,
return to editing, and retrieve again. Distinguish converted text operations
from raw backup/restore. Implement required settings read/write callbacks and
resource/header metadata; changing the applet ID alone is insufficient.

Use a local host peer for deterministic USB packet tests, and native test
fixtures for the file/updater APIs. Compare required host requests with retained
Manager traces. Include an actual NEO Manager round trip in a suitable host
environment before claiming Manager interoperability; a synthetic peer alone
does not certify the application. Physical cable/controller verification remains
a release gate separate from emulator protocol tests.

**Gate:** exact host-visible text, complete eight-slot mapping, cancellation
and reconnect behavior; imports are visible/editable on return; no stale editor
or history state. Establish this path with plain native files first.

### 4 Port editing transformations and current-document Find

Implementation status: the visible Markdown formatter, list/smart punctuation
transformations and selection replacement now run on the owned editor.
[Markdown acceptance](BETAWRITER-MARKDOWN.md) and the subsequent
[pre-insertion formatting](BETAWRITER-INCREMENTAL-FORMATTING.md) and
[typing-cost follow-up](BETAWRITER-TYPING-COST.md) and
[range preview](BETAWRITER-EDIT-PREVIEW.md) record native font/source/caret
and transfer regressions. Current-document Find and Find/Replace now use the
shared system-font dialog controller on Neo and AS3000. See
[portable search acceptance](BETAWRITER-PORTABLE-SEARCH.md).

Port visible-source Markdown styling, list continuation, smart quotes/dashes,
selection replacement for characters/Enter/Tab and native paste behavior.
Implement Find/find-again through the ROM scanner and owned dialog state.
Keep automatic edits local to the changed paragraph where possible and retain
source-based cursor/selection marks across wrap/format changes.

**Gate:** replay existing companion cases on the owned editor, using the same
explicit expected source and independent cursor/viewport checks. Cover literal
reserved bytes, code spans/fences, selection across styled ranges, wraps, long
paragraphs and user-selected fonts. Rerun Send/Manager tests on styled files;
host text must preserve Markdown markers and exclude derived controls.

### 5 Port journal transactions and external-write reconciliation

Port journal capture/replay/retirement to explicit application transactions.
Group typing/deletion as currently specified; one list continuation or smart
punctuation transformation belongs to its triggering edit. New edits after undo
discard redo. Preserve selection and viewport on replay and across file switches.

Give every supported mutation a policy: journaled edit, metadata-only update,
clear/recovery operation, or external-replacement history barrier. Import does
not become a sequence of simulated keystrokes. Validate root/packet/count state
after external writes before resuming. Treat undo/redo under exhausted RAM as
part of the transaction design: a failed operation must preserve the source
and leave history valid, even if an explicit history reset is required.

**Gate:** existing history corpus plus multiline/styled/wrapped cases, 16-level
retirement, branching, large selection replacement, file switching, real RAM
pressure during replay and malformed/incomplete-history handling. Most
importantly, edit → undo → Manager receive → edit → undo must never resurrect
pre-import text. Repeated Manager retrieval/USB Send must preserve valid history
without exporting retained deletions or metadata.

Stage 5 is implemented and its emulator gates pass on Neo and AS3000. See
[journal design, mutation policies and reproducible acceptance](BETAWRITER-HISTORY.md).
Physical USB/desktop Manager and power-button qualification remain release gates.

### 6 Add persistent shortcuts and keyboard layouts

Define stable command IDs independent of key chords. Start with familiar
defaults, allow assignment/reset and identify duplicate/reserved bindings in the
settings UI. Persist options, shortcut bindings and custom layout tables in
versioned applet-owned preferences. Validate before replacing the last usable
record; no settings are embedded in ordinary document source.

Trace native KEY/CHAR ordering and consumption before choosing the translation
implementation. Avoid duplicate insertion from remapped key and original
character events. Account for the already selected firmware layout, Shift,
Caps Lock, sticky modifiers, key-up/repeat and shared accent state. Use verified
key identities, not ASCII assumptions. Changing layout must settle/cancel pending
composition without leaking it into later input.

Support shortcut binding by logical key or physical position, with the choice
explicit in preferences. Apply our layout consistently in document editing and
our text-entry fields. Native blocking dialogs and connected USB keyboard mode
need separate tests; do not claim device-wide remapping. Preserve stock attached
keyboard behavior by default, with custom attached-mode mapping enabled only
after it has its own defined and qualified policy.

**Gate:** native layouts plus Colemak and a user table; characters, modifiers,
dead keys, repeat, shortcuts, dialog text, layout changes and restart persistence.
Changing bindings/layouts must not remap pasted/imported text or undo payloads.
Defaults and preference-reset behavior remain usable after a bad configuration.

### 7 Qualify and package the replacement

Run the complete owned-writer suite on the production A000 build. Qualify the
normal 51,200-character default and the supported maximum-size setting rather
than inheriting an untested large-file claim. Measure first adoption, warm
typing, punctuation/markup changes, navigation, undo/redo, bulk replacement and
transfer startup at matched sizes. Ordinary warm typing must not repeatedly scan
the document prefix. Resolve unacceptable public-API layout cost before release;
do not quietly restore a private ROM helper to meet the benchmark.

Complete the physical Send/Manager matrix for the supported Neo hardware and
host environments. Test backup/install/rollback using disposable fixtures first.
Document omitted features, supported input formats, undo limits and normal/raw
export behavior. Default to conservative installation behavior until same-ID
file preservation and rollback are demonstrated.

**Gate:** one identified production binary passes the release matrix, with
retained hashes, logs, raw file/LCD state and assertions. No existing user session
is used as acceptance-test storage. Installation to a user's device is a separate
explicit action after this work, not part of creating the plan or fixtures.

## Deterministic test layout

Add `tests/mame/asneo/check-writer.py` and a writer harness. Reuse generic
`NeoLCD.lua`, `neo_reader.py` and `screen_bitmap.py`; keep writer-specific
reviewed font references/fixtures separate. Adapt companion fixtures to the
owned applet without retaining its private editor lookup in production code.

Organize selectable cases as `lifecycle`, `files`, `recovery`, `editing`,
`markdown`, `find`, `history`, `memory`, `shortcuts`, `layouts`, `usb-send`,
`manager`, and `large`. Add the protocol peer beside the maintained USB research
tools, with explicit separation between emulated packet results and real host
application results. Run the canonical `check.py` when shared SDK/runtime changes
require broader workspace regression; do not rerun unrelated suites for prose.

Every screen claim uses verified font profiles or authored deterministic bitmap
assertions; independent file/cursor/viewport assertions remain mandatory. Check
cursor geometry before hiding; observe the normal firmware hide return, capture
three identical RAM samples, then restore the original mode. Unknown glyphs,
invalid captures and deadlines fail validation. Use ordered predicates and
bounded deadlines, disposable flash/RAM and retained raw evidence. Screenshots
and model inference are never the oracle.

## Immediate implementation order

The first implementation change is milestone 1, followed by the essential
workspace layer in milestone 2 and the transfer proof in milestone 3. Do not
start by copying all companion code into an A000 shell. The first reviewable
deliverable is a native-editor applet that opens disposable AlphaWord fixtures
and successfully sends/receives their text through the required transfer paths.
Then port the editing features and journal against that proven application
boundary. Shortcut/layout preferences follow, before release qualification.

## Supporting evidence

- [AlphaWord inventory and ownership](ALPHAWORD-PARITY.md)
- [Selected journal and footprint](HYBRID-HISTORY.md)
- [Native editor/scanner/transfer APIs](../syscalls/text/README.md)
- USB keyboard and direct callback contracts (`betasync/research/usb/native-usb.md`, sibling workspace)
- System/updater file protocol (`betasync/research/usb/protocol-history.md`, sibling workspace)
- Get Utility identification and scope (`betasync/research/usb/alphaword-direct.md`, sibling workspace)
- [Recovery-sensitive saved lengths](../memory-allocation/saved-lengths-and-public-compaction.md)
- [Native keyboard/layout behavior](../syscalls/localization/README.md)

## Portable target policy and search implementation

The current target policy is one codebase with a compile-time AS3000 define.
AS3000 omits Markdown font rendering while retaining list/indentation assistance.
Both targets use common public firmware dialog drawing independently of the
document font. Find/Replace is included in this stage following the updated
request. See [portable search and native token validation](BETAWRITER-PORTABLE-SEARCH.md)
for implementation, build flags and reproducible acceptance. Native hidden/BF
support and application journal replay on AS3000 are verified. See
[stage 5 implementation and acceptance](BETAWRITER-HISTORY.md).


## Word-tool integration

The installed SpellCheck and Thesaurus/Spanish-English providers now supply
word engines to BetaWriter's shared controllers. Full-file, selection and
cursor-word spelling, suggestions, replacement/ignore scopes, manual edits,
context, user dictionary policy, categories, synonyms/antonyms, follow-up
queries and clipboard/replacement choices are covered in
[word-tool parity and acceptance](BETAWRITER-WORD-TOOLS.md).


## Owned font selection

The [font-picker implementation and acceptance](BETAWRITER-FONTS.md) now cover
Neo family/size selection, built-in fonts, one-time ROM-default capture,
stable provider identity and native editor application. Ctrl-Alt-Command-F opens
the shared SDK picker using the standard Neo chord. BetaWriter clears the
stock-chooser capability flag so firmware forwards that chord to its controller.
There is no supported global-font setter, so an owned selection is a BetaWriter
independent choice initialized from the ROM shared editing-font preference. AS3000 displays a fixed-font notice.
Shortcut/layout preferences remain separate subsequent work.
