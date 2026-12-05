# Stock m68k build adapters

The build uses stock GCC/binutils. Normal `make` automatically
records GOT references, evaluates a bounded set of object orders, and packages
the selected image using one discovery link and one checked final link.
No GCC or binutils patches are required.

ELF inspection uses the `pyelftools` Python API (not parsed `readelf`/`nm`
output). Install `python3-pyelftools` on Debian/Ubuntu, or `python3 -m pip
install pyelftools` in your Python build environment. The shared reader requires
big-endian m68k ELF32 and explicit-addend relocations; GNU ld still applies
relocations and validates the final link. Linker map/`--cref` parsing remains
necessary to check archive symbol providers.

## Build controls

- `make`: automatic fixups, full section-order search, and single-stage packaging.
- `make OS3K_OPTIMIZE=objects OS3K_INTERNAL_ORDERS=0`: fixed-layout iterative GOT fixups and
  two relocation-table sizing stages, useful for debugging.
- `make OS3K_FIXUPS=0`: ordinary compiler/linker output without the adapters.
  `RELATIVE_CALLS=0` remains a compatibility alias.
- `OS3K_PACKAGE_SOLVER=0`: retain the old packaging stages independently.
- `OS3K_ORDER_SEED=path.json`: optionally include a saved object-order candidate.
  No seed is required by the default build.
- `CROSS_COMPILE=...`: select another compatible m68k tool prefix.
- `OS3K_CLUSTER=0`: skip clustering/refinement and saved section orders;
  retain the original search as the checked candidate.
- `OS3K_FOLD=0`: disable memory-operand folding for comparison;
  ordinary address formation and checked GOT fallback remain enabled.

Compiler-mode stamps rebuild objects when fixup mode, adapter source, or the
cross prefix changes. Link-mode stamps track layout and packaging settings.
Unchanged builds do not relink. `ORDER_ASM_CACHE=directory` optionally caches
reassembly using the compiler identity, working directory, original object
hash, and rendered assembly.

Layout evaluations and cleaned assembly text are also cached in memory during
one link/package invocation. Layout results belong to one frozen discovery
snapshot; rendering keys include the complete compiler record, local placement
decisions and optimizer environment. Cleanup reports are restored on cache hits.
No candidate layout is assembled to score it. `OS3K_LAYOUT_CACHE=0` and
`OS3K_RENDER_CACHE=0` independently disable these caches for profiling; they do
not change placement policy. The calls report records cache requests and hits.

Successful reassemblies and ordered archive member bytes are shared within the
same invocation as well. Object keys include the assembler identity, rendered
text, original object hash, working directory and environment. Rendering still
runs to restore cleanup reports; failed or diagnostic-producing assemblies and
text with external includes or inline assembly are not memoized. Archive keys
use current content hashes, so private archive updates invalidate them. Regular
archives with unique flat member names are bulk-extracted once on a miss;
unsupported forms retain member-by-member handling. All checked links still run.
`OS3K_LINK_CACHE=0` disables both byte caches. They leave no persistent files and
are cleared on success or failure; `link_cache` in the calls report gives counts.

Automatic ordering applies only to the supplied OS3K linker templates. Custom
linker scripts retain their layout. Explicit `OBJECT_ORDER` remains available
for existing experiment commands.

## Full placement search

`make` defaults to `OS3K_OPTIMIZE=full` and runs the original three-restart
search. Use `make OS3K_OPTIMIZE=objects` for faster ordinary object placement.
Full mode first builds
its own checked object-level baseline, runs the original 3 x 22,000 proposals,
and relinks the chosen section order with the original island-boundary policy.
No saved layout, previous output, or external ordering hint is consumed.

The original fixed PCG64 stream, pinned entry, neighbor order, scoring, cooling
and acceptance rules are preserved. A tiny C99 host scorer replaces NumPy array
work; `HOSTCC` selects its compiler (default `cc`). CI already installs a host C
compiler. The scorer builds in a temporary directory only in full mode. No new
Python dependency or downloaded component is required. The original historical
GOT ranking credit is retained, while reported savings always use actual linked
ROM/RAM sizes. This is heuristic search, not exhaustive optimization.

Layout-result reuse, rendering caches, precomputed integer data, and equivalent
bitset island planning reduce overhead. Ordinary GNU ld range, provider,
alignment, relocation-size and RAM checks remain authoritative. Fixed bulk or
pre-entry resource layouts retain their checked baseline when unsupported by the
original model. Full mode does not add RAM declaration reordering or saved-layout
features. Existing object-mode options retain their previous behavior.

See [original-search verification](../research/function-placement-extra/ORIGINAL-SEARCH.md).

