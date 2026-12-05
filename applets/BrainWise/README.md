# BrainWise

Native Neo learning games: Math Defense and Number Hunt. Choose what to practice;
there is no required course sequence. The applet owns its infix renderer for
now. No vendor code, TeX engine, host service or additional font applet is used.
Applet ID: `0xA1B2` in Betawise's assigned block. Neo graphics and a separate AS3000 text build.

## Math Defense

The launcher uses the small system font, a scrolling practice list and a large
operation preview. Up/Down selects a topic; Left/Right selects its level. Tab
cycles practice, level, Start and Game controls. The Game selector switches between Defense and Number Hunt. Number keys do not select
topics. Enter starts from any control; Space activates Start. During play,
type an answer: a complete match immediately fires, with no Enter or target
selection and no prefix highlighting. Backspace corrects incomplete entry.
Space or Escape pauses; Space resumes; Escape from pause returns to practice
selection. Enter retries after losing the base. Settings survive a game/menu
round trip in RAM; no settings, scores or progress are written to user files.

The left 54 pixels contain health, score and the shared answer field. The
remaining 210 pixels use all 64 rows for approaching problems. Basic arithmetic
uses four lanes; division, fractions, powers and mixed practice use three, leaving
room for stacked fractions and nested exponents. Each lane holds one enemy.
Correct answers earn 10/20/30 points. Three impacts end the game. An impossible
answer prefix flashes only the answer box and locks firing for 550 ms; input
during the cooldown is discarded. New enemies arrive at three-second intervals.

| Topic | Starter | Standard | Challenge |
| --- | --- | --- | --- |
| Addition | Operands 1–9 | 1–12 | 1–99 |
| Subtraction | Nonnegative results, operands 1–9 | 1–12 | 1–99 |
| Multiplication | Factors 1–9 | 1–12 | 2–20 |
| Division | Exact quotient 1–9, divisor 1–9 | 1–12 | 1–99 |
| Fractions | Evaluate a whole-valued fraction | Add fractions with a shared denominator | Multiply a fraction by an integer |
| Powers | Bases 2–5, exponents 2–3 | Bases 2–6, exponents 2–4 | Nested powers and powers of powers |
| Mixed | Random topics at Starter | Random topics at Standard | Random topics at Challenge |

Movement speeds are 1 pixel per 180/120/80 ms. All initial answers are integers
0–9999, including fraction questions. Fractional/decimal answer input, negative
answers, multiplayer, saved high scores and progressive campaigns are
not implemented. This is an initial playable foundation, not a full curriculum.

### Auto-zap rules

Active answers are both distinct and prefix-free: `6` and `64` cannot coexist.
The generator retries conflicting candidates, leaving a slot empty if needed.
It also avoids introducing a new answer conflicting with partially typed input.
Consequently every completed answer identifies exactly one enemy. When that
enemy is removed, its lane is cleared and a brief beam is drawn from the base.
If the enemy carrying a partial answer hits the base, that partial input is
discarded. Pause and focus loss freeze the game; focus return requires resume.

## Number Hunt

Choose Number Hunt under Game. The 6x3 grid contains expressions; the left
sidebar shows the target value. Move with arrows and collect a matching cell
with Space or Enter. Correct selections earn 10/20/30 points; a wrong cell
costs one of three lives. Collect every cell equal to the target to start a
new board. Escape pauses; Space resumes and Escape from pause returns to the
practice menu. Enter retries after losing all lives.

All practice topics and levels are shared with Defense. Fractions and nested
powers use the same renderer and must fit the 33x19 cell interior. Candidates
are retried with a bounded, same-topic simple example if the retry limit is
reached. Every board has at least one target match. Duplicate answers are
allowed here, unlike Defense's prefix-free targeting.

The seed, collected-cell mask, cursor and target survive focus changes. Its
18 expression records occupy 504 borrowed bytes; rebuilding from the seed
restores the board without changing progress. Rendering uses stack bands,
without a second bitmap cache or screen buffer. Paused boards and modal state
are reconstructed on focus/refresh; gameplay does no idle redraws.

