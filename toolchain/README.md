# OS3K ELF toolchain

The default SDK uses checksum-pinned GCC 12.2.0 and binutils 2.40 targeting
`m68k-elf`. Patches are applied to GCC, libgcc, BFD and ld. GAS and objcopy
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
padding. The dispatcher participates in relaxation. DebugTool's bus handler
uses a checked direct A5 displacement. No call islands or A-line inlining,
cloning or replacement is enabled.

Build mode stamps use the toolchain content ID and compile/link flags to
invalidate stale local objects and images. They are simple Make dependencies,
not code converters. The SDK archive is rebuilt atomically from its object
list, so removed compiler-rt members cannot linger.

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
