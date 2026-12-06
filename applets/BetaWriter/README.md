# BetaWriter native editor

**Requires Neo System 3.7 or later; full acceptance tested on US 3.15.**
The font menus use the small-font service, absent on sampled 3.4 and present
by 3.7. The separate AS3000 build targets System 3.01. The header notice adds
no image space; no runtime version check or normal-font menu fallback is added.

The Neo editor reserves a six-pixel right margin for the ROM scrollbar. It
appears when scrolling is needed. The separate AS3000 build keeps its native
full-width character editor.

Development implementation of the native editor, files, transfers and initial
Markdown/editing and journal stages of the
[replacement plan](../../research/markdown/WRITER-REPLACEMENT-PLAN.md).
The applet owns its editor descriptors and controllers, using public ROM
TextEditor/file/password APIs. It has no CoWriter dependency, AlphaWord A5
lookup, A-line interception, custom text engine or private layout helper.

## Build identities

From the workspace root:

```sh
make -C betawise/applets/BetaWriter
make -C betawise/applets/BetaWriter PRODUCTION=0 # optional private comparison
make -C betawise/applets/BetaWriter AS3000=1
```

The default A000 image is the primary development and acceptance target. It
replaces AlphaWord and uses its native file namespace and Manager routing.
`make AS3000=1` also defaults to A000. Explicit `PRODUCTION=0` selects the
optional private ID `0xFF60` for isolated comparisons beside AlphaWord, with
separate files. `PRODUCTION` selects identity, not release qualification.
Outputs are `build/a000/BetaWriter.OS3KApp`, optionally `build/private`, and
`build/as3000-a000` (optionally `build/as3000-private`) on AS3000. AS3000 excludes
Markdown rendering and Neo direct-ROM references while retaining list
assistance and the shared native editor, files, dialogs and word tools.
Both use the normal packaging path. This is not an installer
or a device-ready release; use disposable test sessions.

## Source organization

The editor implementation uses separately compiled C modules and explicit
headers:

| Module | Responsibility |
| --- | --- |
| `EditorFeatures.c` | Event coordination, edit previews and failure repair |
| `Editing.c` | Smart punctuation, selection edits for assistance and list continuation |
| `Markdown.c` | Markdown parsing, checkpoints and derived font controls |
| `TextSource.c` | Encoded source traversal, gap offsets and source bookmarks |
| `Clipboard.c` | Plain Copy/Cut and temporary paste preview backup/restoration |
| `NativeEditor.c` | Native editor calls and Neo Enter pre-scrolling |
| `ListAssist.c` | Shared list/indentation prefix recognition |
| `Dialogs.c` | Firmware-drawn dialogs and bounded scrolling fields |
| `Search.c` | Source-aware Find and Replace controllers |
| `History.c` | Transaction capture, grouping, retirement and replay |
| `HistoryStorage.c` | Opaque packet storage and validation |
| `WordServices.c` | Native SpellCheck and Thesaurus provider requests |
| `WordTools.c` | Spelling sessions and thesaurus lookup/replacement UI |
| `FontMenu.c` | Shared family/size picker and persistent editor-font preference |

`EditorFeatures.h` remains the applet-facing interface. `EditorInternal.h`
defines the private active-editor, preview and Markdown state. Small source
address helpers remain inline in `TextSource.h` for the hot scanning loops.
There are no implementation `.inc` files or included `.c` files in BetaWriter.
The local `.clang-format` records its four-space C style. Function, position,
token and state names describe their purpose; comments explain native ROM
contracts and invariants.

## Current behavior

- Eight native File-key workspaces, default `File 1` through `File 8` names,
  and original physical-key tags. Text is saved directly in native files.
- Native typing, navigation, selection, clipboard, wrapping, scrolling and
  selected font. Fonts reload on native refresh/activation. Each workspace
  retains a native descriptor to preserve its independent caret/selection/view.
- Ctrl-S names/renames, Ctrl-O opens a named document, Ctrl-N closes a named
  document and starts an empty workspace. Opening an already bound document
  switches to its existing slot. Opening over unnamed text requires naming it
  first; cancellation keeps the original document.
- Clear File closes a named document. For unnamed text it requests confirmation
  and calls native Clear. Ctrl-R exposes another 40 retained bytes;
  Ctrl-Shift-R restores the native saved extent. This is native recovery,
  separate from journal undo. Full recovery also restores a valid journal;
  partial recovery starts a new journal when editing resumes.
- Ctrl-Alt-D confirms deletion and creates a replacement workspace. Reacquire
  IDs by workspace tags after deletion; never retain file-buffer pointers across
  allocation. Ctrl-H displays command help.
