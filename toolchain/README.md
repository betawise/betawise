# OS3K ELF toolchain

The default SDK uses checksum-pinned GCC 12.2.0 and binutils 2.40 targeting
`m68k-elf`. Patches cover GCC, libgcc, BFD, ld and GAS metadata. Objcopy
sources are unchanged. GCC emits full-width PC/A5-relative groups; ld places
and relaxes them, folds eligible operands and emits initialized-data pointer
fixups. One link followed by ordinary `objcopy -O binary` packages each applet.
There is no Python assembly converter, relocation writer, or GOT startup loop.

## Build

From the repository root:

```sh
make toolchain JOBS=4
make -j4
make check
python3 tests/toolchain/check-images.py
```

Host dependencies: a C/C++ compiler, GNU make, GMP, MPFR, MPC, curl, patch,
tar, xz, bison, flex, texinfo and zlib development headers. Applet/font builds
also need Python 3, Pillow, fonttools, FreeType and the pinned submodules.
Tests additionally need pyelftools, qemu-user and Linux m68k tools for isolated
execution harnesses and upstream-behavior comparisons. Python is never in the
target-code transformation path.

`TOOLCHAIN_WORK` selects a separate build directory (default `toolchain/build`).
`OS3K_TOOLCHAIN` selects its installed prefix for Make (default
`toolchain/build/install`). `CROSS_COMPILE` can select another build of these
same patches. A stock compiler is rejected by the compile-mode check.
Stages are `all`, `binutils`, `gcc`, and `runtime`; use `all` for promotion or
patch changes. Archive downloads are checksum checked. Builder-owned source
stamps reject unknown patch states. CI builds the compiler and libgcc from
source, caching downloads only.

