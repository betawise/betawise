# Small, bounded RasterOp discovery

Research prototype only: `resolver.c` is not linked into the SDK, and the
existing RasterOp binding is unchanged. No source-OR (`ROP_SRCPAINT`) fallback
is implemented. Intended operations remain the six modes in the old ROM.

## Recommended route

1. Read vector 10 at `0x28` to obtain the actual A-line handler.
2. Validate its dispatcher instruction sequence. The two inspected Neo ROMs
   and AS3000 use the same form, with index masks `03FC` or `07FC`.
3. Read the absolute syscall-table pointer embedded at handler byte offset 14.
4. Use populated slot 19 directly. This is the public RasterOp export.
5. Otherwise read slot 6 (SetCursorMode), inspect the first 128 bytes, and
   resolve `BSR.W` displacements. Accept a target only if its first eight bytes
   are `48 E7 1F 08 3E 2F 00 1E`. Reject distinct matching targets.

The fallback examines at most 63 halfword positions, including room for each
word displacement. A BSR displacement is relative to the instruction's
extension word, not the instruction after it. All dereferenced pointers must
be even and within the Neo-family flash address window `400000..7FFFFF`.
Unrecognized dispatcher forms, missing signatures and ambiguity return zero;
there is no broad search or speculative call into ROM.

For a caller on this platform:

```c
uintptr_t address = find_raster_op(
    *(const uint16_t * const volatile *)0x28);
```

The argument-taking core allows the exact native object code to be tested in
QEMU against embedded original ROMs, including malformed/missing/ambiguous
fixtures. A later private wrapper can read the vector itself and cache the
result. It must be reached only through graphics users if unused code/state is
to be removed by archive extraction and section garbage collection.

## Measured alternatives

Built with the installed OS3K m68k-elf compiler, `-Os -mno-os3k-relax
-ffunction-sections -fdata-sections`:

| Resolver | Code | Data/BSS | Layout assumption |
|---|---:|---:|---|
| Bounded call scan, 8-byte fingerprint (default) | 276 bytes | 0 | Dispatcher form and BSR.W caller |
| Bounded call scan, 6-byte fingerprint | 272 bytes | 0 | Same; does not verify first argument's stack offset |
| DrawBitmap + `642`, 8-byte fingerprint | 226 bytes | 0 | Fixed size of preceding bitmap implementation/helpers |

These are resolver-core sizes, excluding a caller/cache and test harness.
A cached 32-bit pointer would require four bytes of writable storage if used.
The first four fingerprint bytes are not sufficient: they occur at five
aligned locations in Neo 3.01 and eight in Neo 3.15. Both six- and eight-byte
fingerprints occur exactly once in each Neo system image and nowhere in the
AS3000 image. This uniqueness has only been established for the pinned images,
not every ROM revision or all possible installed applets.

The fixed-delta variant is smaller and passed the original-image tests, but
must fail if those internal layout sizes change. The bounded call scan follows
the firmware's actual reference and avoids that extra layout assumption.
The 8-byte version costs four bytes more than the shortest measured scanner
and additionally verifies `move.w 30(sp),d7`, the first argument load.
These measurements are comparisons of these implementations, not a proof of a
minimum over every possible 68000 encoding or algorithm.

## Reproduction and result

From the workspace root:

```sh
python3 betawise/research/syscalls/display/rasterop-discovery/check.py
python3 betawise/research/syscalls/display/rasterop-discovery/check.py --mame
```

Inputs are the three hash-pinned original system images in
`research/abi-audit/rom-inventory.json`, the installed OS3K compiler, Linux m68k
binutils/compiler and qemu-m68k. The optional live check also uses the existing
MAME executables and original small/LCD ROM inputs, with the same disposable
old-Neo flash staging as the maintained original-ROM runner.

Result: all three native-code variants pass the QEMU checks. The default
resolver also passes in live disposable AS3000, Neo 3.01 and Neo 3.15 sessions,
using the actual vector at `28`. Results are respectively zero, `5CFFAC` and
`420C20`. Neo 3.01 finds its call at SetCursorMode + `7C`; Neo 3.15 uses its
export (and passes a synthetic missing-export test following the call at +`74`).
Malformed pointers/handler/table data, missing targets and ambiguous bounded
matches are tested. The fixed-delta comparison does not use or claim the
call-scan-specific mode-pointer and ambiguity fixtures. These tests validate
discovery, not execution of RasterOp or its pixel behavior. All test state and
captures are automatically deleted; no saved session or input ROM is modified.

## Stack residue and solid-fill comparison

