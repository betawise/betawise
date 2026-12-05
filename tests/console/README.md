# Basic console prototype

Betawise character streams parse a small VT100 subset before calling the existing
display backend. This is per-applet code, not a ROM syscall hook. No formatter
resolver is used. ROM `printf`, `fprintf`, and scanning functions keep their
original paths; mixing their screen output with terminal streams is discouraged.

## Linking and state

Native display APIs (`ClearScreen`, `SetCursor`, `GetCursorPos`,
`PutStringCentered`, `PutString`) and `CallSysInt` use firmware behavior without
linking the SDK terminal renderer. `FormatInt32` and `ConsoleKeySequence` also
require no persistent SDK state. Standard console stream APIs link the renderer
automatically. Output links the escape parser/reply queue; blocking input also
links a separate key-sequence buffer. No runtime allocation or registration is
needed. The default message wrapper calls weak native/no-op implementations;
linked terminal modules replace them with their normal lifecycle handlers.

For native-only applets that intentionally need the SDK font selection and
scrolling behavior, put `OS3K_TERMINAL = 1` before `include ../../Makefile.common`
in the applet Makefile, or pass `OS3K_TERMINAL=1` to make. This retains the
renderer without forcing the escape parser or blocking-input buffer. Rebuilding
is required; this changes default font/coordinate behavior for native-only apps.
Apps overriding `BwProcessMessage` still own their lifecycle dispatch.
Apps selecting minimal startup must choose `OS3K_CRT=full` before adding
terminal support, because it introduces applet RAM.

On the native 68000 ABI, the renderer state is 20 bytes, output parser state is
42 bytes and blocking-input state is 10 bytes. The linker rounds the complete
applet RAM request to four bytes: output-only terminal apps therefore use 64
bytes, and input/output terminal apps use 72 bytes before app-defined state.
All integer fields in those states are bytes or 16-bit words. Font pointers are
32-bit; screen width needs 16 bits for 264 pixels, scroll arithmetic is signed,
and escape parameters support values through 999. Firmware output parameters
remain 32-bit where required by the ABI; narrowing those buffers would corrupt
memory. The hardware cursor structure is firmware-owned and must retain its
native field layout.

`python3 betawise/tests/console/check-link.py` builds 11 isolated applets
covering full/minimal startup, native APIs, an 80 KB ROM constant, formatting,
key translation, explicit renderer selection, output and input. It checks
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

## Supported behavior

- `putchar`, `fputc(stdout)`, `puts`, and `fputs(stdout)` share persistent escape
  state across calls. Other output tokens retain ROM behavior.
- Printable bytes, CR, LF, BS, bell, and non-destructive eight-column tabs.
- CSI `A/B/C/D` moves the cursor with a default distance of one, clamped to the
  screen. CSI `H/f` sets one-based row/column, with omitted/zero values meaning 1.
- CSI `J/K` erases the display/line with modes 0, 1, and 2, preserving the cursor.
  `ESC [ 2 J` does not home the cursor: send `ESC [ H` separately.
- CSI `6n` queues `ESC [ row ; column R` for stdin. `ConsoleReadPending()` lets
  event-driven applets retrieve these replies without blocking on physical keys.
- `getchar`, `getc(stdin)`, and `fgetc(stdin)` read unsigned bytes without echo.
  Arrow keys generate normal-mode CSI A/B/C/D; ASCII Ctrl characters are encoded.
  Existing MicroPython Home/End/Delete sequences are retained. Key releases are
  ignored and the Applets key retains its system behavior.
- `fgets` reads at most size-1 bytes and NUL terminates; it retains the first CR
  or LF, does no editing/echo, and treats input escape sequences as bytes.

This deliberately retains Betawise's cooked LF (implicit carriage return),
backspace wrapping, and `puts` without an implicit newline. It is not a complete
VT100 or POSIX terminal. CSI motion stops at the screen edges; multirow
line-editor reflow is not implemented. Inverse video/SGR, application cursor mode, terminal
identification, screen-size queries, scroll regions, alternate screens, and
additional escape families are not implemented. Unsupported CSI sequences are
consumed without rendering; overlong or excess parameters are discarded through
the final byte. Cursor replies have a bounded 32-byte queue; a new reply is
ignored if there is insufficient room. Focus acquisition resets parser and
queued input/replies. The physical-key sequence already being read finishes
before a subsequent cursor report is delivered.

