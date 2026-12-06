# Default ELF ABI promotion

The supported build now uses the patched m68k-elf toolchain directly, with
libgcc and firmware libc. The Python compiler/linker conversion path,
compiler-rt, GOT initialization, GOT padding and D0-to-A0 pointer wrappers
are removed. BFD rejects GOT/PLT objects in OS3K links. GAS, objcopy, A5's
base and the raw A-line opcodes remain unchanged; call islands are absent.

Six markup routines require an explicit boundary: ELF passes their six-byte
result storage in A0; firmware expects A1. Private entry thunks obtain A1
from an extra trailing output argument. Public signatures and result
normalization remain unchanged. These six adapters are required, rather
than redundant pointer-return wrappers.

## ROM/RAM comparison

Baseline: the recorded opt-in ELF/libgcc cohort in checkpoint `ec0bc31`, with
the old SDK calling convention, compact Logo math and bundled MicroPython
math. The baseline source/compiler/runtime hashes and image sizes are in
`tests/toolchain/checkpoint-sizes.json`. That frozen image cohort preceded
the uncached errno addition; no newly linked global libm is involved.
These are comparisons of recorded images against the current source tree,
not a claim to have rebuilt the historical cohort with today's compiler.

All values are bytes. RAM includes each applet's requested heap/storage.
MicroPython profiles are alternatives; a summed four-profile delta is not
an installed-device memory saving.

| Applet | ROM | ROM delta | RAM | RAM delta |
|---|---:|---:|---:|---:|
| BibleWise KJV | 1,306,552 | -184 | 360 | 0 |
| DebugTool | 7,030 | -138 | 468 | -16 |
| FileManager (opt-in) | 4,600 | -104 | 632 | 0 |
| HelloWorld | 1,384 | -22 | 72 | 0 |
| MicroPython Minimal | 113,100 | -88 | 22,864 | 0 |
| MicroPython Core | 156,708 | -376 | 25,984 | 0 |
| MicroPython Basic | 159,572 | -108 | 26,052 | 0 |
| MicroPython Extra | 212,888 | -276 | 79,672 | 0 |
| UCBLogo | 69,192 | -302 | 79,040 | 0 |
| 19 fonts | unchanged | 0 | unchanged | 0 |

The common 28-image measurement cohort saves 1,598 ROM bytes and 16 RAM
bytes. New publication-set entries outside that cohort are not included.

Reproduce from the repository root:

```sh
make toolchain
make -j4
make -C applets/FileManager
python3 tests/toolchain/compare.py
```

## Validation

- Native linker/CRT suite: 32 passed, one explicitly disabled shared-math skip.
  Tests execute independently relocated images on m68000, including near/far
  accesses, folding, calls/tails, local branches, placement and pointer fixups.
- Runtime audit: 107 libgcc objects; no GOT/PLT or Newlib reentrancy state.
- Every defined syscall accounted for: 81 void, 156 D0 scalar, 20 D0 pointer,
  six adapted aggregates and one internal errno getter.
- Nineteen public records and 268 field/size/alignment checks match the
  qualified firmware layouts. Eighteen formerly wrapped pointer services
  pass NULL/non-NULL/argument checks with hostile A0 results. All 264 raw
  A-line opcodes and six assembled A1 thunks are checked. The six C adapters
  execute success/error normalization tests under QEMU.
- Original-ROM execution: all 264 defined syscalls covered, with 219 populated
  AS3000 entries and 264 Neo 3.15 entries exercised; all 21 empty slots and
  the three ROM tables checked. This is execution/type coverage, not an
  exhaustive proof of undocumented prototypes or every ROM branch.
- Original-ROM ABI boundaries pass on AS3000 3.01, Neo 3.01 and Neo 3.15:
  promoted byte/word and 64-bit arguments, direct D0 pointers, aggregate
  storage, register/SP guards and both timer callback/A5 contexts. Newer
  markup slots are only invoked on Neo 3.15, where present.
- Errno read/write qualification passes all three ROMs with both compilers.
- Neo acceptance: 127 local deterministic assertions across four MicroPython
  profiles, REPL/terminal cases, Logo transcript and exact graphics fixtures.
