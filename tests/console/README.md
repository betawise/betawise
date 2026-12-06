# Basic console prototype

Betawise character streams use the font/scrolling display backend directly.
The unused VT100 output parser has been removed; it remains in Git history if
a future Terminal applet needs it. ROM `printf`, `fprintf`, and scanning functions
keep their original paths; mixing ROM output with SDK font rendering is discouraged.

## Linking and state

Native display APIs (`ClearScreen`, `SetCursor`, `GetCursorPos`,
`PutStringCentered`, `PutString`) and `CallSysInt` use firmware behavior without
linking the SDK terminal renderer. `FormatInt32` and `ConsoleKeySequence` also
require no persistent SDK state. Standard console stream APIs link the renderer
automatically. Output links only the renderer; blocking input
links only its separate key-sequence buffer. No runtime allocation or registration is
needed. The default message wrapper calls weak native/no-op implementations;
linked terminal modules replace them with their normal lifecycle handlers.

For native-only applets that intentionally need the SDK font selection and
scrolling behavior, put `OS3K_TERMINAL = 1` before `include ../../Makefile.common`
in the applet Makefile, or pass `OS3K_TERMINAL=1` to make. This retains the
renderer without forcing a blocking-input buffer. Rebuilding
is required; this changes default font/coordinate behavior for native-only apps.
Apps overriding `BwProcessMessage` still own their lifecycle dispatch.
Apps selecting minimal startup must choose `OS3K_CRT=full` before adding
terminal support, because it introduces applet RAM.

On the native 68000 ABI, the renderer state is 20 bytes and blocking-input
state is 10 bytes. The linker rounds the complete
applet RAM request to four bytes: ordinary output uses 20 bytes,
input alone uses 12 bytes, and input/output uses 32 bytes before app-defined
state.
All integer fields in those states are bytes or 16-bit words. Font pointers are
32-bit; screen width needs 16 bits for 264 pixels, scroll arithmetic is signed,
and row/column counts fit in bytes. Firmware output parameters
remain 32-bit where required by the ABI; narrowing those buffers would corrupt
memory. The hardware cursor structure is firmware-owned and must retain its
native field layout.

`python3 betawise/tests/console/check-link.py` builds 11 isolated applets
covering full/minimal startup, native APIs, an 80 KB ROM constant, formatting,
key translation, explicit renderer selection, ordinary output and input. It checks
header RAM/flash sizes and the presence of state and strong lifecycle hooks.
Minimal startup is selected explicitly with `OS3K_CRT = minimal` before the
common Makefile include; an ordinary script assertion rejects applet RAM.

The full CRT is 100 linked bytes in the empty-app build (previously 130).
It uses word copy/clear loops, continues clearing from the data destination,
saves only A2 and rebases pointers inline. The exhausted copy counter supplies
zero for BSS stores, avoiding the 68000 CLR read-before-write cycle. The fixup
table uses a checked signed-word LEA. Counters remain 32-bit. Empty apps use
318 flash bytes with full startup or 218 with minimal startup. Hello World
selects minimal startup and uses 272 bytes (372 with full startup); both
request zero applet RAM. Stack and firmware state are separate.

MicroPython and Logo reserve their private arenas as ordinary four-byte-aligned
BSS arrays. The generic SDK has no heap section or heap-boundary symbols.
The far-RAM fixture orders ordinary BSS padding before its target and asserts
the resulting displacement.

The terminal focus handler explicitly looks up font provider applet `0xA1F0`
and requests `MSG_FONT_GET_NORMAL`. That discovery code is live whenever the
terminal renderer is selected. The font-picker UI is a separate module and
is not linked into these apps; the font provider's bitmap data remains in its
own installed applet. Link checks assert that distinction.