```sh
python3 applets/BrainWise/tests/hunt.py
python3 applets/BrainWise/tests/native.py --hunt
```

Host validation checks 210 boards / 3,780 expressions across all topics and
levels, independent arithmetic and full-screen pixels, cursor bounds, wrong
choices, scoring, round completion, loss, pause and cache replacement. Native
acceptance adds selection, correct/wrong collections, an AlphaWord round trip,
refresh recovery and resume, with exact independently composed screen pixels.

## Infix renderer

Accepted input: decimal integer literals, spaces, `+ - * / ^`, unary minus and
parentheses. Powers associate to the right and bind above unary minus:
`2^3^2 = 512`, `(2^3)^2 = 64`, `-2^2 = -4`. A slash produces a stacked fraction;
an asterisk produces a multiplication cross. Explicit parentheses are retained.
The renderer has its own original 5x7 normal and 3x5 script glyphs. UI text uses
proportional spacing and mixed case, with graphical hearts for health and small
Points/Answer labels. All numerals retain fixed advances for stable layout.
Mathematical operators share an axis with fraction rules, and parentheses
stretch to enclose the full height of their contents, including powers. Nested
scripts retain the readable minimum size rather than shrinking repeatedly.

`bw_parse` accepts a short infix string and performs bounded exact rational
evaluation and pixel measurement. The caller does not construct expression
objects. Internal fixed nodes retain grouping and layout for the subsequent
draw. There is no heap allocation. Invalid syntax, division by zero, unsupported
operators, excessive depth and arithmetic beyond the documented limits return
failure rather than guessed output. Exponents are integers 0–12; zero to the
zero power is rejected. Intermediate reduced rational components are limited
to 1,000,000; some large canceling expressions are deliberately rejected.
Generated problems are accepted only if their measured bitmap fits the lane.

There are four selectable sprite backends, all sharing question generation and
pixel geometry:

| `SPRITES` | Movement | Static RAM |
| --- | --- | ---: |
| `dialog` (default) | Cache sprites in borrowed ordinary-dialog tables | 432 bytes |
| `cached` | Redraw applet-owned spawn-time cached bitmaps | 992 bytes |
| `expression` | Parse/layout/rasterize each sprite into stack storage | 416 bytes |
| `screen` | Capture each old sprite from the LCD into stack storage and move it | 416 bytes |

Dialog mode stores four 48x24 bitmap slots (576 bytes) in the SDK's borrowed
896-byte ordinary-dialog table span. Only four pointers (16 bytes) live in A5;
the game state remains applet-owned. It reacquires the tables and rebuilds all
live sprites on focus/refresh, and clears pointers on focus loss. Ordinary dialog item count stays
zero while cache bytes occupy the tables. Do not call native dialogs while
using the cache: suspend it first, then reacquire/rebuild after return.

Cached mode reserves the same four slots in A5. Expression and screen modes
omit both caches and their pointers. All modes erase changed regions, redraw active sprites,
and draw the beam last. Overlapping leftward movement erases only the exposed
right strip. The beam stops before any live sprite rectangle, keeping screen
captures free of beam pixels. New sprites and full refreshes in screen mode
render from expressions. Screen mode requires the Neo 3.15 extended raster API;
the applet rejects unsupported firmware in that build.

The presenter retains previous rectangles and UI values. Stationary frames
perform no LCD writes. Health, points and answer updates repaint their own
regions. Menu, focus and modal transitions repaint in eight-row bands using a
264-byte stack buffer. No build uses a global full-screen bitmap. Expression
mode additionally uses a 144-byte temporary sprite bitmap and bounded layout
workspace during movement; screen mode needs the sprite-sized capture buffer.
The math renderer is independent of ROM font selection. The launcher reads the
small ROM font descriptor, with an embedded-font fallback if unavailable.
The physical 65th diagnostic row is left blank. Firmware handles normal applet
switching; the applet does not touch LCD controller registers.