- All 19 fonts: 21,248 glyphs checked at two independent ROM/RAM placements,
  including dirty RAM, pre-init getters and boundary guards.
- Default publication images pass independent header/fixup/bounds/no-GOT
  checks. Host font tests (31), LCD/bitmap tests (30), console parser,
  fortify defaults, applet IDs and documentation links pass.

CI now builds GCC, binutils and libgcc from checksum-pinned source releases,
then runs the public compiler/runtime/ABI/image checks and builds publication
artifacts. Private-ROM Neo/syscall runs remain local. Linux is qualified;
macOS and native Windows host builds have not been qualified.

## Cycle-bounded relaxation refinements

Compared against the pre-refinement default ELF build based on `5975366`,
using the same frozen objects and archives, compact Logo math and bundled
MicroPython math.
`tests/toolchain/relaxation-sizes.json` records source/tool/runtime hashes and
all 28 image sizes. Every control image is byte-identical to the baseline.
The reporting option itself changes no image bytes.

| Applet | Previous ROM | Refined ROM | ROM delta | RAM delta |
|---|---:|---:|---:|---:|
| BibleWise KJV | 1,306,552 | 1,306,528 | -24 | 0 |
| DebugTool | 7,030 | 6,984 | -46 | 0 |
| FileManager | 4,600 | 4,600 | 0 | 0 |
| HelloWorld | 1,384 | 1,384 | 0 | 0 |
| MicroPython Minimal | 113,100 | 112,636 | -464 | 0 |
| MicroPython Core | 156,708 | 156,376 | -332 | 0 |
| MicroPython Basic | 159,572 | 159,224 | -348 | 0 |
| MicroPython Extra | 212,888 | 212,560 | -328 | 0 |
| UCBLogo | 69,192 | 68,764 | -428 | 0 |
| 19 fonts | unchanged | unchanged | 0 | 0 |

The cohort total is 1,970 fewer ROM bytes, with unchanged RAM. The four
MicroPython profiles remain installation alternatives. Libgcc metadata alone
saves 1,824 bytes; placement composition alone saves 112. Composition after
runtime shrinking saves another 146 bytes, including their interaction.

The additive patches change BFD/ld and libgcc assembly metadata. All 107
libgcc members retain identical allocated section contents before linking.
Twenty assembly members opt into shrinking; their direct local branches
and nontrivial PC-relative continuations are checked by the archive audit.
GAS and objcopy binaries are byte-identical to the baseline, and A-line
stubs are unchanged. No islands or added runtime instructions are used.

The remaining-site report covers 29,112 declared groups. All 28,393 sites
shared with the old library satisfy their modeled cycle bounds. New stages
also enforce bounds inside ld against the original placement winner. This
is a static addressing/branch cost check, not a whole-program benchmark.

Retained padding falls from 1,232 to 114 bytes across the cohort. The
remaining padding is 108 bytes in MicroPython's opaque `gc_collect` assembly
and six in `_OS3K_AppletHeaderByIndex`. There is no libgcc padding left.
The 526 full-width non-branch sites and 650 split forms mostly reflect ROM
reach. Frequent far targets include `m_free`, `mp_obj_print_helper`, `memcpy`,
`mp_raise_msg` and `mp_printf`. There are no full-width RAM sites in this
cohort. The 6,914 address-producing sites include escaping/live pointers;
they are not evidence of 6,914 missed operand folds. Full local branches
outside byte reach are similarly not automatically removable.

Validation: `make check` passes, including 33 native tests plus the intended
shared-math skip, runtime archive checks and SDK/ELF ABI QEMU checks. The new
native regression covers runtime shrinking with placement disabled, relocated
continuations, padding removal, report transparency and the opaque control.
Reproduction commands are in `toolchain/README.md`; generated study images,
objects and emulator diagnostics are disposable.
Neo acceptance passes all 127 deterministic local assertions across four
MicroPython profiles, including REPL cases, Logo text and exact graphics.
Disposable flash/RAM and LCD diagnostics were removed by the harness.

## GAS metadata replaces assembly annotations

The following compares against the immediately preceding refinement build
above, using the same first-party sources except for linker-script discard
entries for the new non-allocating metadata. Both builds use the same Git
version and source-date epoch. Hashes and all 28 footprints are recorded in
`tests/toolchain/gas-sizes.json`.