After SetCursorMode returns, a popped RasterOp return address might remain in
RAM below SP, but it is no longer a live stack frame. It points after the BSR,
not at RasterOp; its preceding call would still need decoding. The two pinned
Neo versions already save different register sets: SetCursorMode starts with
`48E7 0038` (A2–A4, 12 bytes) on 3.01 and `48E7 0018` (A3–A4, 8 bytes) on 3.15.
A cursor operation may also skip drawing, and later calls/interrupt frames can
reuse this storage. There is no retained-stack discovery implementation here.
The read-only code/table resolver avoids changing cursor state just to discover
an address.

`fill.c` is a separate research-only implementation of solid black/white
rectangles using constant bitmap strips. Rectangle bounds must already be
valid; it does not clip. DrawBitmap handles the LCD split and its normal
coordinate/roll convention. Measured with the same native compiler/options:

| Strip width | Code + constants | Data/BSS | Calls for a 264x64 rectangle |
|---:|---:|---:|---:|
| 1 | 108 + 2 = 110 bytes | 0 | 2112 |
| 8 | 128 + 16 = 144 bytes | 0 | 264 |
| 32 | 128 + 64 = 192 bytes | 0 | 72 |
| 132 | 134 + 264 = 398 bytes | 0 | 16 |
| 264 | 134 + 528 = 662 bytes | 0 | 8 |

These are helper-object sizes, excluding the existing two-byte DrawBitmap
A-line stub and any applet startup/caller. There is no cached pointer or mutable
bitmap. Smaller strips reduce ROM storage but increase per-draw firmware calls;
RasterOp itself takes one call for the same full rectangle. Actual cycle costs
have not been benchmarked.

Reproduce with:

```sh
python3 betawise/research/syscalls/display/rasterop-discovery/check-fill.py
```

Result: every strip variant passes exact host-pixel assertions for valid
combinations of boundary coordinates, sizes, both colors and initially mixed
pixels, including zero dimensions, partial eight-row bands, the controller
boundary and physical row 64. The mock checks documented DrawBitmap packing,
call bounds/counts and unchanged pixels outside the rectangle. This validates
the helper's geometry, not a new physical LCD driver or live firmware behavior.
The direct rectangle experiment below now covers inversion as well. Capture is measured in the later four-mode experiment; source-based
operations remain outside these prototypes.


## Direct invert/set/clear prototype

`rectangle.c` implements all three operations through the Neo's two ST7565R
controllers. `rectangle.h` supplies inline named entry points around one shared
mode-taking core. It sets page/column, enters read/modify/write mode, performs
a dummy read followed by the real read before each write, and ends that mode.
Partial-page masks preserve neighboring pixels; horizontal spans split at
column 132. The separate physical icon row at y=64 is supported as well.

Coordinates refer to **physical LCD RAM**, not the scrolled visible viewport.
Rectangles must fit 264x65; there is no clipping or automatic vertical wrapping.
The caller owns scroll mapping, cursor hiding and exclusive display access.
The checked build rejects invalid bounds/modes; the smaller build requires
valid input. Zero width/height performs no LCD accesses. The baseline three-mode build includes no busy polling, interrupt guard,
capture, source blit or source-OR implementation. Capture and stipple variants
are described below.

With the same installed OS3K compiler/options as the resolver:

| Core | ROM bytes | Data/BSS | Own compiler-reported stack |
|---|---:|---:|---:|
| Direct rectangle, valid input required | 236 | 0 | 44 bytes |
| Direct rectangle, bounds and mode checked | 306 | 0 | 44 bytes |
| Bounded 8-byte-fingerprint resolver | 276 | 0 | 4 bytes |

These are object code sizes, excluding call-site argument setup and SDK
integration. The inline named operations do not add separate function bodies.
The resolver's stack figure excludes the ROM routine it subsequently calls;
a pointer cache, if added, would occupy four permanent RAM bytes. Direct
operations do not need a cache or ROM-version-specific pointers. The unchecked
core saves 40 ROM bytes; checking costs 30 more than the resolver core. These
are straightforward C prototypes, not a claim of globally minimal assembly.
No speed comparison or physical-hardware timing qualification was performed.

### Stack-generated solid strips