## Dead-code cleanup

Cleanup is enabled by default. `make OS3K_CLEANUP=0` disables all cleanup passes;
`OS3K_TST_CLEANUP=0`, `OS3K_A5_CLEANUP=0`, or
`OS3K_ASM_LIVENESS=0` disables a single pass. Switching
these flags relinks images without recompiling their original GOT objects.
`OS3K_FIXUPS=0` still disables the complete adapter pipeline.

Only the adapter's added stack-push TST is eligible for flag cleanup. A bounded
scan proves that NZVC is overwritten before use, following up to four local
jumps and 32 assembly lines. Known data arithmetic and ordinary C calls can
kill incoming NZVC. Conditional flag reads, status/control-register accesses,
inline assembly, cycles and unknown instructions retain the TST. Original TSTs
remain intact; X is preserved.

A separate pass removes a function's first standalone A5 save and matching
restores only when the complete control-flow/stack proof succeeds. It adjusts
caller-stack displacements above the removed slot. MOVEM frames, frame pointers,
dynamic/indexed stack access, inline assembly, A5 writes, inconsistent joins and
uncertain instructions retain the complete original frame. Discovery sees the
same frame changes as the checked final link. This uses no RTL dumps or GCC
patches; canonical compiler objects remain usable without a translation pass.

After BSR and A5 fixups, bounded assembly liveness can replace a generated
PEA/MOVE-pop transfer with LEA/MOVE through A0 or A1. A full overwrite must
precede any read on every inspected path, within 64 lines and four local jumps.
Calls, returns, cycles, unknown instructions, inline assembly and CFI frames stop
the proof. Fixed or call-saved registers are excluded; records without register
metadata retain the stack transfer. The replacement preserves flags and code
size while avoiding a temporary stack write/read. `OS3K_ASM_CFG=0` restricts this
to straight-line proofs.

Optional RTL hints can also prove A0/A1 unused at an original address transfer.
Compilation requests `-dP` and a final RTL dump, strips annotations before
recording canonical assembly, and stores qualified register facts with each
site. Missing, opaque or unsupported hints retain the assembly proof. Flag
cleanup continues to use physical instruction effects, never RTL flags.
The textual reader is currently qualified for GCC 12; other versions still
build using assembly proofs. The offline corpus in
`tests/rtl-corpus` verifies final-RTL/`-dP` reader parity on the listed GCC
13–16 releases without changing that production eligibility gate. `OS3K_RTL_HINTS=0` disables capture and consumption;
changing it rebuilds compiler records. Unsupported dump options retry ordinary
compilation. Canonical GOT objects remain usable without adapter processing.

Qualified GCC12 RTL now also supports three bounded extensions:

- Direct call/tail targets may pass through address-register copies and up to
  16 straight-line instructions. Removed target aliases must be dead after the
  call and absent from call arguments. Original argument setup stays ordered;
  explicit field markers and per-site savings feed checked layout/island links.
- Reviewed switch tables supply complete successor sets only when every RTL
  entry matches the emitted assembly table, including duplicates and order.
  Unknown computed gotos, abnormal exits and inline assembly stay excluded.
- Multi-instruction RTL groups receive facts only after validating their actual
  GP effects and flag boundaries. Backward physical liveness keeps internal
  values live until their last use; unknown groups receive no new facts.

The sequential GCC12 measurements, including per-image regressions and the
archived zero-gain symbolic experiment (omitted from production), are in
[`tests/rtl-size/stages-README.md`](../tests/rtl-size/stages-README.md).
These are optimization-eligibility extensions for GCC12; the compiler-version
qualification gate is unchanged. More local opportunities do not guarantee
smaller final GOTs under the fixed-budget section search.

Placement models include the shorter TST forms. `.elf.calls.json` reports live
TST omissions, accepted/rejected A5 functions, removed saves/restores and adjusted
stack accesses, plus scratch substitutions and proof results. The QEMU regressions compare values, SP, arguments and CCR,
including live flags, carry chains and conservative fallback cases.

## Fixups and fallback

The compiler adapter retains original GOT assembly and objects, with records
keyed by object-content hash. Each link operates on private object/archive
copies. Original command input and archive member order are preserved, so
placement changes do not change archive resolution.

Eligible transformations are:

- Adjacent GOT-load/indirect-call pairs become `BSR.W`.
- GOT-load/indirect-tail-jump pairs become `BRA.W`. An intervening standalone
  A5 restore is preserved; normal frame cleanup may subsequently remove it.
