# BrainWise

Native Neo and AS3000 learning games: Math Defender, Number Hunter, Word Defense,
and Word Hunter. Choose what to practice;
there is no required course sequence. The applet owns its infix renderer for
now. No vendor code or vocabulary is bundled; the renderer needs no TeX engine,
host service or additional font applet.
Applet ID: `0xA1B2` in Betawise's assigned block. Neo graphics and a separate AS3000 text build.

## Word Defense and Word Hunter

Select either word game under Game, then choose Built-in or Thesaurus under
Words. Word Defense has three lanes on both machines. Words advance by one
whole character column every 1000/700/450 ms at Starter/Standard/Challenge,
accelerating through nine pace tiers as waves finish. They remain stationary
between steps. Completing a word fires immediately, without Enter.
Each wave contains at most ten distinct words. A word is spent when it spawns,
including if it later reaches the base; it cannot be recycled within that wave.
Short groups end early and skip the boss. Full ten-word waves offer a timed,
large single-word boss when an unused word of at least six letters remains.
Defeating it awards a bonus; a timeout costs one life. Both Defenders share
the procedural robot artwork, core title, countdown bar and beam presentation. After the last explosion,
a 1.5-second Wave complete card names the next wave and its group, using the
installed Thesaurus heading when available. Enter starts it immediately. Score
and lives carry forward. Normal spawns choose a random free lane. The Wave
counter continues past nine even though the pace caps there. A different group
is preferred when the installed source provides more than one choice.
Spawn selection prefers different initial letters and always excludes duplicate
or complete-word prefix pairs such as `at`/`atom`. When a theme has too few
initials, multiple matching prefixes can be highlighted until typing resolves
them. New spawns cannot take over an existing input prefix.

Word Defense uses Math Defender's left status panel, hearts, three cannons and
short firing beams. A completed word freezes in place for the same four-frame,
320 ms XOR explosion as Math Defender. The laser hits its left edge during the
first 160 ms; the word disappears only when the burst finishes. Exploding words
cannot move, damage the base, be targeted again or have their lanes reused.
AS3000 shows the word followed by `*`, `+` and `.` as a character-mode burst.

There is no bottom typing bar or separate input echo. Neo inverts the correct
prefix on the target; AS3000 uppercases it. Wrong letters are ignored and trigger
three outline pulses, 60 ms on / 60 ms off, around matching targets. AS3000 uses
brackets for the pulses. The prefix highlight stays readable throughout and
correct typing continues during the animation. Backspace optionally removes an
accepted letter; it is never required to recover from a wrong letter. Escape
pauses; Space pauses when input is empty and resumes from pause. Escape from
pause returns to the menu; Enter retries after three impacts. Input for a target
that reaches the edge is discarded.

Word Defense also offers Home Row, Letters, Numbers, Symbols and Mixed Keys
practice. Levels select single keys, pairs or triples; home-row Starter omits
G/H, and Letters Starter uses lowercase only. Other letter levels include both
cases. These drills preserve case and skip bosses. Space and control keys are
reserved for game controls. Printable punctuation has native bitmap glyphs.

Word Hunter is an untimed 3×3 board: find the three synonyms for the Like clue.
Arrows move, Space/Enter collects, and collecting every match starts a new
group. Wrong choices cost a life and show feedback. It uses the same pause,
retry and focus rules. Level changes collection points; the synonym domain is
unchanged. The built-in vocabulary consists of six original, narrow synonym
groups. Defense mixes these words; Hunter draws a group and unrelated decoys.

The optional English Small/Large USA Thesaurus is read through its installed
service (`0xA017`), with dynamic group counts and bounded random enumeration.
Only distinct alphabetic words of 2–10 letters are used, normalized to lowercase;
phrases, punctuation, non-ASCII words, truncated replies and small groups are
rejected. At most 24 suitable words are copied for a Defense wave; Hunter uses
three group mates and six distinct decoys. Hunter checks decoys against all
returned groups for the clue, avoiding synonyms from another sense. Ambiguous
or failed lookups reject the decoy; bounded exhaustion selects a built-in board.
Missing, unsupported or unsuitable providers are explicitly labeled Fallback.
Spanish-to-English providers are excluded. No vendor vocabulary is bundled or
written to user files. A provider is queried only when a match, Defense wave or Hunter board starts.

