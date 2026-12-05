> Historical checkpoint at `ec0bc31`, before default ELF ABI promotion.
> See [the current toolchain](../../../toolchain/README.md) for supported builds.

# ELF runtime progress checkpoint

The toolchain remains opt-in. Default experiment links use libgcc, firmware
libc, bundled MicroPython math and compact Logo. Shared libm is disabled;
Picolibc/Musl remain experiments. No islands, A-line changes or new ABI are
adopted. Build instructions and the compiler/linker contract are in [README.md](README.md).

## Runtime comparison baseline

Same frozen source cohort as checkpoint `e595fb8`:
`1ed81c6a3421413fc8ae15739f2846de25ea04bb22d5defa7f6b90cdf30b51cf`.
These measurements precede the writable SDK errno addition below.
Sizes are bytes of ROM / static RAM. MicroPython levels are alternatives,
not an installed total. The original checkpoint used the Linux-target
prototype and compiler-rt; current results use ELF and patched libgcc.

| Applet | Checkpoint | ELF/libgcc baseline | Change |
| --- | ---: | ---: | ---: |
| BibleWise KJV | 1,306,992 / 360 | 1,306,736 / 360 | -256 / 0 |
| DebugTool | 7,414 / 484 | 7,168 / 484 | -246 / 0 |
| FileManager | 4,704 / 632 | 4,704 / 632 | 0 / 0 |
| HelloWorld | 1,406 / 72 | 1,406 / 72 | 0 / 0 |
| MicroPython minimal | 113,224 / 22,836 | 113,188 / 22,864 | -36 / +28 |
| MicroPython core | 157,152 / 25,956 | 157,084 / 25,984 | -68 / +28 |
| MicroPython basic | 159,824 / 26,024 | 159,680 / 26,052 | -144 / +28 |
| MicroPython extra | 213,516 / 79,644 | 213,164 / 79,672 | -352 / +28 |
| Compact Logo | 70,672 / 79,008 | 69,494 / 79,040 | -1,178 / +32 |

The backport itself adds no static RAM. The extra 28 bytes are libgcc's
m68k `_fpCCR`: six 16-bit status/control fields plus two eight-byte operand
slots. Logo also incurs alignment. This is not Newlib reentrancy. The earlier
controlled ELF comparison favored libgcc over compiler-rt by 112–292 ROM
bytes in MicroPython and about 1.2 KiB in Logo, before the fixes.

