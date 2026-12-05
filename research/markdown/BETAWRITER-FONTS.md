# BetaWriter owned font picker

Implementation and deterministic acceptance, 2026-12-05. A000 remains the
primary development and acceptance identity on Neo and AS3000.

## Choice and ownership

An owned dialog provides useful family grouping, closest-size navigation,
consistent small-font presentation, and access to both ROM built-ins without
making dialog geometry depend on the document face. BetaWriter reuses the
[shared SDK picker](../syscalls/applet/font-picker.md), rather than implementing
another font catalog or text engine. The application owns event routing,
confirmation, preference retention and native editor application.

The [ROM font-access audit](../syscalls/applet/font-access.md) found no supported
global-font setter. The stock chooser and selected-font block are private
firmware implementation details. The owned picker therefore applies an
applet-wide override through `TextEditorSetFonts`; it does not write those
addresses, install hooks or synthesize keys to drive a hidden chooser.

| Command | Behavior |
| --- | --- |
| Ctrl-Alt-Command-F | Open the owned picker using the standard Neo shortcut |
| Up/Down | Previous/next family, retaining the desired line count |
| Left/Right | Previous/next available size in that family |
| Home/End | First/last family |
| Enter | Apply the highlighted font |
| Escape | Cancel without applying the browsed choice |

BetaWriter captures the ROM preference once during its first native editor
initialization, resolving an installed provider to its stable ID or recording
the built-in font kind. It then manages its own applet-wide choice. Later ROM
preference changes and font refreshes cannot redefine that choice. There is no
S action or ongoing follow-system mode. Four editor faces are
queried from the enabled installed provider, with the same normal/normal/bold
fallbacks as firmware. Stock providers receive their initialization query first.
Both built-in System 6x16 and System Small 9px are available.

The preference is retained in native applet RAM, which survives normal power
off/on and focus changes. It is not a document file, a new journal packet, or a
Manager setting resource. Applet reinstallation/reset is not a promised
preference migration. Provider IDs, not installed indices or font pointers,
are retained. Every application resolves and validates that identity again;
a missing/disabled provider falls back to the built-in normal font, retaining
its identity for restoration when that provider becomes available again.

AS3000 has no selectable bitmap editor fonts. Its build excludes Neo picker
calls and shows a system-font explanation with Enter/Escape dismissal. The
common shortcut remains safe and does not alter its text or undo history.

## Editor integration and failure handling

`FontMenu.c` owns the preference and picker lifecycle. `DocumentsActivate`
applies the preference after native initialization/refresh, including existing,
new and restored workspaces. Font refreshes also reapply an override while
preserving active Find/word-tool/menu state. Focus loss and USB entry close the
picker. Source caches are invalidated around native layout changes.

Browsing does not apply editor fonts. Confirmation uses one font-application
layout, rather than first laying out with the global font and then the override.
Native layout retains source positions, selection and caret visibility. A
smaller face can move the viewport backwards to show more context; the tests
check this native behavior rather than freezing an obsolete visual offset.

Opening the picker closes the current typing group but does not add an undo
transaction. Tests compare transaction contents/cursors across font operations,
including an existing redo branch. Typed edits and dictionary replacements still
use the existing Markdown-aware journal.

Confirmation refuses insufficient file headroom before invoking native layout,
so the ROM cannot enter its destructive low-memory file recovery path. Failure
restores the previous preference and attempts to restore its editor faces.
Canceling and focus loss do not persist the browsed highlight.

## Reproduction

From the repository root, build the production Neo and AS3000 images before
running tests against matching immutable images:

```sh
make -C applets/BetaWriter
make -C applets/BetaWriter AS3000=1
make -C applets/BetaWriter PRODUCTION=0 # only for the initial-default fixture
python3 tests/fonts/test_font_picker.py
python3 tests/mame/asneo/check-writer.py --case fonts --no-build --output /tmp/bw-fonts
python3 tests/mame/asneo/check-writer.py --case fonts-resume --font sans --session /tmp/bw-fonts --no-build --output /tmp/bw-fonts-resume
python3 tests/mame/asneo/check-writer.py --case fonts-scroll --no-build --output /tmp/bw-fonts-scroll
python3 tests/mame/asneo/check-writer.py --case fonts-system --no-build --output /tmp/bw-fonts-system
python3 tests/mame/asneo/check-writer.py --case fonts-initial --private --no-build --output /tmp/bw-fonts-initial
python3 tests/mame/asneo/check-writer.py --case fonts-wordtools --no-build --output /tmp/bw-fonts-words
python3 tests/mame/asneo/check-writer.py --case fonts-fixed --fixed-font Tiny --no-build --output /tmp/bw-fonts-tiny
python3 tests/mame/asneo/check-writer.py --case fonts-fixed --fixed-font Small --no-build --output /tmp/bw-fonts-small
python3 tests/mame/asneo/check-writer.py --case fonts-no-providers --no-build --output /tmp/bw-fonts-builtins
python3 tests/mame/asneo/check-writer.py --case fonts-usb --styled --no-build --output /tmp/bw-fonts-usb
python3 tests/mame/asma3k/check-writer.py --case fonts --no-build --output /tmp/bw-fonts-as
```

Required local inputs are the pinned ROMs/MAME binaries, sixteen generated
Book/Mono/Sans/Serif fonts and their four-face BDF sources, the five original
Neo Font providers, and the three mutually exclusive Terminal builds. Terminal
Small/Tiny/Medium share A1F0, so the dense fixed variants are tested in separate
sessions, not installed together. The word-tool case also needs the original
Small USA SpellCheck and Thesaurus providers. All sessions use disposable
flash/RAM; the resume test clones only another disposable acceptance session.

