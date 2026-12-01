# Checked island links and selective data repair


## Root cause and fixed archive order

A follow-up traced the representative change to **archive extraction order**.
The discovery map extracts `objnamedtuple.o` before `objsingleton.o`. In the
island map, `objfun.o` references `__bw_pc_island_cdfab34b7dc308769290`,
which is hosted by `objsingleton.o`; that extracts `objsingleton.o` earlier.
Both objects contain the same `%q` string. BFD keeps the first identical string
registered in its merge table. The new island symbol changes that order, even
though our explicit output-section order is unchanged. This is deterministic
behavior for different dependency graphs, rather than random linker ordering.

The primary implementation is GNU binutils 2.40
[`bfd/merge.c`](https://github.com/RTEMS/sourceware-mirror-binutils-gdb/blob/binutils-2_40-branch/bfd/merge.c):
`sec_merge_add` keeps the first matching entry's `secinfo`;
`_bfd_merged_section_offset` redirects duplicate references to that owner.
Ordinary section sorting controls placement, not archive extraction; GNU ld's
[input-section documentation](https://sourceware.org/binutils/docs/ld/Input-Section-Basics.html)
describes that separate placement mechanism.

Production `tools/archive_order.py` now preserves discovery's selected members
and their order in every island link. It temporarily rebuilds **private**
archives with only that selected subset, then uses `--whole-archive` on those
archives to avoid a new dependency-driven extraction order. Unselected members
are not included. Paths remain unchanged for section selectors and the provider
comparison; complete archive bytes are restored after each link, including
exceptions, so PIC fallback retains its original inputs. Link signatures include
the helper. Existing final checks and the selective repair/PIC fallback remain.
This changes no RTL proof or version eligibility.

Validation of the fixed-order path: all 75 Python tests pass, basic is
byte-identical with caches disabled, and all 23 native assertions pass (basic
terminal 11, basic interrupts 4, core RTL-on interrupts 4, core RTL-off interrupts
4). Raw LCD RAM/text/cursor assertions are preserved in
`../build/accept-island-fixed-{basic,core,core-off}/`. Core RTL-off retains its
previous sizes; its image bytes change with the fixed processing order. The
matched fixed-order core RTL-on/off size delta is **-92 ROM / -44 RAM / -44 GOT**.

| Case, RTL on | ROM | RAM | GOT | Saving versus selective repair, ROM / RAM |
| --- | ---: | ---: | ---: | ---: |
| Basic, pinned order | 160524 | 26376 | 352 | 4 / 4 |
| Core, normal full search | 157900 | 26296 | 340 | 8 / 8 |

Both now succeed with **two linker calls, no rejected link, and zero selective
repairs**. This is the root-cause fix; the investigation and earlier repair-only
measurements below remain as history. The full applet/font corpus has not been
rerun with the fixed-order path.

The failures reproduced with both layout/render caches enabled and disabled.
Both the old fallback output and repaired output are byte-identical across
those cache settings. The frozen GCC 12 source manifest remains unchanged.

The failing basic reference is the `%q` string in `namedtuple_print`.
Projection estimates a displacement of 12,598 bytes; the rejected link resolves
it to 33,188 bytes, outside PC16 range. GNU ld resolves the merged string into
`.rodata.singleton_print.str1.1`, rather than the projected input section.
Replanning from the checked PIC output still fails: inserting islands changes
the merged-string representative again. Repeating the numerical projection
alone cannot reliably recover this information.

`relative_calls.py` now permits at most two selective repairs before its
existing PIC fallback. A separate diagnostic-only `--noinhibit-exec` link
provides resolved ELF relocations. Only overflowing adapter **data** references
return to GOT form; an unidentifiable failure or broken island hop retains the
whole-PIC fallback. Diagnostic ELFs are never packaged or executed. A fresh
ordinary link must pass displacement, hop, provider, fixup-count and RAM checks.
Successful ordinary links still use the existing two-link path. These repaired
cases use four: discovery, rejected checked link, diagnostic, checked repair.
Reports preserve diagnostics, repair labels and link counts. RTL proof and GCC
version eligibility are unchanged.

Range pruning also protects initially valid direct references already within
128 bytes of a PC16 limit; their displacement may improve or stay unchanged,
but must not worsen beyond the existing displacement or planning headroom.

## Measurements

Original canonical objects and frozen source paths are reused. No C recompilation
or applet change is involved. The basic case pins the original RTL-off section
order; core uses the ordinary full-search pipeline and original fixed controls.
Negative deltas mean savings. GOT is part of RAM.

| Case | ROM before | ROM repaired | ROM delta | RAM before | RAM repaired | RAM delta | GOT before | GOT repaired |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Basic, pinned order, RTL on | 160800 | 160528 | -272 | 26672 | 26380 | -292 | 648 | 356 |
| Core, normal full search, RTL on | 158196 | 157908 | -288 | 26608 | 26304 | -304 | 652 | 348 |

Basic retains one data reference and preserves 130 islands / 248 calls. Core
retains two and preserves 140 islands / 272 calls. This demonstrates removal
of GOT slots, not merely shorter instructions that still use the GOT.

Core RTL-off remains byte-identical to the previous ordinary output:
157992 ROM / 26340 RAM / 384 GOT. The repaired core RTL-on versus RTL-off
comparison is **-84 ROM / -36 RAM / -36 GOT**. These focused results do not
replace the frozen 33-image comparison in the parent directory; the complete
suite has not been rerun with this repair.

## Validation and evidence

- All 73 Python tool tests pass, including forward/backward near-limit pruning.
- Basic repaired output is byte-identical with both caches disabled.
- Native Neo basic terminal: 11 assertions; basic interrupts: 4; core interrupts: 4.
  These use exact local glyph decoding, independent cursor checks, firmware
  cursor handling and disposable flash/RAM through the canonical harness.
- The interrupt harness now expects traceback line numbers only for the extra
  variant, matching upstream `MICROPY_ENABLE_SOURCE_LINE`. Basic/core still
  require exact filename/frame text, `KeyboardInterrupt`, and a usable prompt.
- `results.json` records sizes and the frozen source manifest identity.
- Raw relocation evidence, linker diagnostics, maps, reports and images:
  `../build/island-repair/`; raw native RAM/text/assertions:
  `../build/accept-island-basic-final/terminal/`,
  `../build/accept-island-basic-interrupts/interrupts/`,
  `../build/accept-island-core-final/interrupts/`.
  The first interrupt attempts remain preserved; they failed solely on the
  extra-only traceback line-number expectation.

Reproduce the pinned basic case with `python3 tests/rtl-size/island-repair/probe.py --current` (or
`--current --uncached`), and core with `--current --normal --variant core`.
Add `--mode off` for its matched RTL-off link. Run from the repository root with
`PYTHONHASHSEED=0`. These probes require the parent experiment's frozen build
objects and saved compiler records. `--anchored` and `--retain LABEL` are
investigation controls, not production settings.