`fill.c -DFILL_STACK` initializes its strip on the stack rather than storing
two constant bitmaps. Results (own compiler-reported maximum stack, excluding
DrawBitmap's own use):

| Strip width | Code, no constants | Own stack | Calls for 264x64 |
|---:|---:|---:|---:|
| 1 | 110 bytes | 60 bytes | 2112 |
| 8 | 142 bytes | 72 bytes | 264 |
| 32 | 142 bytes | 96 bytes | 72 |
| 132 | 144 bytes | 196 bytes | 16 |
| 264 | 144 bytes | 328 bytes | 8 |

All have zero data/BSS. No additional memset helper is referenced. Stack strips
make set/clear inexpensive in ROM, but cannot invert arbitrary existing pixels.

### Scroll semantics and reproducible validation

Both pinned Neo ROMs' DrawBitmap entries explicitly load their firmware roll
byte and add it to y: at entry+0x3E the sequence is `4240 1039 <roll32> DC40`,
with roll at `436B` on 3.01 and `48C1` on 3.15. RasterOp also adds that firmware
roll. This is distinct from Betawise's `g_Display.roll`, which is applied in
`ConsolePixelY`; its custom terminal also splits bitmap/clear draws around its
own screen-height boundary. The direct prototype deliberately leaves all
visible-to-RAM mapping and wrapping to the caller. The earlier strip comparison
should not be read as claiming DrawBitmap handles that application-level wrap.

From the workspace root:

```sh
python3 betawise/research/syscalls/display/rasterop-discovery/check-fill.py
python3 betawise/research/syscalls/display/rasterop-discovery/check-rectangle.py --mame
```

`check-fill.py` validates all constant and stack strip variants against exact
host pixels and measures their native objects. `check-rectangle.py` checks
partial pages, zero dimensions, the controller boundary, physical row 64,
full-screen rectangles, all three modes, deterministic random cases, untouched
surroundings, and (checked build) invalid input. Its independent host controller
model also checks the read/modify/write protocol and dummy-read pipeline.

The optional MAME test executes the actual native rectangle objects on both
hash-pinned Neo 3.01 and 3.15 ROMs: **177 exact RAM fixtures per build per ROM**,
708 total. It hides the cursor through the firmware API, observes its return,
requires three identical LCD RAM/state samples before assertions and restores
the original cursor mode through the API before exit. It reads LCD save items
via `NeoLCD.lua`, never guest data ports to inspect the result. Mixed initial
pixels and zero/nonzero hardware start lines ensure RAM coordinates do not
accidentally depend on scrolling. The prototype's 236- and 306-byte builds both
pass. Host tests also pass for all stack/constant strips and direct builds.
All fixtures, flash and RAM are disposable and automatically removed; no saved
user session or input ROM is changed. Tests do not certify physical bus timing.

Production bindings and applets are unchanged. The three-mode build alone
does not replace capture/source-based operations.

## Invert-only comparison and current caller modes

Build `rectangle.c` with `-DRECT_INVERT_ONLY` to expose a four-argument
`invert_rectangle` without the mode parameter or set/clear logic. Measurements
with the same compiler/options:

| Direct implementation | Valid input required | Bounds checked |
|---|---:|---:|
| All three modes | 236 bytes | 306 bytes |
| Invert only | 208 bytes | 264 bytes |
| Invert only + 264-byte stack-strip fill helper | 352 bytes | 408 bytes |

All have zero data/BSS. Invert-only retains the 44-byte own stack bound. It
saves 28 bytes (42 with checks) if a fill helper is already present. If adding
the 144-byte fill helper too, the shared direct core is smaller by 116 bytes
(102 with checks). The combined checked figure assumes the same valid-input
precondition for the bitmap helper: only invert performs bounds checking.
Other strip widths have the costs in the tables above; these totals exclude
caller glue, DrawBitmap's stub and ROM code, and any scrolling/cursor wrapper.

Current non-test SDK/applet source uses four RasterOp modes:

- `ROP_CAPTURE`: BibleWise's stippled notice background and BrainWise's
  optional `SPRITES=screen` path. The default BrainWise build uses borrowed-RAM
  bitmaps and does not call capture; the earlier source audit overcounted it.
- `ROP_DSTINVERT`: font picker, BibleWise, BetaWriter menus and Logo turtle.
- `ROP_WHITENESS` / `ROP_BLACKNESS`: terminal clearing, graphics pixel/line
  wrappers and applet rendering.

No current production caller uses `ROP_SRCINVERT`, `ROP_NOTSRCCOPY` or
`ROP_SRCPAINT`; declarations alone are not uses. Replacing the three drawing
modes leaves the two capture users to address separately.

Reproduce the invert-only native sizing, host protocol/pixel checks and live
original-ROM checks with:

```sh
python3 betawise/research/syscalls/display/rasterop-discovery/check-rectangle.py --invert-only --mame
```

Result: both invert-only builds pass host checks and 59 exact LCD RAM cases on
each Neo ROM, 236 live cases total, with the same cursor procedure, three-sample
stability requirement and disposable inputs as the shared-core test.


## Capture versus direct stipple

`rectangle.c -DRECT_CAPTURE` adds packed capture as mode 3, sharing the LCD
page/controller traversal with clear/set/invert. Use
`rectangle_pixels(x,y,w,h,mode,bitmap)`; mode 3 needs writable caller storage of
`w * ((h+7)/8)` bytes. Drawing modes ignore the pointer and allow NULL. Capture
is aligned to the rectangle's origin, including unaligned y, crosses controller
and page boundaries, and zeroes unused high bits in the final output band. It
uses normal sequential reads, including the initial dummy read after addressing;
it never writes LCD data or enters read/modify/write mode. No full-screen
scratch allocation, writable global, memset or multiplication helper is needed.
The checked build also rejects a NULL capture output for nonempty rectangles.

Alternatively `-DRECT_STIPPLE` adds an in-place checkerboard AND as mode 3 to the
three drawing modes. It exactly matches BibleWise's existing pattern: retain
rectangle-relative odd-parity pixels, clear even-parity pixels, and preserve
all pixels outside the rectangle. The bitmap argument is unused. Neither
variant adds source XOR, inverted-source copy or source OR.

Same OS3K compiler/options, core object sizes excluding callers/integration:

| Shared core | Valid input required | Checked | Data/BSS |
|---|---:|---:|---:|
| Clear/set/invert baseline | 236 bytes | 306 bytes | 0 |
| Clear/set/invert/capture | 470 bytes | 578 bytes | 0 |
| Clear/set/invert/stipple | 302 bytes | 374 bytes | 0 |
| Bounded RasterOp resolver | 276 bytes | 276 bytes | 0 |

Capture adds 234/272 bytes to the baseline. The capture-capable core is 194/302
bytes larger than the resolver core. Stipple adds 66/68 bytes; that core is
26/98 bytes larger than the resolver. Own compiler-reported stack bounds are
84 bytes for unchecked capture, 80 for checked capture and 48 for either
stipple build. Capture's output allocation is separate; a cached RasterOp
pointer would take four permanent RAM bytes, and the ROM's own stack use is
not included in the resolver's stack measurement. There are no unresolved
helper dependencies in these core objects. These are measured C prototypes,
not a proof that no smaller implementation is possible.

The resolver comparison excludes both its future wrapper/cache and the existing
applet capture/process/redraw code. A direct stipple would remove BibleWise's
`252 * 9 = 2268` byte stack bitmap and its capture/mask/DrawBitmap sequence;
actual final applet ROM savings require integrating and measuring those changes.
No production integration or physical-hardware timing qualification is done.

### BrainWise correction

The Makefile defaults to `SPRITES=dialog`, setting `BW_DIALOG_CACHE=1` and
`BW_SCREEN_SPRITES=0`. `bw_game_cache` assigns sprite bitmap pointers into
borrowed foreground storage and renders the expressions there. `draw_enemy`
blits those generated bitmaps; it does not capture them from the LCD. The
`bw_lcd_capture` wrapper exists in source, but its only caller is guarded by
`#if BW_SCREEN_SPRITES` in `move_from_screen`. The current default build's ELF
contains `bw_game_cache`, `bw_enemy_render`, and `bw_lcd_bitmap`, but no
`bw_lcd_capture` symbol. With per-function sections and linker garbage
collection, that unused wrapper is discarded.

Thus direct stipple can remove capture from the **default** applet set. Keeping
BrainWise's optional screen-sprite variant requires either the capture routine
or RasterOp discovery. Borrowed RAM stores generated bitmaps in the default;
it does not turn the optional screen-readback path into a RAM-only operation.

### Reproduction

```sh
python3 betawise/research/syscalls/display/rasterop-discovery/check-rectangle.py --extra-only --mame
```

The host model checks all drawing/capture/stipple outputs against independently
computed bits, capture buffer canaries, unused output padding, no LCD data
writes during capture, normal-read versus RMW protocol, zero sizes, invalid
checked input, boundaries and deterministic random rectangles. The native
object measurement rejects unresolved helper dependencies. MAME reads LCD save
items through `NeoLCD.lua` and capture output through ordinary RAM reads; the
native capture routine itself uses the real emulated LCD read pipeline. Each
variant gets 236 exact fixtures per Neo ROM, with the same three-sample and
cursor procedure and disposable state as earlier tests. Stipple includes
unaligned origins as well as the exact checkerboard convention BibleWise uses.

Result: both capture builds and both stipple builds pass all host checks and
236 live fixtures per build per Neo ROM, **1888 exact live cases total**. The
three-mode and invert-only host regressions also pass with unchanged sizes.
No input ROM, saved session or production applet was modified.

## Intermediate firmware investigation

[Intermediate ROM results](intermediate-roms.md) now establish that the RasterOp
export is absent in US 3.2 and present and tested in US 3.4, US 3.7 and SC 3.8.
US 3.3 remains uninspected. The 3.15-only observation earlier in this research
was a limit of the original two-image sample, not the actual introduction date.


The 2026-12-06 [native text/display characterization](text-version-behavior.md)
now tests the parser changes, encoded form delimiters, cursor-font preservation,
small-font/scratch queries and text-span highlighting on 3.4/3.7/3.15. It
separates actual compatibility requirements from unqualified code changes.