Backported upstream libgcc commits:
[e0c1476d](https://github.com/gcc-mirror/gcc/commit/e0c1476d5d7c450b1b16a40364cea4e91237ea93)
(2023) and [0115ef57](https://github.com/gcc-mirror/gcc/commit/0115ef57efa9966fa7f448185dd5c741f58d4fac)
(2025). They correct subnormal/sign handling, overflow, infinity/NaN and
extended-precision conversions. Our original branch had neither set.
GCC 15.2 includes both inspected conversion changes; upgrading the compiler
would still require porting and validating our backend patches.

Validation completed before this progress commit:

- 28 images pass independent fixup-table and flat/header-size audits;
  all 19 fonts match the checkpoint byte for byte.
- 127 deterministic Neo assertions pass across all MicroPython variants
  and compact Logo text/graphics, using disposable flash/RAM.
- Focused suite: 37 pass, one shared-math-only case explicitly skipped.
  Runtime checks include four confirmed soft-float regressions and four
  extended conversion cases, at independent ROM/RAM placements.
- All 107 libgcc objects pass the GOT/PLT and Newlib-state audit.
  Reinstalling preserves the archive hash; shared math/libc remain absent.

## Library research decisions

Newlib nano changes libc facilities, not the selected math algorithms:
all 370 libm objects matched the regular build byte for byte. Its small
reentrancy plus global atexit configuration has a 96-byte `_reent` plus
two four-byte pointers, before stdio buffers/lazy allocations. Moving
atexit state out of `_reent` does not remove that facility's storage.
The math-only port uses no `_reent`; errno/signgam are separate four-byte
archive members selected only when needed.

MicroPython uses curated older Newlib/Musl-derived math. These are different
implementations, not just Newlib with nano flags. For example, unrelaxed
`logf` is 488 bytes in MicroPython versus a 948-byte Newlib kernel plus a
158-byte public wrapper. Both expose binary32; size alone does not establish
equal last-bit behavior or performance.

Rebuilding Newlib with `_IEEE_LIBM` removes most POSIX error paths. Our
pinned `math_config.h` already fixes the mode at compile time; the earlier
description of a linked writable `_LIB_VERSION` was inaccurate. NaNs and
infinities remain; automatic errno reporting largely disappears. The tested
sqrt/log/exp errors leave errno unchanged, but this release's ldexp still
sets it directly. SVID/X/Open/matherr had already been removed upstream.

ROM overhead above bundled MicroPython, using the same frozen applet objects
and patched libgcc:

| Variant | Newlib normal | Newlib IEEE | Picolibc errno off | Musl 1.2.6 |
| --- | ---: | ---: | ---: | ---: |
| minimal | +688 | +396 | +928 | +1,820 |
| core | +3,592 | +2,792 | +4,156 | +8,080 |
| basic | +3,708 | +2,848 | +4,260 | +8,272 |
| extra | +8,972 | +6,904 | +6,812 | +21,284 |

Newlib IEEE adds 8/12/12/28 static RAM bytes in that order. Picolibc without
errno and Musl add 0/0/0/4. Residual RAM includes writable kernel constants,
error/sign state and alignment, not a reentrancy structure. Full Logo is
78,542/79,060 with normal Newlib; 78,136/79,056 with IEEE Newlib;
78,686/79,040 with errno-free Picolibc; 82,068/79,040 with Musl.
Compact Logo retains its existing binary64 approximations and limitations.

Picolibc 1.8.12 is a plausible future libc candidate: a 16-byte FILE versus
nano Newlib's 100; integer snprintf probe 2,464 ROM / zero static RAM;
double formatting 12,860 / zero; allocator probe 2,012 / 4,120 including a
4 KiB disposable arena. This does not solve persistent heap acquisition.
TLS was disabled. Full-libc adoption still needs syscall/stream integration;
prototype linker limitations with unresolved weak groups and formatter
aliases also surfaced. The formatter probe uses a small wrap bridge.

Musl's generic-C math port needs both m68k evaluation headers adapted to
our compiler: float_t=4 and double_t=8, rather than Linux/68881 extended
evaluation. The helper asserts those sizes and uses C99, freestanding,
rounding-aware compilation. Only corrected builds are reported. It is not
a full Linux libc/fenv port. Selected math tests pass, but its modern
algorithms provide no ROM advantage here.

All 65 library/runtime/error-policy probes pass at two placements. Full
Logo with IEEE Newlib and Musl passes 34 deterministic Neo assertions each.
All four bundled controls match accepted images byte for byte. No timing,
peak-stack, exhaustive ULP or full-fenv claim is made. Keep bundled math
and global libm disabled; revisit IEEE Newlib/Picolibc only for a concrete need.

TI-68k/GCC4TI instead uses firmware decimal BCD math, with float/double/long
double sharing a non-IEEE format. SGDK emphasizes fixed-point arithmetic.
These are platform strategies, not drop-in IEEE libraries for this SDK.
Sources: [GCC4TI math](https://debrouxl.github.io/gcc4ti/math.html),
[number format](https://debrouxl.github.io/gcc4ti/keywords.html),
[SGDK math](https://github.com/Stephane-D/SGDK/wiki/Tuto-Maths).

## Errno and remaining precision opportunities

Bundled MicroPython sqrtf/logf/expf/ldexpf leave errno unchanged for the
probed error cases; ldexpf's assignment is commented out. The actual bundled
archive passes the float errno probe at two placements.

Slot 203 (`_OS3K_errno`) is MOVE.L absolute,D0; RTS in all inventoried ROMs:

| ROM | Getter | Errno cell |
| --- | ---: | ---: |
| AS3000 3.01 | 004E06A0 | 00004550 |
| Neo 3.01 | 005E2FFC | 000058A0 |
| Neo 3.21 | 004393FA | 0001189E |

The SDK now provides uncached `_OS3K_errno_location()` and the Newlib
`__errno()` alias. `errno` expands to `(*_OS3K_errno_location())`, supporting
reads, assignments, compound assignment and address-taking. The original
read-only getter is internal; its two-byte A-line stub remains unchanged.

These dispatchers leave A0 pointing to the getter code. An explicit inline
assembly call captures A0 and declares call clobbers, independently of the C
pointer-return ABI. Each call extracts the absolute address from the known
MOVE.L absolute,D0 instruction.
The cross-ROM tests qualify this layout; there are no runtime checks,
cached pointer or additional writable SDK state. Firmware calls and
callbacks share the cell with application code.

`tests/mame/errno/check.py` passes AS3000 3.01, Neo 3.01 and Neo 3.21 with
both Linux and opt-in ELF compilers. It executes the real SDK helper against
the original ROM, checking six 32-bit values, readback through the raw
getter, both pointer APIs, `&errno`, compound assignment, nonvolatile
registers, stack balance, adjacent RAM and restoration of original errno.
`tests/qemu/errno.py` additionally proves lookup follows a changing getter
with both compilers. Guest state is disposable; no display/vision oracle is used. SDK build, 18 production
ABI bridges and the focused native suite also pass.

Single-precision libgcc arithmetic is direct, but its legacy __floatsisf /
__floatunsisf convert through double. Direct converters are a targeted future
optimization. Newlib already selects older float-oriented kernels with
__OBSOLETE_MATH=1; Picolibc offers newlib-obsolete-math-float=true. Neither is
a universal double ban: fmaf and some complex routines still use double.
Literal-precision flags cannot remove explicit casts; making double 32-bit
would change the ABI and Logo's semantics.

The A-line estimate in [RESULTS.md](RESULTS.md) is also rejected: eliminating
eligible stubs with selective inline sequences projected only 28–40 ROM
bytes saved including tails for the tested applets. Keep real stub targets
and syscall breakpoints. The native linker has no A-line-specific rewrite.

Before promotion, decide the ABI/cache policy and remove DebugTool's ordinary
GOT reference plus legacy CRT GOT handling. Direct integer-to-float helpers
remain unimplemented; no compiler upgrade is included.

## Reproduce the optional research

Start with README's installed toolchain and frozen cohorts. Comparison helpers
relink copies of archives, never the original applet inputs. --variants,
--libraries, --skip-bundled, --no-logo and --logo-only split long experiments.
Use separate --output paths; generated evidence is disposable.

- `tests/check_system_errno.py`: hash-check ROMs and validate dispatcher/getter
  discovery, read-only. The live vector route follows the earlier memory-floor
  replay in research/memory-allocation/check-floor-discovery.py.
- `tests/build_picolibc.py --work WORK --source SOURCE`: isolated Picolibc.
  Add --no-math-errno --output WORK/math-comparison/pico-noerrno for that profile.
  Source: [1.8.12 archive](https://codeload.github.com/picolibc/picolibc/tar.gz/refs/tags/1.8.12),
  SHA256 `910a28f42f67b5b136c6b8793d89876b21aa80ae8406df77644422da6e772e8a`.
- `tests/build_math_variants.py --work WORK --musl-source SOURCE`: isolated
  normal/IEEE Newlib and Musl archives; produces profiles.json / profiles-errors.json.
  Source: [Musl 1.2.6](https://musl.libc.org/releases/musl-1.2.6.tar.gz),
  SHA256 `d585fd3b613c66151fc3249e8ed44f77020cb5e6c1e635a616d3f9f82460512a`.
- `tests/compare_libc.py --work WORK --profiles FILE --math-only --check-errno
  --libgcc ARCHIVE --output OUTPUT`: relocated math probes. --probes selects cases.
- `tests/compare_math_applets.py --work WORK --profiles FILE --output OUTPUT`:
  frozen MicroPython and full-Logo relinks. Needs softfloat-comparison and
  runtime-ab/libgcc-full source/manifest cohorts; a later snapshot is a new trial.
- `accept.py --artifacts FIXTURES --logo-only --logo-image IMAGE`: canonical
  Neo Logo text/graphics acceptance for a selected experimental image.

WORK denotes the isolated toolchain root. The older optional nano probe needs
a separate Newlib configure/build with reent-small, global-atexit,
nano-malloc, nano-formatted-io, lite-exit, single-thread settings; disable
multibyte/iconv, dynamic atexit expansion, C99/long-long/long-double/positional
formats, wide orientation and optional stream optimizations. It remains a
research prerequisite for compare_libc.py's legacy default profile; the explicit
math profiles above do not need a nano libc. Never install it over the default.