## Build and validation

From the repository root:

```sh
make -C applets/BrainWise
# Alternatives: add SPRITES=cached, SPRITES=expression or SPRITES=screen
make -C applets/BrainWise check
python3 applets/BrainWise/tests/native.py
```

Default Neo output: `applets/BrainWise/build/BrainWise.OS3KApp`.
For AS3000 use `make -C applets/BrainWise PLATFORM=as3000`, producing
`build/as3000/BrainWise.OS3KApp`. Alternatives go in
`build/cached`, `build/expression` or `build/screen`; these share the applet ID, so install only
one at a time. The normal applet directory
build discovers BrainWise automatically. The host check exercises all four backends and covers exact rational
arithmetic, independently specified power/fraction pixels, 6,300 generated
questions across all 21 topic/level combinations, prefix-free live boards,
auto-zap, cooldown and pause state. An LCD test double checks 320 incremental
frames against an independent Python compositor, including idle write
suppression, two-pixel and nonoverlapping moves, beams and modal recovery. Native acceptance installs the packaged
image beside AlphaWord in fresh disposable flash/RAM and drives matrix keys.
It checks full-panel pixels using an independent Python layout/compositor and
the fixed glyph assets, plus controller flags and cursor hide/restore. Graphics
never use terminal decoding or model vision. Test records are temporary by
default; `--output DIR` retains an explicitly requested diagnostic run.

Native prerequisites: Pillow, `mame/neodiag`, the workspace's Neo 3.15 ROM inputs
under `Ghidra/Alphasmart Neo/SmartApplets`, and the configured OS3K toolchain.
No user's saved emulator state or device session is used. For manual play:

```sh
python3 applets/BrainWise/tests/native.py --prepare-only
```

This prints a command for a disposable interactive session. Open Applets and
select BrainWise. The script itself does not open a GUI.

To export actual, validated emulator LCD pixels for the practice menu and
populated four-lane addition and three-lane powers/fractions games, use `tests/native.py --screenshots DIR`.
Exports include native 264x65 PNGs and nearest-neighbor 4x enlargements; these
come from captured LCD RAM, not from the expected reference images.

## AS3000 text build

AS3000's native DrawBitmap entry is a no-op, so its separate build uses the
40x4 character display through ordinary ROM text calls. It has no Neo-required
header flag. Install only the image for your device; the two variants share
applet ID A1B2. The published default remains the Neo build.

Both games share practice choices, scoring and arithmetic. Defense has three
text lanes below a status row. Number Hunt uses a 4x3 board; expressions are
limited to seven characters inside nine-character bracketed cells. Fractions
and powers use their infix spelling, including nested powers and parentheses.
Menu navigation and game controls are the same as the Neo build.

Defense disables idle sleep while timed play is active, preserving and
restoring the firmware's previous sleep policy on pause or focus loss. Static
Hunt boards can sleep normally. Last-rendered text occupies 160 bytes at the
tail of borrowed foreground storage, separate from Hunt's 336 bytes of cell
records. Focus/refresh reacquires the area, reconstructs records and forces a
redraw. No whole-screen text cache is added to A5. Current applet RAM: 416 bytes.

```sh
make -C applets/BrainWise PLATFORM=as3000
python3 applets/BrainWise/tests/as3000.py
```

Validation on original AS3000 System 3.01: 29 native-key checkpoints pass exact
independently composed DDRAM text, three identical samples, cursor geometry,
production cursor hiding and controller display/cursor/blink/shift flags.
The AS3000 model sweep additionally verifies 210 boards / 2,520 cells across
all 21 topic/level combinations, including the seven-character fit limit.
Native coverage includes three moving power/fraction lanes, auto-zap, pause/resume,
12-cell Hunt navigation, correct/wrong choices, loss/retry, Applets return,
refresh after cache replacement, and switching back to Defense. Tests use
fresh disposable flash/RAM and delete raw records by default. Physical device
performance and other AS3000 firmware images have not been qualified.