Word game state occupies applet-owned RAM and survives focus changes. Neo draws
changed states through a 264-byte borrowed drawing band; it does not
retain a framebuffer, scroll the LCD or busy-wait. Defense uses one-shot timers;
Hunter sleeps while static. AS3000 retains the existing borrowed text cache.

```sh
python3 applets/BrainWise/tests/words.py
python3 applets/BrainWise/tests/native.py --words
python3 applets/BrainWise/tests/native.py --words --thesaurus
python3 applets/BrainWise/tests/as3000.py --words
python3 applets/BrainWise/tests/as3000.py --words --thesaurus
```

Native provider tests require the original local Small USA Thesaurus for the
respective machine, alongside the firmware inputs documented by those runners.
They install it into disposable sessions only. Generated captures/logs are
deleted by default; `--output DIR` retains an explicit diagnostic run. Tests
use independently composed complete Neo pixels or exact AS3000 character rows,
native input, and separate cursor/controller/lifecycle assertions. The host
suite covers 240 provider/activity/level/seed combinations, malformed vocabulary,
prefix collisions, editable mistakes, loss/retry and synonym round completion.
Infrared multiplayer and physical-panel readability remain future work.

Validation on 2026-12-05: 240 word-game host cases, 120 key-drill cases and the
6,300-question / 320-frame math host regression passed. Native checks passed
for 38 Neo and 37 AS3000 checkpoints with Thesaurus, including
wrong-letter pulses, automatic expiry and continued typing without Backspace.
The host suite also checks all six pulse phases, all four explosion frames,
simultaneous explosions, frozen/untargetable solved words and animation wakeups.
Key-drill checks cover case-sensitive singles/pairs/triples, numeric native
input and random lane coverage under fast typing. Boss checks cover scoring,
timeouts and the wave-card deadline. Math cards pass native pixel/row checks.
Finite-bag checks cover short groups, prefix conflicts, spent missed words,
no repeats within a wave, score/life preservation and rollover at the pace cap.
These cover target-only progress, ignored typos, pulse and beam expiry, complete
independent screen pixels or character rows, cursor/controller state and refresh.


## Math Defender

The launcher has Game, Practice and Level rows. Up/Down selects a row;
Left/Right changes that row's setting; Enter starts. The Neo menu uses the
small system font for rows and the ROM 6x16 face in an inverted title bar,
with drawn multiplication/division symbols, stacked fractions and superscripts. No Tab key is needed. Number keys do not select
topics. During play,
type an answer: a complete match immediately fires, with no Enter or target
selection and no prefix highlighting. Backspace corrects incomplete entry.
Space or Escape pauses; Space resumes; Escape from pause returns to practice
selection. Enter retries after losing the base. Settings survive a game/menu
round trip in RAM; no settings, scores or progress are written to user files.

The left 54 pixels contain health, Score and the shared Answer field,
with equally sized labels and separate values. The
remaining 210 pixels use all 64 rows for approaching problems. Basic arithmetic
uses four lanes; division, fractions, powers and mixed practice use three, leaving
room for stacked fractions and nested exponents. Each lane holds one enemy.
Correct answers earn 10/20/30 points. Three impacts end the game. An impossible
answer prefix flashes only the answer box and locks firing for 550 ms; input
during the cooldown is discarded. New enemies initially arrive at three-second intervals.

| Topic | Starter | Standard | Challenge |
| --- | --- | --- | --- |
| Addition | Operands 1–9 | 1–12 | 1–99 |
| Subtraction | Nonnegative results, operands 1–9 | 1–12 | 1–99 |
| Multiplication | Factors 1–9 | 1–12 | 2–20 |
| Division | Exact quotient 1–9, divisor 1–9 | 1–12 | 1–99 |
| Fractions | Evaluate a whole-valued fraction | Add fractions with a shared denominator | Multiply a fraction by an integer |
| Powers | Bases 2–9, exponents 2–4 | Varied ordinary powers | Ordinary powers, nested powers and powers of powers |
| Mixed | Random topics at Starter | Random topics at Standard | Random topics plus power products and negative exponents |

