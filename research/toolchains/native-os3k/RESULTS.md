# Late folding, shared bases and placement results

Measured December 4, 2026, from frozen source cohort SHA-256
`1ed81c6a3421413fc8ae15739f2846de25ea04bb22d5defa7f6b90cdf30b51cf`.
The nine rows include four alternative MicroPython levels; totals are comparison
aggregates, not simultaneous device allocations. GAS, objcopy, the common SDK CRT
and A-line syscall stubs remain unchanged. Native builds use the isolated
`crt0-native.S` dispatcher variant.

Python includes its complete placement/island pipeline. The no-islands control
sets `OS3K_PC_ISLANDS=0`. Native uses GCC declarations, BFD/ld shrinking and
stock objcopy, with size-first placement and no islands or A-line special cases.

| Image | Python ROM | Python no islands | Native ROM | Native − Python |
| --- | ---: | ---: | ---: | ---: |
| BibleWise | 1,306,868 | 1,306,868 | 1,306,992 | +124 |
| DebugTool | 7,506 | 7,506 | 7,414 | -92 |
| FileManager | 4,714 | 4,714 | 4,704 | -10 |
| HelloWorld | 1,434 | 1,434 | 1,406 | -28 |
| MicroPython basic | 159,908 | 160,208 | 159,824 | -84 |
| MicroPython core | 157,336 | 157,420 | 157,152 | -184 |
| MicroPython extra | 213,060 | 213,520 | 213,516 | +456 |
| MicroPython minimal | 113,756 | 113,836 | 113,224 | -532 |
| UCBLogo | 70,492 | 70,492 | 70,672 | +180 |
| **Total** | **2,035,074** | **2,035,998** | **2,034,904** | **-170** |

Native saves **170 bytes versus full Python**, **1,094 versus Python without
islands**, and **4,732 versus the previous native build** (2,039,636 bytes).
Per-image differences remain; aggregate savings do not imply every image wins.
With this same compiler, disabling native placement increases ROM to 2,064,614
bytes: final placement saves 29,710 bytes.

Aggregate native static RAM is **235,016 bytes**, **1,108 below full Python**.
Eight variants have no GOT. DebugTool retains its handwritten assembly
`g_busError@GOT.w(%a5)` reference: one four-byte entry and the twelve-byte GNU
header. All 19 fonts remain byte-identical.

## Implemented scope

- The native CRT dispatcher is a declared tail group; all its local branches
  have repair metadata. Initialization and ordinary GOT support remain intact.
- Local fall-through branches are deleted, and byte-branch reach uses the full
  signed range except the reserved zero encoding. Opaque footprints remain fixed.
- A post-allocation GCC pass folds surviving address definitions into supported
  memory operations, integer comparisons and direct calls. It checks liveness,
  intervening definitions, argument overlap and pointer-result overlap. It does
  not change the generic m68k allocator or enable the earlier cost experiments.
- Shared ROM bases reuse an already known preserved A2/A3/A4/A6 function address.
  `.os3k.regions` authorizes short calls through it, with the full relative
  fallback retained. There is no new base setup, register reservation or frame.
  Dead caller metadata is ignored before resolving its discarded anchor.
- Placement scores predicted instruction bytes and clusters source/target and
  shared-anchor/target edges. Bounded auxiliary proposals are planned without
  shared-base hints, then measured with all valid shared forms enabled. Actual
  final ROM size and ordinary branch reach decide acceptance.

A diagnostic relink removing only `.os3k.regions` from temporary object copies
uses 268 more ROM bytes in aggregate. This includes placement interactions; it
is not a sum of isolated call-instruction savings. Both relinks pass the fixup
and flat-size audits.

Arbitrary new shared-base allocation, complex restored tail epilogues and further
RTL families are deferred. Earlier allocation/cost trials are historical and
documented separately in [experiments](experiments/README.md).

The CRT GOT loop is still included for compatibility with ordinary static objects.
Removing it after eliminating DebugTool’s legacy reference is a future default-mode
change, not part of these measurements. The loop occupies 22 bytes per applet;
final linked savings can also depend on placement. Native zero-GOT images have no
reserved dummy GOT entry. Normal data/section alignment remains.

## Validation

- **34 focused tests pass**, including late comparisons, shared-base reach and
  fallback, dead metadata GC, fall-through deletion, call/result overlap,
  ordinary GOT semantics and unchanged A-line entry stubs.
- Native CRT execution passes QEMU m68000 across O0/Os/O2, frame-pointer modes,
  independent ROM/RAM placements, 40/80 KiB gaps, dirty RAM, initialized pointers,
  hidden structure results, switches/computed gotos and all 32 CCR fixtures.
  An ordinary GOT fixture separately exercises the retained CRT GOT loop.
- **28 images pass** the independent production fixup oracle and exact header /
  flat-image size audits. All 19 fonts are identical.
- **127 Neo assertions pass** on final images: 91 extra (including Logo text /
  graphics), plus 12 each minimal/core/basic. The canonical local RAM/glyph/bitmap
  harness used disposable flash/RAM. Captures were removed; no model vision was
  used.
- Exported patches reproduce the tested GCC/BFD/ld sources exactly when applied
  to pristine upstream files. GAS and objcopy remain system binaries.

Reproduce with [README.md](README.md): rebuild, run `tests/check.py`, compare
`python`, `python-no-islands`, `native-fold` and `native-full`, then `accept.py`.
`tests/compare_shared_bases.py` provides an optional temporary-object diagnostic
ablation; it is not part of native production linking. Generated images, logs and
RAM samples are disposable. Size policy is not a measured throughput guarantee.

## A-line inlining estimate: not useful

December 4, 2026: sources frozen at `e595fb8f2209`, with MicroPython upstream
`0fd6c573ea815774668bbb16b8e197c8822368b2` and private snapshots of the available
native GCC/ld binaries, independent of the concurrent compiler rebuild.

| Image | Baseline ROM | All eligible normal calls: growth | Selective normal calls: saving | Selective including tails: saving |
| --- | ---: | ---: | ---: | ---: |
| BetaWriter production Neo | 57,748 | 474 | 2 | 28 |
| MicroPython minimal | 113,224 | 88 | 4 | 28 |
| MicroPython core | 157,152 | 80 | 10 | 34 |
| MicroPython basic | 159,824 | 88 | 6 | 30 |
| MicroPython extra | 213,516 | 72 | 16 | 40 |

These are fixed-layout estimates, not transformed/relinked image sizes. Most
calls already occupy two or four bytes. The small selective savings do not
justify implementing this optimization; retain the existing syscall stubs.

Reproduction: archive the source revision and pinned MicroPython upstream into
a disposable tree; use `compare.py`'s native relative/placement overlay to build
the SDK, production Neo BetaWriter and all four MicroPython levels. Freeze the
compiler/linker binaries before building. Read final ELF `R_68K_NONE` group
sites and decode branch, relative call/address and restore-only tail sequences
against named two-byte entries from `os3k/syscall.c`. Replace eligible normal
calls with six bytes (`PEA return(PC)` plus A-line), and tails with two bytes,
preserving epilogues. Selective policy chooses only shorter replacements.
Credit two bytes per stub only when every reference is replaced; retain cached
register targets and address-taken entries. Do not credit placement cascades,
register allocation or frame changes. All retained stubs were accounted for;
baseline flat sizes, independent fixup tables and frozen tool hashes passed.
Temporary builds, binaries, counting script and raw records were discarded.