| Applet | Pre-GAS ROM | GAS ROM | ROM delta | RAM delta |
|---|---:|---:|---:|---:|
| BibleWise KJV | 1,306,528 | 1,306,520 | -8 | 0 |
| DebugTool | 6,984 | 6,984 | 0 | 0 |
| FileManager | 4,600 | 4,600 | 0 | 0 |
| HelloWorld | 1,384 | 1,384 | 0 | 0 |
| MicroPython Minimal | 112,636 | 112,584 | -52 | 0 |
| MicroPython Core | 156,376 | 156,360 | -16 | 0 |
| MicroPython Basic | 159,224 | 159,196 | -28 | 0 |
| MicroPython Extra | 212,560 | 212,528 | -32 | 0 |
| UCBLogo | 68,764 | 68,764 | 0 | 0 |
| 19 fonts | unchanged | unchanged | 0 | 0 |

The cohort saves another 136 ROM bytes with unchanged RAM; MicroPython
profiles remain alternatives. All 114 bytes of retained NOP padding are
removed. Placement/branch choices account for the net difference from 114.
All 29,112 matching declared sites satisfy their pre-GAS modeled cycle bounds.

GAS now preserves locally resolved PC-relative relocations, records local
branches and certifies complete instruction coverage. The GCC assembly-string
recognizer draft is removed. GCC only passes the GAS option and distinguishes
permanently fixed debug code from potentially certifiable opaque assembly.
The 375 libgcc branch wrappers and six manual continuation relocations are
removed; libgcc's allocated input section contents remain identical across
all 107 members. The same holds for 772 applet/font objects. The compiler's
late instruction-moving pass still refuses inline assembly.

Unknown means a dependency not represented by the supported contracts. Raw
encoded instructions/data leave instruction-coverage gaps. Numeric PC offsets
and unsupported code-label arithmetic cannot be remapped safely. Code-distance
aliases/conditional expressions may conservatively block the whole object's
certification. Debug/unwind metadata is also excluded. Symbolic PC targets,
ordinary constants and differences within an unshrunk data section are
supported. Unknown mnemonics remain ordinary GAS errors.

Validation: `make check` passes, including 34 native tests and the intended
shared-math skip, the runtime audit and SDK ABI tests. Regressions cover local
word/byte branches, cross-section byte branches, DBRA, continuation LEAs,
byte-branch PC bias next to deleted bytes, raw encodings, numeric PC offsets,
code-distance expressions/aliases, fixed sections and unwind metadata. Neo
acceptance passes all 127 deterministic local assertions across four profiles,
including Logo text and exact graphics. Disposable guest diagnostics are
removed by the harness. Objcopy is byte-identical to the pre-GAS binary, all
264 A-line opcodes remain unchanged, and no islands are introduced.

For this assembler transition, freeze a cohort before and after installing
the toolchain (the assembler must run again), rather than just relinking old
objects. Use `relaxation-study.py freeze` for both, `relink` to obtain reports,
`remaining-sites.py --baseline` for cycle checks and `accept.py --artifacts`
for deterministic Neo acceptance. The previous same-object linker-only
procedure remains useful for BFD/ld changes.

All 28 images relinked with the final installed linker are byte-identical to
the Neo acceptance inputs. Completed comparison links can be resumed with
`relink --resume`; unchanged tools/runtime/options and frozen input hashes
are checked before reuse, and images/reports are independently validated.

## Link-time measurements

Single sequential runs of the final installed linker on the frozen GAS-enabled
cohort, with compilation, objcopy and Python validation outside the timer.
Wall and child CPU time were nearly identical. These are individual samples,
not a statistical benchmark. Extra contains 1,411 movable sections.

| Image / policy | Link seconds | ROM bytes |
|---|---:|---:|
| MicroPython Extra, default | 44.9 | 212,528 |
| Extra, `--os3k-no-compose` | 42.1 | 212,528 |
| Extra, `--os3k-no-place` | 5.6 | 222,556 |
| UCBLogo, default | 4.9 | 68,764 |
| HelloWorld, default | 0.011 | 1,384 |