macOS requires GNU make and the same host libraries; use GNU make throughout
(e.g. put Homebrew's `gnubin` make directory first in PATH). WSL follows the
Linux procedure. Native Windows/MSYS2 and macOS are not CI-qualified yet.

## ABI and defaults

- Embedded ELF pointer results in D0; `size_t` is unsigned long and
  `ptrdiff_t` is long. Stack and ordinary aggregate rules follow m68k-elf,
  including hidden A0 aggregate storage and static chain in A1.
- m68000, soft float, separate data, short enums, omitted frame pointers,
  OS3K relative groups, no fortify wrappers and disabled store merging are
  compiler defaults. Optimization and per-function/data sections are build
  policy. MicroPython and Logo explicitly use full-size internal enums.
- The tested `-mno-strict-align` policy is retained. Typed word/long pointers
  must still be even; firmware can place applet RAM/ROM at a two-byte offset.
- A5 remains the unshifted applet RAM base. There are no shared libraries or
  persistent GOT. Rebuild all objects and archives when migrating. `ld --os3k`
  rejects GOT/PLT references and absolute pointers outside initialized RAM.
- Firmware pointer services now bind directly to their unchanged A-line
  entries. Six markup services transparently adapt hidden A0 to A1 via a
  trailing private output pointer, retain normalized results, and preserve
  public signatures. Errno explicitly captures firmware A0 residue.

The CRT copies initialized data, clears BSS, and rebases only the linker-emitted
sorted pointer table on MSG_INIT. Empty initialized data/fixup tables need no
padding. The CRT copies and clears aligned words with 32-bit byte counters,
clears alignment padding with BSS, saves only A2, and rebases pointers inline.
The default CRT is 100 linked bytes in the empty-app build, down from 130.
The exhausted copy counter supplies zero for BSS stores, avoiding the original
68000 CLR read cycle. A signed-word LEA addresses the header-relative fixup
table, with its displacement checked by an ordinary script assertion.
The dispatcher participates in relaxation. DebugTool's bus handler
uses a checked direct A5 displacement. No call islands or A-line inlining,
cloning or replacement is enabled.

Build mode stamps use the toolchain content ID and compile/link flags to
invalidate stale local objects and images. They are simple Make dependencies,
not code converters. The SDK archive is rebuilt atomically from its object
list, so removed compiler-rt members cannot linger.

## Bulk BSS placement

After the existing fast ROM placement search, ld tries a stable bulk-last BSS
order: sections smaller than 32 KiB retain their relative input order, followed
by sections of at least 32 KiB in their original order. This keeps ordinary
small globals within signed-word reach of unshifted A5 when a large workspace
array would otherwise precede them. It does not sort every global by size or
add RAM storage or change the startup protocol, compiler, GAS or syscall stubs.

The trial applies only to a single broad, unsorted `*(.bss .bss.*)` wildcard
in `.ram`. Explicit files, KEEP, SORT, filtered wildcards, initialized data,
COMMON and other script statements retain their ordering. Original section
alignment is preserved. The linker accepts the trial only if ROM shrinks,
RAM does not grow, every declared reference obeys the previous ROM winner's
cycle bound, and fixed/unmarked PC-relative references retain their reach.
Otherwise it restores the original order and relaxation. There is no second
ROM search, island generation or new address-generation sequence.

`--os3k-no-bss-place` disables this stage alone; `--os3k-no-place` disables both
ROM and BSS placement. `--os3k-report` reports accepted or rejected BSS trials.
Native tests cover pointer fixups, stable order, alignment, explicit script
ordering and byte-identical rollback for cycle or RAM regressions.

## Applet startup selection

The SDK defaults to `OS3K_CRT = full`. An applet Makefile can put
`OS3K_CRT = minimal` before including `Makefile.common`; Hello World does so.
The selected companion object `os3k/build/crt0-minimal.o` only tail-dispatches to
`BwProcessMessage`. It is separate from `libos3k.a`, so the normal CRT is not
extracted when this entry is selected. Existing branch relaxation can eliminate
the tail jump when the handler immediately follows it.

A normal linker-script `ASSERT` requires the final applet RAM request to be
zero for minimal startup. Initialized data or BSS, including app-defined arenas
and hidden SDK state, fail the link with a request to use `OS3K_CRT=full`.
MicroPython and Logo use ordinary BSS arrays with explicit four-byte alignment;
there is no SDK heap section or allocator.
Stack locals and ROM constants are allowed; this is a storage constraint,
not a limit on program size. Link-mode stamps record the selected object so
changing the option relinks the applet. No toolchain code or automatic startup
selection is involved.

The full CRT relies on the 68000 ABI's word-aligned A5. Ordinary script
assertions check the image origin and copy/clear lengths. Counts remain 32-bit;
startup still supports allocations larger than 64 KiB. Native execution tests
cover zero, odd-sized, aligned and large storage, relocation, guard bytes and
INIT followed by focus without reinitialization.

## Runtime and validation

Libgcc supplies integer and soft-float arithmetic, including the backported
m68k rounding/shift fixes. Firmware supplies libc. Newlib supplies headers only;
no Newlib libc or libm archive is installed by the supported build. Bundled
MicroPython math and compact Logo math remain the defaults. Picolibc, Musl,
standalone math and lower-precision alternatives remain research.

`make check` runs native relaxation/placement/CRT tests, runtime archive audits,
ELF ABI/layout/pointer tests, setjmp, metadata adapters and uncached errno.
`tests/toolchain/check-images.py` independently checks all packaged headers,
fixup tables, pointer bounds and absence of GOT. Firmware tests are local:

```sh
python3 tests/mame/errno/check.py
python3 research/syscalls/coverage/run.py /tmp/os3k-syscalls
python3 tests/toolchain/accept.py
```

The last two need the workspace's original ROMs and MAME binaries. Neo LCD
checks use local deterministic glyph/bitmap readers, never model inference.
Use disposable guest state. Generated diagnostics are not research inputs.
Current sizes and qualification are recorded in [RESULTS.md](RESULTS.md).
Historical implementation/size findings are retained in
[the research summary](../research/toolchains/native-os3k/STATUS.md) and
[earlier results](../research/toolchains/native-os3k/RESULTS.md). Commit
`ec0bc31` preserves the native runtime baseline. `9739504` checkpoints
the final Python pipeline and its benchmark/RTL refinements.

## Relaxation diagnostics

Add `--os3k-report-sites=FILE` to an OS3K link for a JSON report of the
linker's declared groups: selected form, final footprint, retained padding,
range/pinning reason and modeled cycle cost. It does not infer missing
compiler folds from arbitrary disassembly. Summarize with:

```sh
python3 tests/toolchain/remaining-sites.py path/to/reports
```

Placement now refines the existing six-candidate winner with at most two
local-move rounds. GAS records instruction extents and local branches and
preserves PC-relative relocations, permitting assembly padding removal. Both refinements accept
only smaller ROM with no declared site exceeding its original winner's
modeled cycle cost. Assembly without complete GAS coverage remains fixed. Use
`--os3k-no-compose` and `--os3k-no-runtime-relax` for controlled comparisons;
`--os3k-no-place` disables reordering without disabling runtime shrinking.

For a reproducible same-input comparison, freeze the current sources and
installed toolchain **before** installing the changed tools, then relink:

```sh
python3 tests/toolchain/relaxation-study.py freeze --work /path/to/study
# Build/install the changed linker and libgcc.
python3 tests/toolchain/relaxation-study.py relink --work /path/to/study \
  --mode control --no-compose --runtime /path/to/study/baseline-toolchain/lib/gcc/m68k-elf/12.2.0/libgcc.a
python3 tests/toolchain/relaxation-study.py relink --work /path/to/study
python3 tests/toolchain/remaining-sites.py /path/to/study/artifacts/final \
  --baseline /path/to/study/artifacts/control
python3 tests/toolchain/accept.py --artifacts /path/to/study/artifacts/final
```

The study copies current tracked first-party bytes, pins upstream worktrees
and version metadata, and preserves object/archive inputs. Its Python only
orchestrates links and reads results; stock objcopy extracts all images.
Study directories contain disposable generated tools, objects and images.

## GAS dependency tracking

The OS3K GCC driver passes `--os3k-metadata` to GAS when relative relaxation
is enabled. GAS emits non-allocating instruction-extent and branch records,
and retains local PC-relative relocations. Objcopy and firmware A-line stubs
are unchanged. No assembly-string recognizer or source attribute is used in
GCC. The redundant libgcc branch macros and explicit continuation relocations
have been removed; the existing whole-section opaque marker remains as the
baseline until GAS coverage is verified.

"Unknown" means an unrepresented position dependency, rather than an unknown
mnemonic (which GAS already rejects). Raw `.word`/`.byte` instructions or
inline data leave coverage gaps. Literal PC displacements, unsupported
symbol arithmetic and code-distance aliases prevent certification. Debug
and unwind programs also remain conservative. A symbolic PC reference is
supported because its relocation retains the target; a raw numeric PC offset
has no such target. Pure constants and differences within one unshrunk data
section are safe. The literal `LEA 0(PC)` prefix is accepted only inside an
independently validated compiler address group.

Only complete coverage releases an opaque section, under ld's existing ROM
and cycle guards. Otherwise its footprint is preserved. GCC still refuses
its late instruction-moving pass across inline assembly; GAS certification
only permits safe shrinking, and does not change clobbers or ordering.

## Linker performance and equivalence checks

Address mapping uses BFD section IDs and BFD-owned lookup storage. A small
Fenwick tree maintains prefix cuts after each individual shrink, regrowth and
reset; queries retain the original partial-group boundary behavior. Placement
precomputes invariant same-section/A5 terms and instruction-form costs, and
uses an inverse order vector. Candidate order, pass counts, bounds and
lexicographic tie-breaking are unchanged. No custom hash table, disk cache or
persistent invalidation policy is introduced.

`OS3K_VERIFY_FAST=1` enables the original linear lookups/maps and full scorer
as runtime oracles for the linker itself. It checks optimized answers on each
queried mapping and scored proposal, including the inverse-order lookups.
Use it for qualification rather than timing:

```sh
OS3K_VERIFY_FAST=1 python3 tests/toolchain/check.py \
  --prefix "$PWD/toolchain/build/install/bin/m68k-elf-"
```

The ordinary native suite also exercises the oracle on placement and mapping
boundaries. The frozen-cohort `relaxation-study.py relink` records linker wall
and CPU seconds per image, excluding objcopy and validation. CPU time is null
on hosts without Python's `resource` module. Before/after modes consume the
same checked objects; compare both ELF and flat image bytes. Measurements
and qualification are recorded in `tests/toolchain/link-speed.json` and
`toolchain/RESULTS.md`.
