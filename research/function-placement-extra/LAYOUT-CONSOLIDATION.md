# One canonical OS3K layout, two placement policies

Historical measurement record. The experimental replay scripts and generated
artifacts named below were disposable and have been removed. Their paths describe
the original measurement, not maintained reproduction entry points. See
[README.md](README.md) for current reproduction commands and
[ORIGINAL-SEARCH.md](ORIGINAL-SEARCH.md) for the final full mode.

`os3k/os3k.lds` is now the only maintained full linker layout. It retains the
existing flat default. Its marked placement block is the only region varied by
`tools/linker_layout.py`:

- **Flat:** all `.text*`, then all `.rodata*`.
- **Grouped:** code and constants together per input, with `Resources.o` last.
- Optimizer-selected object/section order and call islands are derived from the
  same canonical layout, retaining the shared headers, RAM/GOT layout, fixups,
  startup layout, direct-entry assertions and footer. The offset-zero reservation
  in the frozen measurement SDK was later superseded by the bounded fixup table
  in the current SDK; this consolidation preserves the current canonical ABI.

`RODATA_LAYOUT=grouped` still works, including `OS3K_FIXUPS=0`. Make generates
`$(BUILD)/os3k-grouped.lds` (or the normal mode directory if BUILD is unset).
Canonical-layout and renderer changes invalidate this derived file and the
link stamp. Generation is atomic and preserves timestamps when content is
unchanged. Flat remains the default, and custom scripts are not automatically
replaced unless they exactly match a canonical rendered policy.

The duplicate source `os3k/os3k-grouped.lds` has been removed. The compiler/linker
adapter accepts that old pathname as a compatibility alias and generates the
mixed policy internally. Bare GNU ld users should use Make or explicitly run:

```sh
python3 tools/linker_layout.py grouped --output build/os3k-grouped.lds
```

Then pass the generated file to `ld -T`. Frozen historical templates can still be
read by the renderer; they are not a second maintained layout.

## Byte-for-byte Extra verification

These are full `.OS3KApp` image comparisons, including the header, initialized
data, relocation table, executable bytes, padding and footer. ELF diagnostic
filenames/symbol-table strings are not the byte-identity target.

| Path | Before ROM | After ROM | Before/after SHA-256 |
|---|---:|---:|---|
| Native GNU ld, flat, no optimizer | 224,200 | 224,200 | identical |
| Native GNU ld, grouped, no optimizer | 224,300 | 224,300 | identical |
| Makefile, flat, optimizer disabled | 224,200 | 224,200 | identical to flat reference |
| Makefile, grouped, optimizer disabled | 224,300 | 224,300 | identical to grouped reference |
| Makefile, flat, optimizer enabled | 214,056 | 214,056 | identical to optimized reference |
| Makefile, grouped, optimizer enabled | 214,056 | 214,056 | identical to optimized reference |
| Improved cold section ordering | 213,912 | 213,912 | identical to improved reference |

All cases use the same frozen compiled objects and archives; only linker layout
selection/generation changes. Original input objects were not recompiled or
modified. The Makefile tests exercise the actual common build recipes and
policy-generation dependency, including the raw GNU linker path with optimization
disabled. Verification jobs were allowed to run concurrently; elapsed logs are
not a performance benchmark.

Mixed layout is valid without optimization, but it is not cost-free or
byte-equivalent to flat layout. For this Extra build it uses **100 additional ROM
bytes**, with identical RAM usage of 84,896 bytes and a 5,252-byte GOT. Thus the
existing default and explicit policy switch are preserved. Consolidation itself
changes neither policy's output.

## Zero-GOT and other checks

The zero-offset reservation remains in the canonical layout and is inherited by
both policies. The existing real-startup pointer-rebasing tests now generate
their selected policy from that canonical source. They execute on QEMU
`-cpu m68000` with both zero and retained GOTs, checking ROM/RAM pointer rebasing,
literal constants and the direct-entry zero-RAM ABI.

**31 tests passed**: five layout/CLI/compatibility tests, five build dependency
and packaging tests, five ELF/rebasing tests, eight island/projection tests and
eight section-order tests. The layout tests also check custom-script protection,
invalid-marker rejection, no-op generation timestamps and the old adapter alias
with no optimizer records. Both policies are tested in that fallback path.

The new images are byte-identical to the previous images; the improved image's
existing seven-scenario, 57-assertion deterministic Neo acceptance therefore
continues to apply by exact identity. No Neo screenshot or model-vision oracle
was used.

Evidence is retained under `layout-consolidation/`:

- `before/`: pre-change scripts, raw images, and optimized reference images.
- `after/`: native/Makefile rebuilds, generated scripts and logs, plus the
  independently rebuilt improved image.
- `validation.json`: all seven byte-identity assertions and test outcomes.
- `tests.log`, `after-check.log`, `improved-check.log`: execution logs.

Run the new layout tests with `python3 tests/qemu/test_linker_layout.py`, and
rerun pointer/startup checks with `python3 tests/qemu/test_elf_reader.py`.