Default and no-compose Extra images are byte-identical to the accepted image;
RAM remains 79,672 bytes for all three policies. Placement saves 10,028 ROM
bytes in Extra. Its approximately 39-second incremental cost includes search
and repeated native relayout/relaxation; this experiment does not attribute
that cost to individual functions. Composition adds approximately 2.8 seconds
in this sample and changes no Extra bytes. It benefits other cohort images,
so this is not a recommendation to disable it globally.

The historical Python full-search link/package measurement was 27.4-28.1
seconds on different inputs (see `research/function-placement-extra/ORIGINAL-SEARCH.md`).
Its 66,000-proposal C scorer took 3.8-3.9 seconds. Native linking therefore
still needs performance work on the largest images. Useful equivalent
techniques from that research include prefix-sum/binary-search address
projection, invocation-local projection reuse and precomputed dense scoring.
The current mapper still scans a linked section list and section groups;
the local-move scorer rebuilds positions and revisits every reference.
Invariant same-section branches and A5 references can also be scored once
per frozen model rather than for every proposed order.

## Equivalent linker acceleration

The search policy and emitted output are preserved. BFD-owned direct lookup
by section ID replaces repeated list scans. A Fenwick prefix-sum mapper keeps
exact live cuts after each shrink, regrowth and reset. Placement precomputes
invariant references and instruction-form byte/cycle costs, and uses an inverse
order vector. This applies the earlier prefix-projection and precomputed-scorer
research without changing candidates, passes, acceptance or tie-breaking.
There is no custom hash table or persistent cache.

The same frozen 28-image cohort was relinked with the saved pre-optimization
linker and the optimized linker, in sequential runs with identical report
settings. The timer covers ld only, including its site report; compilation,
objcopy and Python validation are outside it. Input/runtime/tool hashes,
individual timings and unchanged footprints are in
`tests/toolchain/link-speed.json`.

| Image | Before seconds | After seconds |
|---|---:|---:|
| BibleWise KJV | 0.583 | 0.126 |
| DebugTool | 0.061 | 0.020 |
| FileManager | 0.033 | 0.012 |
| HelloWorld | 0.005 | 0.004 |
| MicroPython Minimal | 15.705 | 2.244 |
| MicroPython Core | 29.475 | 3.630 |
| MicroPython Basic | 30.883 | 3.911 |
| MicroPython Extra | 55.155 | 6.786 |
| UCBLogo | 5.326 | 0.894 |
| Complete 28-image cohort | 137.275 | 17.659 |

These per-image numbers are single observations. A separate default Extra
benchmark, without the site JSON report, alternated old/new linkers three
times on identical inputs after other qualification jobs completed:

| Linker | Wall samples, seconds | Median | Median CPU seconds |
|---|---|---:|---:|
| Before | 62.116, 63.277, 59.840 | 62.116 | 61.607 |
| After | 7.990, 8.569, 8.326 | 8.326 | 8.307 |

That is a 7.46x median speedup in these paired runs. Historical single-sample
times above differ as host throughput varies; all repeated runs have the
same accepted Extra image hash. Peak linker RSS is approximately 26-27 MiB
before and 28 MiB after.

All 28 complete ELF files and all 28 packaged images are byte-identical, with
zero ROM/RAM deltas and unchanged forms/cycle bounds at 29,112 declared sites.
The native suite passes 35 tests with the intended optional-math skip. It
includes an oracle regression covering starts/interiors/ends of shrinking
groups, near/far RAM and ROM, plus placement comparisons. A full Extra link
also passed with every optimized lookup/map and proposal score checked
against the retained reference implementations. Its deliberate duplicate
work is excluded from performance measurements.

`make check` and runtime/SDK ABI checks pass, including all 264 unchanged
A-line opcodes. Neo acceptance passes all 127 deterministic local assertions
across four MicroPython profiles and Logo text/graphics; disposable guest
diagnostics are removed by the harness. GCC, GAS and objcopy sources and
installed binaries are unchanged by this acceleration. No islands or target
instruction changes are introduced.

To reproduce, freeze once, preserve the old ld binary, then run `relink` with
two tool prefixes and mode names against that same study manifest. Each mode
writes per-image `.timing.json` records and aggregate JSON. Check both ELF and
flat byte identity, and run `accept.py` against the optimized artifact set.
For isolated default timings, time the captured Extra ld command without
`--os3k-report-sites`, alternating saved/optimized ld binaries; retain the same
objects, archives, script and flags. Verification mode is intentionally off
for timing and on for the separate reference-oracle qualification.

