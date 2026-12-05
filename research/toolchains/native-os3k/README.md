# Opt-in native OS3K toolchain

This prototype builds applets with GCC → ld → ordinary objcopy, without
Python assembly/ELF rewriting. Production defaults remain unchanged.
Current decisions, sizes and validation are in [STATUS.md](STATUS.md).
[RESULTS.md](RESULTS.md) records the earlier Linux-target checkpoint;
commit `e595fb8` preserves its full implementation notes and build guide.

## Current configuration

- Checksum-pinned GCC 12.2.0 and binutils 2.40, targeting `m68k-elf`.
- GCC/BFD/ld carry the OS3K patches; GAS and objcopy sources are unchanged.
- Upstream 2023/2025 m68k libgcc soft-float fixes are backported.
- Libgcc plus firmware libc; MicroPython's bundled math and compact Logo.
- Newlib 4.2 supplies headers. Shared libm/support and libc archives are not
  installed by the normal runtime build. Picolibc and Musl are experiments.
- Existing SDK ABI, A5 convention, applet header and A-line stubs retained.
  This is an ELF target with SDK overrides, not the unmodified ELF ABI.
- SDK errno is a writable lvalue backed by an uncached firmware-cell helper;
  its raw getter remains an unchanged internal syscall stub.
- Size-first native placement; no islands or A-line inlining/cloning.

The compiler defaults include m68000, soft float, separate data, OS3K
relaxation, short enums, omitted frame pointers, the tested alignment
policy, disabled store merging and disabled fortify wrappers. Optimization
and section splitting remain build choices. MicroPython retains its
explicit full-size enums and integer alignment. Special objects can use
`-mno-sep-data -mno-os3k-relax`. Changing CPU/float ABI needs matching runtimes.

## Build and validate

From the workspace root, use a host C/C++ compiler, GNU make,
GMP/MPFR/MPC, curl, patch, tar and xz:

```sh
betawise/research/toolchains/native-os3k/build.sh all
make -f betawise/research/toolchains/native-os3k/Makefile
python3 betawise/research/toolchains/native-os3k/tests/audit_runtime.py \
  --prefix "$PWD/.research-work/os3k-elf-toolchain/install/bin/m68k-elf-"
python3 betawise/research/toolchains/native-os3k/tests/check.py \
  --prefix "$PWD/.research-work/os3k-elf-toolchain/install/bin/m68k-elf-"
```

`NATIVE_WORK` changes the isolated build/install root; `JOBS` defaults to
four. Stages are `binutils`, `gcc`, `runtime`, `all`, and explicit optional
`math`. Builder-owned trees with the exact prior patch stamp can receive
this libgcc backport in place; unknown patch stamps are rejected.

Focused tests also need Linux m68k cross tools, qemu-user and pyelftools;
those tools construct the execution harness, not the bare-metal runtime.
Neo acceptance needs the workspace emulator, firmware and Pillow fixtures.
Screens are checked locally and deterministically with disposable guest state.

```sh
python3 betawise/research/toolchains/native-os3k/compare.py \
  --work .research-work/os3k-elf-toolchain/softfloat-comparison \
  --prefix .research-work/os3k-elf-toolchain/install/bin --modes native-full
python3 betawise/research/toolchains/native-os3k/accept.py \
  --artifacts .research-work/os3k-elf-toolchain/softfloat-comparison/artifacts/native-full
```

The comparison freezes inputs and restores its private source overlay.
It checks compiler/runtime hashes, native fixups and flat/header sizes.
A new SDK snapshot is a new source cohort: reproduce historical numbers
with that cohort's source/manifest, not a later working tree. Generated
images, maps, logs and LCD captures are disposable outputs.

## Compiler/linker contract

GCC declares full-width PC/A5-relative address groups using ordinary ELF
relocations and `.os3k.groups` metadata. Symbol location need not be known
at compile time. Address formation preserves CCR and its destination;
folding requires a register-death/overwrite proof. Loads, stores and
arithmetic retain their flag and volatile-access behavior.

Supported folds cover common scalar loads/stores, integer arithmetic and
comparisons, address pushes, normal calls and tail calls. Late folding
operates after allocation; it does not replace the general m68k allocator.
Existing preserved ROM-region bases may be reused without reserving new
registers or adding initialization. Experimental early allocation/cost
changes were larger and remain unapplied in [experiments](experiments/README.md).

BFD validates group instructions, relocations and extents, then selects
near PC/A5 forms or full-width arithmetic/indexed forms. GCC records local
branches and switch relationships in `.os3k.edges`; shrinking repairs their
locations and targets. Opaque assembly retains its footprint with padding.
Out-of-range groups widen and pin rather than oscillate.

Placement tries bounded candidates after archive selection and GC, measuring
actual relaxed sizes. KEEP regions and symbol providers are preserved.
`--os3k-no-place` disables placement; `--os3k-speed-placement` additionally
rejects modeled per-reference cycle regressions. Size-first placement is
not a measured whole-program speed guarantee.

The linker emits the initialized-data pointer fixup table in one final
link. Stock objcopy extracts the image using its existing load addresses.
Ordinary unmarked GOT objects remain supported. DebugTool retains one
handwritten GOT reference, and the isolated CRT still handles legacy GOTs.
Removing them is deferred until promotion. No SDK/compiler A-line-specific
optimization is enabled.

## Optional math research

`build.sh math` explicitly installs standalone Newlib-derived libm and
separate four-byte errno/signgam support objects in the isolated prefix.
It does not change default links. Request `--logo-math full` or
`--micropython-math standalone` explicitly; the next normal runtime build
removes those optional archives. Math audit/tests then need `--math`.
`--builtins compiler-rt` remains available for controlled comparisons.

The library experiment helpers build into separate prefixes and never
install a libc into the working toolchain. See [STATUS.md](STATUS.md) for
versions, profiles, conclusions and reproduction commands.