Validation on 2026-12-05: all 11 link cases, host console contracts and
`make -C betawise check` passed (39 native tests, one skipped, plus ABI/runtime/
QEMU checks). CRT execution covered seven storage cases, two relocated image
copies, word-aligned RAM bases, canary bytes, INIT/focus behavior and a BSS
larger than 128 KiB. All four MicroPython wrapper builds passed; their arenas
and Logo's arena were verified as four-byte-aligned NOBITS BSS, with the old
heap-boundary symbols absent. The far-RAM execution tests verify the target
displacement after ordinary BSS padding. Four minimal-CRT rejection cases cover BSS scalars and arenas, initialized
data and SDK terminal state. Hello World was rebuilt while
switching full, terminal-enabled full and minimal selections.

Before the final instruction-level CRT follow-up,
`python3 betawise/tests/mame/asneo/check.py` passed all nine extra-variant Neo
suites (91 offline assertions), including Logo graphics. The 100-byte CRT
follow-up passed `check.py --baseline-only` (12 offline startup assertions).
Both runs used disposable flash/RAM and local deterministic readers. `make -C betawise/applets -j1`
passed; an earlier `-j2` run encountered missing/truncated MicroPython generated
files. Raw captures and logs were discarded after this summary.

## Ordinary console and readline

`putchar`, `fputc(stdout)`, `puts`, and `fputs(stdout)` draw through the selected
font and scrolling renderer. CR, cooked LF (implicit CR), wrapping backspace,
bell and non-destructive eight-column tabs are supported. `puts` retains its
historical behavior without an implicit newline. Other stream tokens use ROM
behavior. Escape sequences do not move the cursor or erase the screen.

`getchar`, `getc(stdin)`, and `fgetc(stdin)` read unsigned, un-echoed keyboard
bytes. The stateless `ConsoleKeySequence` helper encodes arrows/Home/End/Delete
and ASCII Ctrl characters for consumers such as readline. `fgets` retains CR/LF
and does no editing. Input does not read a terminal reply queue.

MicroPython supplies direct port callbacks in `readline_display.c` with
`MICROPY_HAL_HAS_VT100=0`. Cursor-back crosses physical rows using the renderer's
backspace semantics. Tail erasing writes exactly the requested character count
and returns to the starting cursor, including across wrapped rows. The upstream
readline source is unchanged. This is visible-row editing, not a scrollback
window for a single draft taller than the display. Raw/paste modes and
event-driven input remain in place. Python output is plain console text, and protocol-only control bytes are
not drawn. Blocking Python stdin remains unsupported.

DebugTool and Logo retain their ordinary character streams without parser
state. File Manager remains on direct display/event APIs.

## Checks

Run from the workspace root:

```sh
bash betawise/tests/console/check.sh
make -C betawise/applets/MicroPython -j1
bash betawise/tests/mame/asma3k/check.sh "$PWD/mame/mame" micropython-repl-core
bash betawise/tests/mame/asma3k/check.sh "$PWD/mame/mame" micropython-repl-extra
(cd betawise && python3 tests/mame/asneo/check-repl.py --case wrapped-editing)
```

Host checks exercise ordinary streams, keyboard encoding, and the direct
adapter's exact-count erasing and deferred-wrap behavior. Link checks reject
parser symbols/state in ordinary I/O fixtures. Neo acceptance reads controller
DDRAM/flags with the maintained local reader, requiring three identical
cursor-free samples and explicit expected text. These are emulator tests, not
physical-device certification.

The DebugTool memory check joins hex columns across rows: adding library state
can move the scratch buffer so an edited sequence spans two display rows.

The new Neo `wrapped-editing` scenario replaces Python-output VT100 assertions
with LCD RAM/cursor assertions for wrapped editing. The parser-only ROM probe
and its runner have been removed with the implementation.

Validation for the adapter (2026-12-05): all four MicroPython builds and
DebugTool/Logo builds pass, with no parser symbols/state in their images.
`make check` passed (39 native tests, one skipped, plus ABI/runtime/QEMU checks),
as did 30 Neo reader/graphics unit tests. AS3000 core/extra REPL and DebugTool
memory suites pass; Neo core wrapped-editing and editing pass 18 LCD RAM
assertions plus independent cursor probes. After removing the parser entirely, the host stream/adapter checks and all 11
isolated SDK link fixtures also pass. Generated
run evidence is disposable; these commands and expectations reproduce checks.