- RAM addresses become A5-relative address formation.
- ROM addresses in the same output section become PC-relative address formation.
- Address-register destinations use `LEA`. Other destinations use `PEA` and
  `MOVE.L (SP)+,destination`. Direct pushes use `PEA` and retain `TST.L (SP)` when needed to preserve
  the original MOVE condition flags. General transfers need four transient
  stack bytes and can add two instruction bytes.

Address-register loads and dereferences can become one direct memory
operand. The search looks ahead up to 16 instructions in the same straight-line
region. It stops at register dependencies, control-flow boundaries, or another
GOT reference. This includes constant field offsets and the first hop of a
pointer-valued global, including a load that overwrites its own address
register. Other cases require the old address value dead after the use, proved
by bounded assembly analysis or qualified RTL hints. Labels, updating/indexed
operands, other uses of the address and unsupported instructions retain the
existing form. RAM supports the admitted read/write operations; PC-relative
folding admits only supported source operands on the 68000. ROM TST, CMPI and
stores retain LEA plus the original operation. No new flag helpers are needed.

Long ADD/ADDA and CMP/CMPA with a GOT source can use PEA of the
resolved address followed by the original operation with `(SP)+`. This
preserves the arithmetic and flags at a cost of two instruction bytes. The
final link checks both kinds of replacement, retaining GOT on overflow.

Placement checks the symbol plus field offset. The checked final link validates
the actual EA relocation, including immediate-to-memory instructions whose EA
extension is not at opcode+2. An overflowing site restores its complete original
GOT load and memory operation. The order model includes fold size changes;
per-image cleanup reports count live folds, field offsets and tail jumps.

Large MicroPython and Logo heaps follow ordinary globals in `.os3k.heap`.
Remaining GOT slots hold full 32-bit addresses and use short A5 displacements.
An object modified after compilation, such as MicroPython's renamed printf.o,
is conservatively skipped when its content hash no longer matches a record.

The discovery ELF supplies exact symbol indices, selected input groups, and
relocations. Python evaluates input/reverse/graph orders and an optional seed,
ranking estimated RAM first, then ROM, with deterministic tie-breaking. The
model approximates alignment and assembler relaxation and uses a 128-byte range
guard; it is not a complete linker or a guarantee of globally optimal placement.

Only the chosen order is assembled and linked. A normal checked GNU ld link,
signed-displacement validation, callable alignment checks, and symbol-provider
comparison must pass. A failed prediction returns to the established iterative
adapter, which restores all overflowing sites together. Its bounded safety cap
can restore all original GOT sequences.

## Packaging

Initialized-data relocation count is taken from the discovery ELF. The selected
final link reserves that exact count. Packaging then recomputes the final RAM
offsets, verifies the count, writes the big-endian table bounded by `__os3k_fixups_end`, and
extracts the flat image. A changed count uses the established sizing retry.
Successful modeled builds use two linker calls total; fallback can use more.

Per-image `.elf.calls.json`, `.elf.order.json`, and `.elf.package.json` files
record choices, validation, and actual linker-call counts.

Fonts use the common script and packaging. Their direct C entry bypasses CRT;
`-mpcrel` compilation and linker assertions forbid GOT/implicit initialization.
Descriptors are filled on demand, including before MSG_INIT. Descriptor RAM is
16 or 80 bytes. An empty fixup table occupies no bytes.

## Validation

The optimizer is exercised by the m68k relocation tests and deterministic Neo
regressions. Font execution tests cover all shipping faces at two ROM/RAM
placements, dirty descriptor RAM and getters before MSG_INIT.

The prototype comparison covered all four MicroPython variants, UCBLogo,
BibleWise, HelloWorld, DebugTool, FileManager and all 19 fonts. The bounded
candidate set saved 164 more RAM bytes and cost 34 ROM bytes against the saved
per-applet bests. Those numbers describe the historical experiment; source
changes and toolchains can change the selected layout and resulting sizes.

ADD followed by a push can use PEA plus ADD into the stack slot when the
data-register result and NZVC are dead afterward. X remains identical.
This six-byte form uses the existing checked signed-16-bit relocation and GOT
fallback; `OS3K_FOLD=0` or `OS3K_CLEANUP=0` disables the stack fold.
The indexed signed-eight-bit experiment was removed after producing no linked
RAM or ROM savings across the applet/font corpus.

Register and NZVC proofs share an immutable parsed assembly snapshot, including
function boundaries, labels and inline-assembly regions, with cached instruction
effects. Structural edits produce a new snapshot rather than reusing positional
facts from an earlier layout. RTL hints remain qualified original-instruction
metadata; generated instructions are analyzed from their actual assembly.
The shared analysis does not increase proof budgets or weaken fallback rules.

