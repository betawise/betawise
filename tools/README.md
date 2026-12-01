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
build using assembly proofs. `OS3K_RTL_HINTS=0` disables capture and consumption;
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
failed predictions retain the plain-PIC/GOT retry.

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