Defense starts at 1 pixel per 180/120/80 ms. After ten regular correct answers, a boss arrives: solve two shield facts,
then its final expression. Ordinary spawns stop during the encounter. Each
shield and the core earns the current per-answer points; clearing the core
also awards 100 x level multiplier (1/2/3) x wave number. The bonus appears
briefly, then a 1.5-second Wave complete card shows the next wave number and
practice topic (Enter skips it). Regular enemies choose random free lanes.
In the next wave, movement accelerates, spawn intervals
shrink by 200 ms, and answers earn five extra points per wave. The ramp caps at Wave 9, with half the starting
movement period and a 1.4-second spawn interval. Practice material stays at
the selected topic and level. The game screen is titled Defender; the
sidebar shows health, Score and Answer without a wave/boss counter.

Boss facts stay in the selected topic and level. Addition, subtraction and
multiplication cores have three operands in that level's range; other cores
retain the selected fraction/power/division grammar. Neo renders the final
expression at twice the usual pixel size. Each shield phase and core phase
has a 20-second time bar. Expiry costs one life and restarts the shields;
losing the last life ends the game. Pause/focus loss freeze the encounter.
Active enemies, boss phase and remaining time survive focus/refresh, with
bitmaps rebuilt from the expressions. Boss payloads are expanded once into the borrowed activity cache and reused
until their content or explosion phase changes. Timers, beams and word-prefix
highlights remain separate overlays. No full-screen framebuffer is allocated.
All initial answers are integers
0–9999, including fraction questions. Fractional/decimal answer input, negative
answers, multiplayer, saved high scores and progressive campaigns are
not implemented. This is an initial playable foundation, not a full curriculum.

### Auto-zap rules

Active answers are both distinct and prefix-free: `6` and `64` cannot coexist.
The generator retries conflicting candidates, leaving a slot empty if needed.
It also avoids introducing a new answer conflicting with partially typed input.
Consequently every completed answer identifies exactly one enemy. On Neo, a
solved enemy freezes for a 320 ms, four-frame XOR burst before its
rectangle is cleared; it is no longer an answer target during that animation.
A three-pixel beam stops at the fact's left edge. The phases flash the fact,
contract to a diamond, form rays, and scatter into sparse sparks. XOR masks
are composed into borrowed scratch, leaving the cached fact unchanged. Screen
readback regenerates exploding facts so old XOR pixels cannot be recaptured.
If the enemy carrying a partial answer hits the base, that partial input is
discarded. Pause and focus loss freeze the game; focus return requires resume.

## Number Hunter

Choose Number Hunter under Game. The 6x3 grid contains expressions; the left
sidebar shows the target value. Move with arrows and collect a matching cell
with Space or Enter. Correct selections earn 10/20/30 points; a wrong cell
costs one of three lives. Collect every cell equal to the target to start a
new board. Escape pauses; Space resumes and Escape from pause returns to the
practice menu. Enter retries after losing all lives.

All practice topics and levels are shared with Defense. Fractions and nested
powers use the same renderer and must fit the 33x19 cell interior. Candidates are retried with a bounded search; exhaustion uses enumerated,
distinct same-topic forms. Every board has at least one target match. Duplicate answers are
allowed here, unlike Defense's prefix-free targeting.

Power boards draw from a catalog of different equivalent forms. A Challenge
target of 64 includes 2^6, 4^3, 8^2, (2^3)^2 and (2^2)^3, displayed as math.
Starter/Standard power boards have at least two different matches; Challenge
has at least four. Boards reject exact repeated expressions. The catalog is
shuffled deterministically and mixed with distinct decoys.

Challenge Mixed boards enumerate bases 2–4, powers 2–5 and smaller negative
exponents. Templates include `2^3*2^-1`, `8*2^-1`, `1/2*2^3` and `8/2`.
A target is chosen first, then up to six matching forms plus distinct decoys
are fitted and shuffled. Ordinary arithmetic matches and decoys are included
alongside the exponent identities. Every candidate is parsed and evaluated
with exact rational arithmetic. The AS3000 retains forms of seven characters
or fewer. Answers remain integers; negative exponents may produce fractional
intermediate values. A fractional target/answer entry format is not yet part
of either game.