Post-rewrite cleanup runs after A5 cleanup and scratch substitution. It forwards
adjacent private-stack reloads and data-register round trips into address
registers, retaining the original stores and data-register results. A bounded
late memory-fold worklist reuses operand legality/liveness proofs and emits the
original site's relocated `__ea` alias, so field overflows use the same checked
GOT fallback. This cleanup stage does not rewrite MOVEM instructions or
create call islands; island planning is a separate link-stage operation.

TST deletion runs only in the final sweep, on explicitly marked generated
helpers; the pre-render deletion pass is no longer used. The layout predictor
retains its cached prospective size estimates.
Every candidate helper is masked during that proof, preventing cyclic proofs
through other removable TSTs. Original TSTs are retained. Register and flag
queries share the actual rewritten assembly snapshot. Set
`OS3K_POST_CLEANUP=0` to disable this stage, or `OS3K_CLEANUP=0` to disable all
cleanup. `OS3K_FOLD=0` disables late memory folding and `OS3K_TST_CLEANUP=0`
disables the final TST sweep. Canonical GOT compiler objects remain unchanged.

PC-relative call islands are enabled by default with the internal layout solver.
The discovery placement model plans shared BRA.W networks by resolved
far-call target, at object-group boundaries. Calls use BSR.W (tail calls BRA.W),
so no runtime relocation or extra return-address frame is needed. GOT fallback
is retained for unsupported references and targets without a profitable placement.

The normal build still uses two linker calls: discovery and checked final.
Every hop, original symbol providers and relocation-table sizing must pass the
final checks. A rejected island prediction gets one plain-PIC retry with the
same selected order; further failures use the established checked fallback.
Set `OS3K_PC_ISLANDS=0` to disable islands. Custom linker scripts and builds
without internal order evaluation keep their existing path. The layout model
uses conservative margins and the final linker remains authoritative.

The island planner scores each complete per-target network as
`4 * RAM_saved + ROM_saved`, retaining any better shallower plan up to the configured
number of intermediate islands per call. A partial conversion that retains its GOT slot
must strictly reduce estimated ROM. Removing the final GOT user credits both
the four-byte RAM slot and its initialized ROM word. Ties prefer fewer islands
and shorter paths. `OS3K_ISLAND_RAM_WEIGHT` defaults to 4 and
`OS3K_ISLAND_MAX_DEPTH` defaults to 2 (supported range 1..4).

A pure-Python placement check accounts for new islands and shortened calls,
then prunes whole networks on predicted range conflicts instead of adding GOT
references elsewhere. The checked final link verifies every hop and the chain
depth, preserves providers/table sizing, and rejects a linked RAM increase
against the PIC layout prediction. The normal path remains two linker calls;
failed predictions retain the plain-PIC/GOT retry. Island links freeze each
archive's discovered member selection and extraction order. Only those members
are rebuilt into the private archive and linked with `--whole-archive`; unused
members are excluded. This prevents new island symbols from changing which
copy of a merged string survives. Original archive paths preserve selectors
and provider checks, and archives are restored before another trial/fallback.

A rejected island link may
first receive up to two selective data repairs: a separate diagnostic-only
`--noinhibit-exec` ELF identifies overflowing adapter data references, which
return to GOT form while the island plan stays intact. This handles changes
in merged-string representatives that numeric projection cannot predict.
Diagnostic ELFs are never packaged or executed. Every repaired result must
pass a fresh ordinary link and all existing checks; broken island hops or
unidentified failures fall back to plain PIC. Reports retain failed-link
messages, repaired labels and every diagnostic/checked link pass.

Range pruning checks direct references in source-address, target-address and
label order. This keeps network selection independent of Python hash seeds.

`compiler-mode.mk` maintains two content-based dependency stamps. The compiler
stamp covers candidate discovery, proof rules, optional RTL capture and CFG
settings. The link stamp covers all placement, rendering, cleanup and packaging
sources and settings. Changes to either stamp are atomic and only occur when
its inputs change; ordinary no-op builds retain their outputs.

Compiler capture and candidate recording live in `compiler_driver.py` and
`compiler_records.py`. `relative_calls.py` coordinates rendering and checked
linking; `image_package.py` handles the final relocation table and image. Sources
without candidates reuse their generated assembly, retaining the original
compiler path for explicit language and LTO/save-temporary modes. Assembly-cache
keys identify both the compiler driver and the actual assembler executable.
Both layout strategies share resolved-target classification, instruction-size
accounting and conservative range checks through `layout_model.py`.

Python tools use Black formatting with the settings in `tools/pyproject.toml`.
Black is a development-only formatter, not a compiler or build dependency.