DebugTool retains puts/putchar: formatted hex/address strings contain no ESC,
and its glyph path substitutes controls before writing them. Its arrow keys
already use physical MSG_KEY events. File Manager uses direct display/event APIs. Logo's split
text/graphics UI and runtime are unchanged. MicroPython emits terminal cursor
and erase controls and passes ESC output through; it retains its event-driven
REPL and unsupported blocking Python stdin. Upstream readline's VT100 helpers
use snprintf/vsnprintf from shared/libc/printf.c, reusing mp_vprintf. Its overlapping
stdout functions have private build-local names and are discarded when unused,
so the SDK output HAL cannot recurse through upstream putchar.

## Checks

Run from the workspace root:

```sh
bash betawise/tests/console/check.sh
python3 betawise/tests/console/run-rom.py /tmp/betawise-console-rom
make -C betawise/applets/MicroPython -j4
bash betawise/tests/mame/asma3k/check.sh "$PWD/mame/mame" micropython-repl-core
bash betawise/tests/mame/asma3k/check.sh "$PWD/mame/mame" micropython-repl-extra
(cd betawise && python3 tests/mame/asneo/check-repl.py --case terminal)
```

The host test checks split escape sequences, defaults/clamping, partial erases,
malformed sequences, cursor reports, raw fallback streams, key sequences,
Ctrl+Space/NUL, fgets bounds, and focus/reset input behavior. The ROM probe
executes the production parser and renderer after original-ROM boot in MAME,
using disposable RAM/NVRAM and hash-checked AS3000 3.01/Neo 3.15 images. It checks
cursor invariants, position reports through getc, erase, and scroll-then-erase;
snapshots are retained as diagnostics. Neo screen acceptance now uses the
maintained exact-pixel reader and the `terminal` scenario below, rather than
model/human screenshot recognition. These are emulator tests, not physical-hardware
certification. The REPL checks exercise editing/history/control keys and Python
output containing clear/home, absolute positioning, and erase-line sequences.

The DebugTool memory check joins hex columns across rows: adding library state
can move the scratch buffer so an edited sequence spans two display rows.

Validated 2026-11-19: host contracts PASS; production ROM integration PASS on
AS3000 3.01 and Neo 3.15 (RAM/control-flow checks); AS3000 MicroPython core and
extra REPL suites PASS including terminal-output assertions; DebugTool memory
suite PASS. All four MicroPython profiles, DebugTool, File Manager, and unchanged
Logo build successfully. The extra REPL script finishes at frame 21426 on the
50 Hz display (about 429 emulated seconds), so its harness limit is now 480
seconds instead of 420. The two console objects contain 1907 bytes of code and
52 bytes of BSS in the current 68000 build, excluding existing renderer/glue.

Reverification after the Neo reader update adds 11 exact-pixel terminal
assertions in `tests/mame/asneo/check-repl.py --case terminal`. These exercise
Python output on the installed applet with BetaWiseTerminal, using stable
cursor-free captures and exact text/blank-cell regions. They pass without
changing the production console. The native-key harness now maps @ to Shift+2
so the scenario can define its escape-output helper through actual keyboard
input. Cursor-position reports remain covered by the compiled ROM probe, not
by unsupported blocking Python stdin.

The full post-reapply verification passes: all four MicroPython profiles and
SDK/BetaWiseTerminal/DebugTool/File Manager/Logo builds; 14 offline-reader/graphics
unit tests; host console contracts; AS3000 core/extra REPL and DebugTool memory
suites; console and formatter probes on both ROMs; 88 Neo rendered-screen/graphics
assertions (12 baseline, 11 terminal, 65 extended REPL/Logo). Artifacts are under
`/tmp/betawise-reverify-*`. Production code needed no fixes during this pass.