- Existing file passwords are checked when global protection is enabled.
  Empty passwords do not produce prompts. Cancelled authorization keeps the
  previous workspace. Native password/master-password dialogs handle entry.
- New files reserve 512 bytes; the initial editor limit is 51,200 encoded
  content bytes. Existing reservations/passwords are retained. Creation checks
  available file space before calling the ROM allocator, avoiding its known
  destructive low-memory fallback. File changes require 27,136 free bytes:
  native FileOpen can otherwise reset every file's recovery extent when it
  cannot obtain 25 KiB of spare capacity. This conservative guard is deliberate.

The current namespace/catalog is single-user Neo 3.15. Multi-user mode is
explicitly rejected. The native global table has at most 127 records; the named
file catalog scans group-zero IDs within that bound. Unbound named documents
use AlphaWord's `0x00FF` tag. Other/internal tags are excluded from the list.
Default workspace names are reserved case-insensitively.

Before editable initialization, the applet rejects forms, hidden/protected
regions, foreign opaque records (including experimental CoWriter history) and malformed
supported tokens. BetaWriter validates its own BWJ6 journal before editing.
Rejected bytes remain untouched; automatic migration is not implemented.

## USB Send and Manager integration

Keyboard USB sessions now use the public native `TextEditorTransfer` state
machine. Send exports converted source; ordinary attached-keyboard events stay
on the ROM passthrough path. Ctrl+File selects a source while idle; original
PC/Mac modifier forms are accepted too. File selection is blocked during Send.
Escape, busy-output messages, suspend/wake requests, resume and detach retain
the full native message codes. The ROM owns USB descriptors, HID encoding,
send speed and output queues. No replacement USB driver or A-line hook is used.

The header advertises native File-key routing (`0x40`), so normal Manager
numbered transfers select the physical tags rather than file-table indexes.
The ROM System/updater supplies read/write, raw backup and file attributes.
BetaWriter saves and fingerprints workspace files at transport/focus boundaries;
changed or retagged records invalidate cached native editor state before any
subsequent save/edit. Reopening validates incoming native encoding, including
raw restores. An unsupported raw record remains intact and produces a notice.

Native settings resources and `1C`/`1D` callbacks expose maximum content size
(`1010`, 512–102400 bytes), cursor style (`100F`) and password protection
(`8002`). Lowering the maximum never truncates existing content. Per-file
reservations/passwords/tags can be carried by the ROM's attribute protocol.
The global default-reservation setting (`1011`), password administration and
show-marks settings are not advertised yet. Unsupported settings are rejected.

The `usb` test covers real ROM transfer routines through applet callbacks; the
`manager` test submits checksummed protocol buffers to the real System/updater
dispatcher in a disposable guest. These are **callback and protocol tests**,
not USB packet-link/controller, desktop NEO Manager or physical-cable
qualification. Those release gates remain open. Get Utility is explicitly
rejected and stays excluded. See [transfer acceptance](../../research/markdown/BETAWRITER-TRANSFERS.md).

## Markdown and editing assistance

Visible-source headings, emphasis (asterisk/underscore), block quotes and code
spans/fences are styled with native font-face controls. Markers remain visible;
source characters are not replaced by a rendered document. Lists continue on
Enter (including indentation and numbered increments); Enter on an empty item
ends the list. Quotes, apostrophes and word/number dashes use the ported smart
punctuation rules, excluding code, escapes and recognized URL/email contexts.
Characters, Enter and Tab replace a native selection. Clipboard operations
remain native and copied/exported plain source retains Markdown markers.

The formatter now runs against BetaWriter's owned editor through public ROM
APIs. It has no CoWriter runtime dependency or private incremental-layout call.
Before an ordinary character insertion, a one-byte prospective view lets the
formatter prepare derived face controls. The actual character then goes once
through the public native editor handler, reusing its incremental reflow instead
of requesting another full layout. Paragraph-local restyling and an ordinary
append fast path avoid unnecessary parsing. An EOF lexer checkpoint replays only
the suffix affected by delimiter lookahead, and carries URL/email exclusion state. Source bookmarks preserve caret, selection and viewport through native
reflow. Save, clear/recovery, file changes and font refresh reset lexical caches.
Range previews also prepare styles before Delete/Backspace, Cut, Paste and
selection replacement. Paste restores the original clipboard after dispatching
the native edit. Copy/Cut compact native encoded output to plain source bytes;
only the paste preview temporarily adds derived formatting. The combined
replacement preview completes before deleting a selection. If preview staging
cannot obtain memory, plain clipboard text can use native paste followed by
slower restyling, with conservative capacity/size checks before deletion. This
path retains clipboard bytes and other files' saved recovery extents; it does
not clear history to obtain space. Native selection/paste layouts remain.
See [edit preview](../../research/markdown/BETAWRITER-EDIT-PREVIEW.md).