## Island planner hooks and research

Later deterministic/adaptive and saved-layout experiments are retained under
`research/function-placement-extra/`; they are not the production full mode.

`pc_islands.plan` accepts an optional `boundary_filter` callback returning an
ordered subset of its boundary dictionaries. Filtering before adjacency
construction avoids rebuilding/filtering the same large graph per call target.
The final checked link, provider comparison and hop validation still apply.
The adapter also reuses one final ELF metadata snapshot within a checked link
attempt, discarding it before any subsequent linker or objcopy write.

An opt-in Godbolt-backed HelloWorld/font production-build and local acceptance
matrix lives in `tests/real-builds`. It preserves this driver’s GCC-version gate:
GCC 13–16 capture RTL but retain assembly-proof-only optimization eligibility.
See `tests/real-builds/README.md` for cache-only replay and explicit fetching.


## Canonical linker layout

`os3k/os3k.lds` is the single full layout, with flat code-then-constants placement
by default. `RODATA_LAYOUT=grouped` generates a derived script in the build/mode
directory using `linker_layout.py`; it remains available when fixups/optimization
are disabled. Ordered and island scripts replace only the canonical placement
block. Common RAM, fixup boundaries, startup assertions and footer must
be edited only in the canonical source.

The old source `os3k/os3k-grouped.lds` is removed. The adapter accepts its pathname
as a legacy alias; raw GNU ld callers should use the generated script or invoke
`python3 tools/linker_layout.py grouped --output <path>`. Generated policies are
recognized by exact canonical content; custom layout changes are not silently
replaced. See `research/function-placement-extra/LAYOUT-CONSOLIDATION.md` for
byte-identical Extra comparisons and m68000 zero-GOT rebasing coverage.

## Deterministic section clustering

Full optimization retains the original three-restart search, adds size-bounded
call chains and deterministic local refinement, and compares checked final
images by RAM first, then ROM. Fixed PC-relative constraints get first merge
priority. A GOT-slot reward requires closing every modeled use of the target;
unknown non-call GOT users protect the slot. Entry stays fixed.

The initial checked image and original-search winner remain candidates. A
compatible previous winner's section order is also relinked with current
objects and proofs; no stale image or layout prediction is accepted directly.
Failed candidates cannot replace a successful image. This adds checked links
and build time. `.elf.calls.json` records `layout_selection`, including all
candidate sizes, timings, deduplications and the selected order. Existing range,
provider, archive-order, fixup and GOT checks remain authoritative.

On a controlled GCC 12.2.0 corpus of 33 images and 857 canonical objects,
clustering saved 1,154 ROM bytes and 376 RAM/GOT bytes versus the original
search, with other fixups held constant. No image grew in ROM or RAM.

A refinement-only alternative reduced layout/package time from 368 to 223
seconds and saved another 374 ROM bytes, but cost 36 RAM/GOT bytes in
MicroPython extra. The RAM-first portfolio therefore remains the default.
Static-reference HFSort/CDSort proposals were screened out; RCM helped
MicroPython minimal, while local MILP candidates did not beat the selected
alternatives. These findings do not claim superiority with execution profiles.

Validation included 93 tool tests, independent tiny-graph ranking checks,
136 native Neo assertions, 19 fonts at both QEMU placements, HelloWorld,
and 69 additional native assertions for changed comparison images. Generated
benchmark outputs, replay snapshots and downloaded LLVM sources are disposable.

## Invocation byte-cache measurement

One paired GCC 12.2.0 run on 33 frozen images, with canonical inputs compiled
once, fresh output paths, alternating before/after order, and the existing
render/layout caches enabled in both runs. These are link/package seconds,
excluding C compilation and profiler overhead.

| Image | Before | Cached |
| --- | ---: | ---: |
| BetaWriter a000 | 6.09 | 4.66 |
| BetaWriter private | 6.97 | 4.72 |
| BibleWise KJV | 2.38 | 1.95 |
| BibleWise NASB | 2.31 | 1.96 |
| BibleWise NKJV | 2.25 | 1.96 |
| CoWriterBetaWise | 5.24 | 3.68 |
| DebugTool | 4.49 | 2.87 |
| FileManager | 4.04 | 2.61 |
| HelloWorld | 3.96 | 2.28 |
| MicroPython basic | 65.72 | 48.30 |
| MicroPython core | 50.80 | 40.68 |
| MicroPython extra | 72.04 | 51.83 |
| MicroPython minimal | 50.07 | 34.21 |
| UCBLogo | 24.87 | 22.74 |
| All 19 fonts | 24.37 | 15.85 |
| **Total** | **325.62** | **240.30** |