The picker reference is independently authored from expected family/size rows
and the pinned ROM small-font bitmap. Document profiles require original-asset
backing for captured glyphs/widths/offsets and compare used custom glyphs with
their source BDF face. Unsupported/mismatched profiles fail. The tests compare
whole bitmap regions using the canonical comparator, normal firmware cursor
hiding, three identical LCD RAM captures and restoration. Cursor/source/gap,
selection, viewport and journal checks are separate from text pixels. No model
vision or screenshot-derived reference generation is used.

Repeat the word-tool, file, search, history, USB Send and Manager suites listed
in [word-tool acceptance](BETAWRITER-WORD-TOOLS.md). The standard Neo foundation
and AS3000 foundation also remain required. Generated captures and logs are
disposable; retain fixtures, procedures and the brief result summary.

The native ELF toolchain stamp rule also needed shell quoting of embedded
apostrophes in linker flags: BetaWriter's `ABSOLUTE(...)` definition exposed
that build failure. The normal build now accepts those existing flags.


## Verified result

Acceptance passed 550 deterministic checkpoints, plus the shared picker host
test (including empty provider sets and navigation bounds):

| Coverage | Checkpoints |
| --- | ---: |
| Neo owned picker, all sixteen proportional fonts and five vendor sizes, built-ins, mixed selections, dialogs, unavailable-provider fallback and memory pressure | 65 |
| Native restart and all eight workspaces | 9 |
| Scrolling/viewport changes and subsequent edits | 7 |
| Legacy shared-preference inheritance | 5 |
| Spelling/thesaurus in an owned mixed-face font | 9 |
| Separate Terminal Tiny and Small sessions | 6 + 6 |
| Only built-ins, no installed providers | 5 |
| Styled USB Send with an owned font override | 18 |
| AS3000 fixed-font notice, dismissal and history | 13 |
| Existing dictionary, source, history, files, search, Send/Manager and AS3000 foundation acceptance | 389 |
| Additional Neo foundation | 18 |

The explicit picker navigation/opening gate remains 300 ms of emulated guest
time; all measured callbacks in the asserted picker states passed it (maximum
290.73 ms). Whole
screen pixels, original font assets/BDF faces and independent cursor/source/
selection/viewport/journal assertions passed. Python compilation, C formatting,
package/header checks and whitespace checks also passed. Both production
packages identify as A000, with no journal test driver; the AS3000 ELF does not
link the Neo picker.

These are emulator/firmware-provider qualifications. Physical Neo/AS3000 and
real-cable desktop Manager qualification remain release work. Raw captures,
bitmaps, logs and temporary font copies are disposable after this summary.


## Standard shortcut and actual scope of the ROM preference

Follow-up review uses the standard Ctrl-Alt-Command-F shortcut for the owned
picker, with no Ctrl-Alt-F alias. Clearing `APPLET_FLAG_ALLOW_FONT_DIALOG`
prevents firmware from opening its stock chooser and allows the real key event
to reach BetaWriter; this is capability selection, not an event-loop hook.

The phrase “system font” means a shared native editing-font preference, not a
system-wide UI theme. In the inventoried Neo headers, only AlphaWord Plus and
AlphaQuiz advertise the firmware font chooser. The hash-checked SDK-stub scan
also finds editor calls in Responder, Wireless File Transfer and Beamer; this
does not prove each visible editor follows that preference at runtime. Form
initialization/handler references appear in AlphaWord among these inventoried
binaries. In particular, [AlphaWord linked files](LINKED-FILES-AND-SHORTCUTS.md)
use `TextForm` for their Ctrl-L view. These are document forms rendered by a ROM
component, not a separate set of globally restyled system menus.

Acceptance setup now selects its document font through BetaWriter's real owned
picker. Stock AlphaWord comparison cases retain their actual stock chooser.
Resumed sessions do not reselect a font, so persistence checks cannot silently
repair a lost preference. The policy test checks that S is ignored and refreshes preserve the chosen
font. The separate initial-default test uses the actual stock AlphaWord chooser
before first focus and again afterward, verifying capture-once semantics.


The shortcut follow-up passed 110 focused checkpoints: Neo foundation (18),
owned picker (65), native restart/all workspaces (9), legacy inheritance (5),
and AS3000 fixed-font handling (13). The first picker checkpoint also sends the
old three-modifier chord and verifies it does not open the font picker or edit
the source. The full 550-checkpoint result above records the preceding font
implementation acceptance; these focused runs qualify the binding change.


## Independent choice and initial-default acceptance

The S option and follow-system state were removed. First application captures
the native editor's ROM-selected font once; every later initialization or
refresh reapplies the saved choice. Fallback is the fixed built-in normal font,
so an unavailable provider cannot introduce a new dependency on shared settings.

The initial-default fixture is the sole private-ID exception to A000 acceptance:
original AlphaWord first selects a non-default ROM font, then launches the same
BetaWriter code as FF60. It subsequently changes the shared preference through
AlphaWord and returns to BetaWriter. No injected font state or private ROM setter
is used. Other acceptance cases retain A000 as their target.


The independent-choice follow-up passed 230 deterministic checkpoints: A000
picker/mixed-font matrix (65), restart/all workspaces (9), S rejection and
refresh independence (6), scrolling (7), no providers (5), dense Terminal
variants (6+6), native editor foundation (18), dictionary workflows in the
chosen font (9), styled USB Send (18), spelling regression (64), AS3000 font
handling (13), and the original-AlphaWord initial-default fixture (4).
Formatting, Python compilation and whitespace checks also passed. The original
550-checkpoint run and shortcut follow-up above remain historical results for
the preceding implementation; this run qualifies the independent-choice policy.