Before bottom-row Enter, a bounded native scan can advance the viewport by
complete visual lines. The actual Enter supplies the only redraw. This adapter
copies scanner state into the owned editor descriptor; it is verified on Neo
3.15 with regular/bold/italic/bold-italic faces and forward/reverse selections,
not a dedicated portable set-viewport API. Cold formatting preparation and full
native selection deletion remain separate costs. See
[pre-scroll and paste acceptance](../../research/markdown/BETAWRITER-PRESCROLL-PASTE.md).
Derived styles and an opaque undo journal stay in the native file. Converted
exports and the plain clipboard exclude journal packets and retained deletions.

See [Markdown acceptance](../../research/markdown/BETAWRITER-MARKDOWN.md) and
[pre-insertion formatting](../../research/markdown/BETAWRITER-INCREMENTAL-FORMATTING.md),
with subsequent [typing-cost measurements](../../research/markdown/BETAWRITER-TYPING-COST.md).
Shortcut/layout
preferences remain
subsequent work. Physical off/on, installation/update and
broader font/document-format compatibility retain their own acceptance gates.

## Deterministic acceptance

From the workspace root, use a new output directory per invocation:

```sh
python3 betawise/tests/mame/asneo/check-writer.py --case foundation --output /tmp/writer-foundation
python3 betawise/tests/mame/asneo/check-writer.py --case files --no-build --output /tmp/writer-files
python3 betawise/tests/mame/asneo/check-writer.py --case protected --no-build --output /tmp/writer-protected
python3 betawise/tests/mame/asneo/check-writer.py --case memory --no-build --output /tmp/writer-memory
python3 betawise/tests/mame/asneo/check-writer.py --case viewport --no-build --output /tmp/writer-viewport
python3 betawise/tests/mame/asneo/check-writer.py --case usb --no-build --output /tmp/betawriter-usb
python3 betawise/tests/mame/asneo/check-writer.py --case settings --no-build --output /tmp/betawriter-settings
python3 betawise/tests/mame/asneo/check-writer.py --case manager --no-build --output /tmp/betawriter-manager
```

`--private` tests the private-ID build through the real Applets menu.
`--no-build` reuses an existing binary; build once before concurrent case runs.
`--verify-only /tmp/writer-foundation` rechecks retained source/caret/viewport,
file attributes and exact LCD assertions without rerunning the guest.

The tests operate through native keys. Fixtures use public file/password calls
in a disposable guest, preserving CPU registers and scratch RAM. The pressure
fixture keeps its call stack outside the file heap and reserves 4 KiB of
CPU/scratch state for callback injection. Cursor geometry is checked
before the normal firmware hide call; three identical controller RAM samples
are recorded before restoring cursor state. The canonical local `neo_reader`
and generic bitmap comparator use the independently retained terminal glyph
profile and explicit expected text/selection geometry. Unknown glyphs, bitmap
mismatches and deadlines fail validation. Screenshots and model inference are
not test oracles.

The `stock` case builds a named archive and eight documents in original
AlphaWord. `adopt --session PATH --rebuild-registry` and the corresponding
`rollback` case are explicit **file-compatibility fixtures**, not installer
certification: they replace the image within its original flash slot, preserve
the valid file directory and invalidate only the native A5-init marker. The
ROM then reinitializes applets. Invalidating the directory marker would erase
files and is deliberately not used. ROM reinitialization in this fixture
changes some reservations; this does not
prove preservation of installer-time attributes. Actual updater transactions
remain a separate gate. All RAM/flash changes stay in copies of completed test sessions.

`resume --session PATH` tests a retained-RAM restart of the same writer image;
this is distinct from physical power-button/wake qualification.

Raw RAM/LCD records, file tables/content, bitmaps and logs are disposable test
outputs; retain procedures, fixtures and brief results rather than archiving
raw evidence by default. Shared SDK/runtime code is not
changed by this applet; run the canonical Neo regression when changing it.

See the [foundation acceptance record](../../research/markdown/WRITER-FOUNDATION.md)
for the verified build and remaining qualification limits.

## Find/Replace and portable dialogs

Find/Ctrl-F opens Find, Ctrl-G finds again, and Ctrl-Shift-F opens Find/Replace.
Queries and replacements allow 100 characters. Ctrl-T toggles case sensitivity;
Ctrl-W toggles whole-word matching; Tab switches the fields. Replace All can be
stopped with Escape between replacements. An empty replacement deletes matches.
The clipboard remains unchanged. Each completed replacement is undoable.