Total time fell 26.2%. All 33 final ELF/app images, candidate order hashes,
selected section orders, and all 44 candidate entries (including 12 duplicate
orders) matched. ROM, RAM and GOT deltas were zero. There were 9,375 object-cache
hits and 92 archive-cache hits. The search/model/island sources were unchanged.
Unavailable Bible translations and unfinished EhBASIC remain outside this
33-image corpus. Reproduction and cleanup: `tests/link-cache-bench/README.md`.

Separate cProfile runs and 20 ms live stack samples reproduced the timed
HelloWorld, MicroPython extra and terminal-font outputs. Extra's GCC-driver
launches fell from 2,270 to 706 (including identity queries); 2,410 `ar p`
launches became 12 bulk extractions. Both runs still performed 10 checked ld
calls. Remaining cached Extra hotspots were assembly cleanup/rendering
(`_render_uncached`, 41.9 profiled seconds), ELF parsing (`Image.__init__`, 27.2),
GOT marking/repair (12.9/11.4), and scoring (8.6). These cumulative figures overlap;
profiler overhead is substantial, so only the unprofiled table measures speedup.
All 98 tool unit tests passed, including cache lifetime, failed/warning assemblies,
archive mutation/order, thin external members, and rejected-link restoration.
Generated inputs, outputs and raw profiles were removed after this summary.

## Cumulative hotspot improvements

A fresh GCC 12.2.0 run used the existing object/archive caches in its baseline.
Each row adds one implementation change, using the same once-compiled 33-image
corpus (all 19 fonts), flags, search and cold output paths. These are separate,
unprofiled full-pass link/package totals; small per-image variations are noisy.

| Cumulative implementation | Seconds | Reduction from preceding step |
| --- | ---: | ---: |
| Existing byte caches | 268.89 | — |
| Reuse assembly syntax/effects and index function boundaries | 224.83 | 16.4% |
| Reuse immutable ELF snapshots | 203.53 | 9.5% |
| Share GOT tables and narrow marker scanning | 192.26 | 5.5% |
| Reuse native scorer helper and reduce call setup | 183.97 | 4.3% |

Total time fell 31.6%. All 132 changed-stage image comparisons matched the
baseline's candidate entries/orders, selected sections and final ELF/app bytes.
ROM/RAM/GOT deltas were zero. The RNG, model, proposal/acceptance policy,
clustering and C scoring code were unchanged. Full search trajectory tests also
matched the reference. Source fixtures reconstruct every measured step without
keeping generated builds or saved winning layouts.

Assembly caches share only text-local syntax, operands and register/flag
effects. Changed text still gets fresh scopes and proofs; returned operand lists
cannot mutate cached tuples. These bounded caches are cleared at invocation
exit. ELF snapshots are keyed by exact bytes, expose immutable metadata, and
retain at most 32 versions / 64 MiB of input bytes per invocation. Mutable layout
models copy their value dictionaries. GOT repair reuses snapshot tables but
still performs all relocation, bounds, alignment and overflow checks before
writing. Scorer instances retain independent scratch arrays and use the same
native function; only their compiled library is shared within the invocation.

The maximum measured logical object/archive/key-text payload was 25.3 MiB;
retained ELF input bytes peaked at 9.1 MiB. Those counts exclude parsed metadata
and Python container overhead. Maximum worker RSS was 319.6 MiB, versus
282.9 MiB for the baseline. These are per-process peaks, not corpus disk sizes.

The final Extra cProfile/live-sampling run reproduced the timed binaries and
candidates. It recorded 14 ELF cache hits / 12 parses and one host-C helper
compilation instead of two; all 10 checked ld calls remained. Remaining costs
were unique assembly rendering (23.7 profiled seconds), ELF metadata parsing
(15.1), native scoring/call setup (8.7), and provider lookup (6.6). These figures
overlap and include profiler overhead. All 102 tool unit tests passed. Generated
corpus builds, stage copies, outputs, raw profiles and logs were removed;
`tests/link-cache-bench/README.md` and its small source fixtures reproduce the run.

## Rendering and ELF entry-decoding follow-up

Three further changes preserve the same output and eligibility:

- Substitute ordinary, disjoint compiler tokens in one assembly pass instead of
  copying the entire text per site. Custom/duplicate tokens and cascading
  replacements retain sequential substitution semantics.
- Cache exact A5 function-body outcomes, including rejection reasons. Reports
  receive fresh dictionaries; surrounding inline/type checks still run. This
  bounded 2,048-entry cache is cleared when the invocation ends.
