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
  AS3000 entries and 264 Neo 3.21 entries exercised; all 21 empty slots and
  the three ROM tables checked. This is execution/type coverage, not an
  exhaustive proof of undocumented prototypes or every ROM branch.
- Original-ROM ABI boundaries pass on AS3000 3.01, Neo 3.01 and Neo 3.21:
  promoted byte/word and 64-bit arguments, direct D0 pointers, aggregate
  storage, register/SP guards and both timer callback/A5 contexts. Newer
  markup slots are only invoked on Neo 3.21, where present.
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