## MathFacts ROM investigation

The vendor offline applet contains its own font-aware bitmap layout code. A
static trace of `mathfactsoffline.os3kapp` shows font queries (system/small font),
glyph width/offset lookup and ordinary DrawBitmap (`A048`) / RasterOp (`A04C`)
calls. No general-purpose ROM math/fraction formatter was identified. This is
not a complete inventory of every ROM entry point, and BrainWise copies no
vendor rendering code or assets. Its own infix renderer remains self-contained.

To reproduce the static inspection, disassemble the original vendor binary:

```sh
m68k-linux-gnu-objdump -D -b binary -m m68k:68020 \
  '../Ghidra/Alphasmart Neo/SmartApplets/mathfactsoffline.os3kapp'
```

Applet-relative offsets: `0xA61C` is the `A048` bitmap stub, `0xA61E` the
`A04C` raster stub, and `0xA0DE` begins the font/glyph positioning helper
(reading font offsets and widths and invoking the bitmap stub). Its callers
in the `0x51xx`–`0x63xx` drawing region position bitmaps and raster rules;
`0xA5xx` initialization obtains ROM font descriptors. No vendor pixels were
used as an automated oracle.

Validation on 2026-12-05: all four host suites passed (6,300 questions / 21
combinations and 320 incremental frames each). The borrowing helper executed
against original Neo 3.01/3.15 ROMs, checking pointer, capacity, zero item count,
reacquisition, bounds and SP; AS3000 also returns its 896-byte ordinary-dialog table span. This low-level
fixture is separate from native focus testing.

```sh
python3 tests/dialog/check.py
python3 applets/BrainWise/tests/switching.py
```

The switching test passes 33 checkpoints in each of two independent fresh Neo
3.15 sessions (owned-cache baseline and borrowed-cache test). Native keys switch
to AlphaWord and back, then MathFacts Offline and back twice; game state and
reconstructed caches pass exact independent pixel checks. MathFacts' own screens
match the non-borrowing baseline exactly, with three stable LCD samples and
cursor hide/restore. Its startup font-dialog object exists while active and is
released on return. A test-only full cache overwrite followed by production
MSG_REFRESH verifies recovery. It does not certify every vendor screen or
arbitrary asynchronous firmware operations.

With both games, default Neo applet RAM is 432 bytes versus 992 for owned sprite caches: a net saving
of 560 bytes after adding four pointers. Bounded stack workspace is additional.
Custom glyph tables remain 534 bytes in flash plus the seven-byte heart icon.
No full-screen bitmap is moved onto the stack.

Physical-device gameplay and multiplayer have not been qualified.

## Source organization and performance

- `AS3000Display.c/.h`: character presentation and borrowed text cache.
- `NumberHunt.c/.h`: deterministic grid generation, collection and rendering.
- `PracticeMenu.c/.h`: small-font launcher, selectors and operation previews.
- `MathDefense.c/.h`: question generation, targeting and game state.
- `MathDefenseDisplay.c/.h`: sprite movement, beam layering and LCD presentation.
- `MathExpression.c/.h`: infix parsing, exact answers and math layout.
- `Pixels.c/.h`: pixel canvas, glyphs and UI primitives.
- `BrainWise.c`: applet lifecycle and native keyboard dispatch.

See [the reproducible sprite benchmark](tests/BENCHMARK.md) for the measured
CPU/RAM tradeoff, fixture expressions and firmware scope. Run it with:

```sh
python3 applets/BrainWise/tests/benchmark.py
```

The public 8 KiB scratch arena is verified on Neo 3.15, not Neo 3.01. It is
borrowed shared storage, without a preservation guarantee across applet switches
or firmware dialogs. A future cache backend can use it and rebuild on focus or
refresh, while keeping game state in applet RAM. No current backend uses that
arena or the firmware's private SaveScreen snapshot buffer. The default instead
borrows the smaller ordinary-dialog item tables on both qualified Neo ROMs.