File, search and USB status dialogs use common public firmware text/cursor/list calls and
the system dialog font, independently of the selected document font. See the
[portable search implementation and acceptance](../../research/markdown/BETAWRITER-PORTABLE-SEARCH.md)
for target flags, native token findings and reproducible tests.

## Persistent undo and redo

Ctrl-Z undoes; Ctrl-Y or Ctrl-Shift-Z redoes. Each file retains at most 16
transactions within a 16 KiB journal. Adjacent typing/deletion groups, automatic
list/punctuation edits, selection replacement and plain clipboard operations
are captured around the public native editor. Replay restores source, caret,
selection and viewport; Neo styles are derived again. Completed Replace All
matches are individually undoable. File switching and retained-RAM restart
preserve history. Manager writes establish an external replacement barrier;
read-only retrieval and USB Send preserve history.

See [stage 5 design and acceptance](../../research/markdown/BETAWRITER-HISTORY.md)
for the wire format, mutation policies, bounded history, memory-failure behavior
and reproducible randomized/native-key tests. Physical transfer and power-button
qualification remain release gates.


## Relationship to the CoWriter reference

The core editing additions are ported: visible Markdown, list assistance,
smart punctuation, typing over selections and persistent journal undo/redo.
BetaWriter also owns files/workspaces and Find/Replace. This is an implementation
checkpoint rather than complete AlphaWord or CoWriter-environment parity.
CoWriter's session punctuation-toggle commands are not exposed yet; its
Ctrl-Alt-D chord is used for BetaWriter's document deletion. Persistent
shortcut/layout preferences and physical USB/desktop Manager qualification remain subsequent work. Printing remains outside the current
replacement scope. Spelling and thesaurus now use the original installed
providers through the shared word-tool controller. BWJ5 companion history is
not migrated to BWJ6 automatically.


## Spell check and thesaurus

The original SpellCheck (A005) and Thesaurus/Spanish-English (A017) SmartApplets
must be installed. BetaWriter uses their engines and user dictionary, with no
replacement word corpus or private AlphaWord callbacks. Missing/disabled
providers produce notices without changing the document.

| Command | Behavior |
| --- | --- |
| Spell Check | Check the entire current file |
| Ctrl-Spell Check | Check only the selected source range |
| Command-Spell Check | Check the word at the cursor |
| Option-Command-Spell Check | Native protected enable/disable workflow |
| Enter / Ctrl-Enter at suggestions | Replace one / confirm all matching whole words |
| I / Ctrl-I | Ignore one / all occurrences for this session |
| E, C, A | Edit spelling, read-only context, add to native user dictionary |
| Ctrl-T | Thesaurus query, prefilled from the word at the cursor |
| L, A, C in related words | Follow selected word, antonyms/synonyms, categories |
| Enter in related words | Replace original, copy plain word, or look it up |
| Escape | Cancel / return from the current word-tool screen |

Text replacements go through journal transactions and recompute derived styles;
clipboard-only operations and dictionary additions do not become document edits.
The same system-font dialogs work on Neo and AS3000, independently of document
fonts. See [word-tool parity and acceptance](../../research/markdown/BETAWRITER-WORD-TOOLS.md)
for source-range, policy and provider contracts, fixture requirements and tests.


## Font picker

On Neo, **Ctrl-Alt-Command-F** opens BetaWriter's proportional font picker. Up/Down
changes family, Left/Right changes size, and Home/End selects the first/last
family. Changing family chooses the closest available line count, preferring
larger letters on a tie. Enter applies the choice; Escape cancels browsing.
The picker stays readable regardless of the document font's size.

BetaWriter captures the existing ROM font preference on its first editor
initialization, then manages an independent applet-wide choice. Later ROM font
changes do not affect it. The choice is retained across workspaces, focus changes
and ordinary power cycles. There is no S action or follow-system mode.

Provider IDs are retained rather than installed slots. An unavailable provider
uses the built-in normal font as a stable fallback, retaining its identity so
the chosen provider can return when available again. The owned picker uses the
public editor font API; it does not change the ROM's shared preference.

This is the usual Neo font-selection chord, routed to BetaWriter's owned picker.
Ctrl-Alt-F is not a second binding.

AS3000 has a fixed character display. Ctrl-Alt-Command-F explains that limitation using
its native system-font dialog; there are no ineffective font-size choices.

See [font-picker acceptance](../../research/markdown/BETAWRITER-FONTS.md) for
asset-backed bitmap checks, lifecycle tests and reproduction instructions.