- Keep pyelftools for ELF/section handling, but bulk-decode standard big-endian
  ELF32 symbol and RELA entries with `struct`. Symbol kinds, reserved indexes,
  signed addends, ordering and identities are unchanged. Nonstandard strides,
  compressed tables, unusual strings and truncated tables retain library
  handling. Section objects and string-table bytes are read once per parse.

On 21 real assemblies / 63 render variants, assembly and cleanup-report hashes
matched exactly. Eight real ELF snapshots also matched every metadata field.
Two opposite-order component repetitions averaged 3.44 → 0.39 seconds for three
cold decodes per ELF, and 4.57 → 3.97 seconds for rendering. These component
measurements do not represent whole-link speedups.

A fresh GCC 12.2.0 comparison covered all 33 images / 19 fonts. Initial full-pass
totals were 224.19 → 158.34 seconds, but Basic's first baseline was an outlier
(60.52 seconds). Two alternating-order repeats measured 31.63/31.81 before and
28.59/28.63 after, with identical candidates/binaries. Using each mode's
three-run Basic median gives **195.48 → 158.39 seconds, 19.0% less time**; other
images retain their single-pass measurements. Every candidate/order and final
ELF/app hash matched; ROM/RAM/GOT deltas were zero. Two BetaWriter variants were
rebuilt from a refreshed private snapshot after an unrelated in-progress
TextAtom field rename; other canonical inputs were checked unchanged.

The final Extra live/cProfile run reproduced its timed outputs. Twelve ELF
parses took 1.1 profiled seconds, versus 15.1 in the preceding profile. Unique
rendering remained 18.6 seconds, including post-cleanup (10.1) and A5 cleanup
(6.2). Scoring (7.5) and provider lookup (5.7) remain substantial. Cumulative
profile figures overlap and are diagnostic, not controlled wall-time speedups.
Peak worker RSS measured 324.3 MiB, versus 319.7 before. All 107 tool tests passed,
including enum/index equivalence, fallback/truncation handling, token cascades
and cached rejection/report isolation. Source step `5-render-elf` and the
component scripts reproduce the comparison; generated inputs/builds, raw
measurements, profiles and logs are disposable and were removed.

## Post-cleanup and A5 scan follow-up

A5 cleanup now uses module-level compiled patterns instead of constructing a
function-specific `.size` expression while walking every body line. One scan
indexes types, sizes and exact entry labels; prefix counts preserve inline-asm
and nested-type rejection checks. Allowed register names are constructed once,
and a C-level set-superset check replaces rebuilding the set per instruction.
The stack/CFG algorithm, instruction whitelist and rejection ordering remain.

Post-cleanup compiles its remaining repeated patterns and shares immutable
instruction-node views for identical text and owner-label sets. This cache holds
only two snapshots and is cleared at invocation exit. Rewrites still force fresh
analysis. Line offsets are lazy per snapshot, and prefix newline counts use
`str.count` bounds instead of allocating a substring. Edits are applied to a
copied line list, avoiding a Python dictionary lookup for every unchanged line.
Forwarding/folding are bypassed when no enabled address owner exists; the same
newline normalization, TST proofs and marker removal still run.

A first pair of sequential corpus passes measured 180.61 → 194.78 seconds, so it
was not accepted as evidence of a speedup. Paired Basic and Extra rechecks showed
roughly 6% lower CPU time. A full alternating-order comparison then measured:

| All 33 images / 19 fonts | Before | After | Reduction |
| --- | ---: | ---: | ---: |
| Wall seconds | 178.25 | 168.14 | 5.7% |
| Self + child CPU seconds | 176.87 | 166.16 | 6.1% |
| Peak worker RSS, MiB | 323.9 | 327.7 | — |

Every candidate entry/order, selected section order and final ELF/app image
matched. ROM/RAM/GOT deltas were zero, and optimization eligibility, RNG, search,
clustering and scoring policy were unchanged. The frozen corpus built all 33
images in one cohort. Component checks also matched assembly and reports across
31 real assemblies / 93 rendering variants. `paired.py` and source step
`6-cleanup-scans` reproduce the paired measurement.

The final Extra live/cProfile run matched its timed candidates and binaries.
A5 transformation took 3.0 profiled seconds and post-cleanup 8.0, versus 6.2/10.1
in the preceding profile. Unique rendering was 13.9 seconds; these overlapping,
separately instrumented figures are diagnostic only. The profile retained all
10 GNU ld calls. All 112 tool tests passed, including exact-label/size boundaries,
inline/nested rejection ordering, immutable node views and ownership keys,
cache eviction, newline-count equivalence, and TST proofs on the no-material
path. All six source fixtures replayed exactly. Generated builds, measurements,
profiles and logs were removed after recording this summary.