A small creature hops between cells and chomps when collecting a match. Wrong
choices show a brief reaction; the last match finishes its animation before
the next board appears. Space/Enter collect. The Hunter sidebar shows health, Score
and Find with equally sized labels and separate values; there is no round
label or duplicate creature icon beside the target.
These short animations use one-shot timers; the board sleeps when static.
The game remains untimed, with no roaming opponents in this version.

The seed, collected-cell mask, cursor and animation state survive focus
changes. Its 18 expression records occupy 504 borrowed bytes; rebuilding from
the seed restores the board without changing progress. Rendering uses borrowed drawing
bands, without a second bitmap cache or screen buffer.

```sh
python3 applets/BrainWise/tests/hunt.py --exhausted
python3 applets/BrainWise/tests/native.py --hunt
```

Host validation checks 248 boards / 4,464 expressions across all topics and
levels, independent arithmetic and full-screen pixels, cursor bounds, wrong
choices, scoring, round completion, loss, pause and cache replacement. Native
acceptance adds selection, correct/wrong collections, an AlphaWord round trip,
refresh recovery and resume, with exact independently composed screen pixels.
The Neo run also solves ten regular facts, both shields and the core, pauses
and switches applets during the boss, rebuilds overwritten caches, checks the
bonus and enters the faster second wave (58 native checkpoints in total).
Host tests complete all 21 topic/level boss combinations on every sprite
backend, checking independent pixels, exact answers, bonus-once behavior,
pause, cache rebuild, timeouts, loss and next-wave scoring.

## Sleeping and animation timing

Timed Defense uses a single one-shot firmware timer with a notification byte
and no interrupt callback. Interrupts only notify; foreground callbacks update
the game and display. Neo schedules its next motion, beam, burst or cooldown
deadline. AS3000 normally coalesces movement into 200 ms updates, with earlier
wakes for short effects/cooldowns. The applet never disables idle sleep or
busy-waits. Timers are canceled on pause, game over, menu or focus loss. Hunt arms a timer only during short hop/chomp animations.
Keyboard input can also update the game between
timer wakes. AS3000 acceptance checks that the sleep policy stays enabled and
observes sleeping input-loop samples during timed play. The Math wave card
accepts its full 1.5-second timer delta rather than the movement tick clamp;
host checks cover 1499 ms followed by the final millisecond.

## Infix renderer

Accepted input: decimal integer literals, spaces, `+ - * / ^`, unary minus and
parentheses. Powers associate to the right and bind above unary minus:
`2^3^2 = 512`, `(2^3)^2 = 64`, `-2^2 = -4`. A slash produces a stacked fraction;
an asterisk produces a multiplication cross. Explicit parentheses are retained.
The renderer has its own original 5x7 normal and 3x5 script glyphs. UI text uses
proportional spacing and mixed case, with graphical hearts for health and
equally sized Score/Answer or Score/Find labels. All numerals retain fixed advances for stable layout.
Mathematical operators share an axis with fraction rules, and parentheses
stretch to enclose the full height of their contents, including powers. Nested
scripts retain the readable minimum size rather than shrinking repeatedly.

`bw_parse` accepts a short infix string and performs bounded exact rational
evaluation and pixel measurement. The caller does not construct expression
objects. Internal fixed nodes retain grouping and layout for the subsequent
draw. There is no heap allocation. Invalid syntax, division by zero, unsupported
operators, excessive depth and arithmetic beyond the documented limits return
failure rather than guessed output. Exponents are integers -12–12; zero to a zero or negative power is rejected.
Negative powers invert the base exactly, so `2^3*2^-1` evaluates to 4. Intermediate reduced rational components are limited
to 1,000,000; some large canceling expressions are deliberately rejected.
Generated problems are accepted only if their measured bitmap fits the lane.

There are four selectable sprite backends, all sharing question generation and
pixel geometry:

| `SPRITES` | Movement | Earlier math-only static RAM |
| --- | --- | ---: |
| `dialog` (default) | Cache sprites in borrowed ordinary-dialog tables | 464 bytes |
| `cached` | Redraw applet-owned spawn-time cached bitmaps | 1024 bytes |
| `expression` | Parse/layout/rasterize each sprite into borrowed scratch | 448 bytes |
| `screen` | Capture each old sprite into borrowed scratch and move it | 448 bytes |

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
264-byte borrowed buffer. No build uses a global full-screen bitmap. Expression
mode uses that same band for temporary sprite pixels; screen mode uses the
activity region for capture so erasure cannot overwrite it. Parsing/layout
workspace and small non-bitmap locals remain on the stack.

The 896-byte foreground block is partitioned into a 576-byte activity cache,
56 bytes for its boss cache key, and a 264-byte drawing band. Number Hunter
boards use the activity region; Defense uses ordinary sprites or a scaled boss
payload there. The cache is invalidated on focus/refresh and outside boss play.
The in-place 2x scaler expands backwards without another bitmap allocation.
Host checks verify the full 48x24-to-96x48 expansion, surrounding guards,
cache hits and rebind invalidation. Native math checks independently compare
the expanded borrowed cache as well as complete LCD pixels through focus and
refresh recovery. Generated evidence remains disposable.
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
python3 applets/BrainWise/tests/native.py --play
```

This builds and launches a fresh disposable Neo session. Open Applets and
select BrainWise after the initial battery prompts. To stage and print the
command without launching a GUI, use --prepare-only instead.

For a fresh AS3000 session:

```sh
python3 applets/BrainWise/tests/as3000.py --play
```

Both commands use new temporary flash/RAM; they never load a saved user session.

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
text lanes below a status row. Number Hunter uses a 4x3 board; expressions are
limited to seven characters inside nine-character bracketed cells. Fractions
and powers use their infix spelling, including nested powers and parentheses.
Menu navigation and game controls are the same as the Neo build.

Defense wakes on one-shot timers while preserving the firmware's idle-sleep
policy. Static Hunt boards need no timer. Last-rendered text occupies 160 bytes at the
tail of borrowed foreground storage, separate from Hunt's 336 bytes of cell
records. Focus/refresh reacquires the area, reconstructs records and forces a
redraw. No whole-screen text cache is added to A5. Current applet RAM: 444 bytes.

```sh
make -C applets/BrainWise PLATFORM=as3000
python3 applets/BrainWise/tests/as3000.py
```

Validation on original AS3000 System 3.01: 51 native-key checkpoints pass exact
independently composed DDRAM text, three identical samples, cursor geometry,
production cursor hiding and controller display/cursor/blink/shift flags.
The AS3000 model sweep additionally verifies 248 boards / 2,976 cells across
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

The current four-game default Neo image is 36,784 bytes, with 1,028 bytes of
applet static RAM (initialized data plus BSS), plus the 896-byte borrowed block.
The earlier math-only footprint comparison above predates the word games.
Parsing/layout stack workspace is additional; bitmap scratch is borrowed.
Custom glyphs and the seven-byte heart icon live in flash; unused glyph
tables are omitted by the linker.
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

## Source style and build equivalence

C sources, headers and C test helpers follow the neighboring BibleWise and
DebugTool conventions. The local `.clang-format` records four-space indentation,
attached braces, left-aligned pointers and a 100-column limit. Internal helpers
and state parameters use descriptive names; public `bw_` interfaces and native
probe symbols remain stable. Check with:

```sh
clang-format --dry-run --Werror applets/BrainWise/*.[ch] applets/BrainWise/tests/*.c
make -C applets/BrainWise check
python3 applets/BrainWise/tests/hunt.py --as3000
```

The 2026-12-05 cleanup preserved complete packaged images byte for byte for
Neo dialog (36,784 bytes), cached (36,674), expression (36,674), screen (36,902)
and AS3000 (25,256). Fresh builds before and after were compared with the same
toolchain and SDK; allocated section sizes and addresses also matched. Full ELF
files differ in symbol/relocation metadata because internal names changed.
All host suites and formatter checks passed. Existing native acceptance applies
to these identical packaged images. Comparison builds and raw records are
disposable; repeat by saving each variant's image before a source-only cleanup,
rebuilding with a separate `BUILD_DIR`, then comparing the complete images.
