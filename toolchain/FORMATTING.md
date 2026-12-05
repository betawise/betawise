# GCC/binutils patch formatting

The twelve existing GCC 12.2.0/binutils 2.40 patches were regenerated in
application order from their pinned release sources. C/C++ uses GNU brace,
spacing, indentation, declaration and wrapping conventions. GCC machine
description action blocks, ld's generated C fragments, Makefile continuations
and libgcc assembly indentation received syntax-aware whitespace cleanup.
The upstream soft-float backport identifiers remain in the patch preamble.

Code tokens and string/character literals compare equal before and after.
Raw assembly strings remain exact. Non-C files retain the same non-whitespace
content after removing Makefile line continuations. All twelve regenerated
patches apply with zero fuzz and no offsets. Existing backport comment wording
is retained; the GNU checker also reports expected C-only syntax warnings on
RTL, assembly effective addresses and literal diagnostic/help text.

Verification uses a separate toolchain tree, the original build configuration
and the immutable first-party source cohort recorded in `gas-sizes.json` and
`link-speed.json`. No current uncommitted SDK/applet changes participate.
Both GCC/GAS compilation and ld linking are repeated, including all libgcc
members. The control objcopy remains the unmodified binutils implementation.

To repeat a paired check, capture the pre-format toolchain and cohort with
`tests/toolchain/relaxation-study.py freeze`. Build the formatted toolchain
in a fresh `TOOLCHAIN_WORK` with `toolchain/build.sh all`. Copy the frozen
first-party sources and private Git metadata into a second study directory;
keep its revision, tags and `SOURCE_DATE_EPOCH` fixed. Rebuild SDK, fonts,
HelloWorld, DebugTool, FileManager, UCBLogo, BibleWise KJV and all four
MicroPython variants with the new prefix. Compare complete `.elf` and
`.OS3KApp` files, not only sizes or allocated sections. The original shared
upstream source links must still point to the same pinned revisions.

Run the native/runtime checks from the clean commit with that prefix, then
run the canonical local
Neo reader against the rebuilt artifacts:

```sh
python3 tests/toolchain/check.py --prefix "$prefix/bin/m68k-elf-"
python3 tests/toolchain/audit_runtime.py --prefix "$prefix/bin/m68k-elf-"
python3 tests/toolchain/accept.py --artifacts "$rebuilt/artifacts/baseline"
```

The machine-readable formatting comparison records patch, tool, runtime,
source and complete image hashes. Captures, raw LCD data, emulator state and
build logs are disposable; no screenshot/model oracle is used.

## Result

All 28 rebuilt packaged images are byte-identical, with zero ROM/RAM delta.
All 107 libgcc members retain identical program sections. The native suite
passes 35 tests with one optional-math skip; the runtime audit passes all
107 objects. Neo acceptance passes all 127 local deterministic assertions.

With the original objects/runtime held fixed, the formatted linker preserves
all 28 complete ELF files and packaged images byte for byte. A fresh configure
run recognizes CFI and other assembler capabilities missed by the older cached
configuration, and no longer passes `--traditional-format`. Consequently seven
fresh-build ELF files differ in non-allocated symbol/relocation metadata, and
the runtime archive's discarded `.eh_frame` data differs. All retained ELF
sections and every installed image remain exact. These environment differences
are recorded separately from the strict identical-input linker comparison;
the cleanup changes no compiler specifications, configure logic or runtime
behavior.

Hashes and results: `tests/toolchain/formatting-sizes.json`.