## Stable bulk-last BSS placement

The linker now tries moving BSS input sections of at least 32 KiB after the
ordinary BSS sections, preserving relative order within both groups. This
runs after the unchanged fast ROM search. It uses existing ld statement
nodes and the existing relaxation/cycle checks; GCC, GAS, objcopy and A-line
stubs are unchanged. The new patch touches only `ld/emultempl/m68kelf.em`.
Explicit KEEP/SORT/file/filter ordering is preserved. Trials that fail the
cycle/reach checks, increase RAM or do not reduce ROM are rolled back.

The comparison uses the current workspace source snapshot (including the
SDK/applet edits already present), with identical objects, archives, script
and flags for both linkers. It does not compare against the older checkpoint
or attribute unrelated applet improvements to BSS placement.

| Image | Before ROM | After ROM | ROM delta | RAM before/after |
|---|---:|---:|---:|---:|
| MicroPython Extra | 211,964 | 211,328 | -636 | 79,620 |
| Logo | 71,740 | 67,504 | -4,236 | 78,988 |
| Other 26 images | unchanged | byte-identical | 0 | unchanged |

All 28 images together save 4,872 ROM bytes with zero RAM delta. Every other
MicroPython profile is unchanged; installation alternatives are not added
together as if installed simultaneously. All 958 formerly far RAM references
become near. The complete report matches all 28,759 declared sites, with
989 lower modeled cycle costs and no cycle regressions. Moving the arenas
also permits a few additional PC-relative/branch shortenings without a new
ROM search. Unmarked instructions are outside the declared-site cycle count;
fixed/unmarked PC-relative reach remains checked by the existing linker.

Extra's `mp_state_ctx` moves from A5+0x1343c to A5+0x343c; its heap moves from
A5+0x343c to A5+0x3704. Logo's arena moves from A5+0xc54 to A5+0x348c;
`Unbound` moves from A5+0x111a4 to A5+0x11a4. A5 remains unshifted and both
64 KiB workspaces retain their size and alignment.

With `--os3k-no-bss-place`, all 28 complete ELF files and packaged images
match the saved pre-change linker byte-for-byte. The native suite passes
42 tests with one optional-math skip. New tests cover relocated initialized
pointers, stable BSS order/alignment, preserved KEEP/SORT ordering, and exact
rollback for a slower heap access or alignment-induced RAM growth.
Neo acceptance passes all 141 local deterministic assertions across the four
MicroPython profiles, extended native-key REPL and Logo text/graphics. The
runner removes its disposable emulator state and LCD diagnostics.

To reproduce, let `old` name a pre-BSS toolchain installation and choose a
fresh disposable `work` directory. Freeze before replacing that installation:

```sh
python3 tests/toolchain/relaxation-study.py freeze --work "$work" --prefix "$old"
./toolchain/build.sh binutils
python3 tests/toolchain/relaxation-study.py relink --work "$work" --prefix "$work/baseline-toolchain" --mode control
python3 tests/toolchain/relaxation-study.py relink --work "$work" --mode bulk
python3 tests/toolchain/relaxation-study.py relink --work "$work" --mode disabled --no-bss-place
python3 tests/toolchain/remaining-sites.py "$work/artifacts/bulk" --baseline "$work/artifacts/control"
python3 tests/toolchain/check.py --prefix "$PWD/toolchain/build/install/bin/m68k-elf-"
python3 tests/toolchain/accept.py --artifacts "$work/artifacts/bulk"
```

Compare complete ELF and packaged bytes in `control` and `disabled`; images
with no size change must also match `bulk` byte-for-byte. The freeze includes
non-ignored untracked source files, so current SDK/applet development files
are not silently omitted. The binutils build stage refreshes the installed
content ID so existing Make mode stamps invalidate stale linked images.
Machine-readable sizes, source/tool identifiers and verification summary:
`tests/toolchain/bss-sizes.json`. Emulator state and LCD diagnostics are
created in disposable sessions and removed by the acceptance runner.