## Nested profiling investigation

A diagnostic-only follow-up rebuilt SDK, HelloWorld and MicroPython extra in a
private frozen workspace. Normal, cProfile/full-call-graph, nested CPU-span and
split-scorer runs produced identical candidate orders and final binaries. Exact
cache-miss capture recorded 57 HelloWorld and 682 Extra render invocations.
Replaying Extra preserved all assembly and cleanup-report hashes; selective
line tracing covered its three most expensive render cases. Trace timings are
inclusive and distorted by instrumentation, so their use is source-line/hit
ranking, not a wall-time budget.

Extra's normal package run measured 41.14 wall seconds, 32.74 process CPU seconds
and 7.59 waited-child CPU seconds. Nested-span CPU measurements were approximately:

| Region | CPU seconds | What consumes it |
| --- | ---: | --- |
| Cluster/refinement | 10.13 | Repeated edge scans, exact-fraction heap comparisons, position-map rebuilds, scoring |
| Original search | 3.98 | Proposal/RNG handling, packing and native scoring |
| Unique rendering | 6.41 | Post-cleanup 3.65; A5 1.30; scratch/liveness 1.26; token substitution 0.09 |
| Provider description | 2.53 | Mostly linear interval ownership lookup, about 2.39 excluding map parsing |
| GOT marking | 1.38 | Input hashing, ELF/RELA entry decoding and marker validation |

These nested rows overlap; scoring belongs to the search regions. Within
rendering, context construction consumed 2.17 CPU seconds across all consumers;
post-node work consumed 1.28 excluding nested context construction. A5 CFG/body
proofs consumed only 0.29 of its 1.30 seconds. Flag-proof and register-proof
logic was similarly much smaller than context/view preparation. Line traces
confirmed repeated full-text classification, scope-dictionary population and
instruction-view construction. Token replacement and the replacement-builder's
own Python work were each around 0.1 seconds. Generic deepcopy also needs correct
attribution: cProfile charged 3.98 seconds to the ten LayoutResults model/state
initialization copies, versus 0.52 to render-report copies; these are profiled,
not uninstrumented CPU times.

Isolated, output-checked prototypes identified these next opportunities:

- **Provider interval index:** 1,416 nonoverlapping intervals, 14,846 addresses
  including all boundaries; three lookup passes fell from 1.821 to 0.021 CPU
  seconds with identical results. Production must retain first-match linear
  behavior for overlapping intervals.
- **Chain orientation:** the eight orientations of a merge share one member
  set, yet each scans every call/hard edge. Filtering internal edges once per
  merge reduced clustering from 3.918 to 2.306 CPU seconds on an Extra-derived
  model. Exact cross-product ratio comparisons instead of Fraction object
  machinery measured 2.794; both changes together measured 1.213. Chain order,
  merges and report values matched exactly. These retain exact rational ranking.
- **Refinement positions:** rebuild the node-position dictionary only after an
  accepted order change. A separate combined prototype measured refinement
  4.571 to 3.770 CPU seconds with identical order, 65,378 evaluations, 365
  accepted moves and score. No proposal/evaluation budget was changed.
- **Scorer packing:** a 12,000-evaluation probe on a real ELF-derived 1,418-section,
  3,153-call-row model measured array packing 0.297 CPU seconds, prepacked
  native evaluation 0.168, and the full path 0.479. Per-call diagnostic timers
  agreed that packing dominates. Keeping synchronized packed candidate buffers
  could avoid conversion, but needs full trajectory/order verification; this
  probe does not establish an end-to-end speedup.
- **Rendering:** sharing a scope tuple within each function and avoiding an
  empty-token scan in explicit flag queries were inconclusive across opposite
  repetitions (5.995/6.083 and 5.631/5.244 CPU seconds, baseline/prototype).
  Every replay hash matched. Bigger rendering gains need reusable immutable
  per-function context/IR with exact edit invalidation, not relaxed proofs.

Provider indexing and chain bookkeeping are the strongest low-risk next steps;
packing is potentially larger but changes representation and needs more care.
The prototypes were not applied to production. Component/model timings do not
claim full-corpus savings. The diagnostic scripts reproduce the investigation;
generated snapshots, captures, binaries, raw profiles and logs were removed.

Provider lookup now indexes disjoint group intervals, retaining the original
first-match scan for overlaps. Chain clustering reuses internal edges and exact
unnormalized ratios; refinement rebuilds positions only after accepted moves.
The fixed-policy 33-image comparison and repeated component checks are summarized
in `tests/link-cache-bench/RESULTS.md`, with reproducible source steps 7–9.
