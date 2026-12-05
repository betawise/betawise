# Native OS3K toolchain prototype

This opt-in GCC 12.2.0 / BFD/ld 2.40 patch layer builds OS3K images through
GCC → ld → ordinary `objcopy -O binary`. Native builds use no Python target-code
rewriting, GOT repair, discovery relinks or ELF packaging edits. Python remains
an input-data generator, comparison driver and independent test oracle.

**GAS and objcopy are unchanged system binaries.** Production build rules,
SDK syscall definitions, A-line stub semantics, firmware ABI and applet header format
are unchanged. No OS3K-specific A-line inlining/cloning is enabled. See
[RESULTS.md](RESULTS.md) for the frozen-source comparison and remaining ROM gap.

## Compiler/linker contract

`-mos3k-relax` requires m68000 separate-data mode. GCC represents a symbol
address as a pure address UNSPEC with inherited-A5 dependency, address-register
output, REG_EQUAL symbol note and unchanged-CCR semantics. It need not know
whether an external object ultimately lives in ROM, initialized RAM or BSS.

The worst-case address group uses ordinary ELF relocations:

```asm
.Laddress:
    lea 0(%pc),%a0
    adda.l #0,%a0
    .reloc .-4,R_68K_PC32,external+4
.Lend:
    .pushsection .os3k.groups
    .long .Laddress,.Lend
    .long 0
    .popsection
```

A folded group includes its payload before `.Lend`. The marker kind describes
address formation, MOVE source/destination, normal/tail call, source arithmetic,
memory arithmetic or PEA. BFD validates the original instructions, operand
shape, payload length, extension words, symbol binding and group extents.
Unexpected extra relocations inside a live group fail validation. Standard
relocations let stock GAS assemble everything and stock objcopy rename symbols
in intermediate objects, including MicroPython's printf symbol-renaming step.

GCC groups addresses with:

- Byte/word/long loads and stores, including immediate values and memory moves.
- Long loads into address registers, including in-place pointer loads and
  constant field offsets. An in-place load sets its final An value rather than
  declaring that output clobbered. Its special pattern is restricted to after
  register allocation, avoiding forced address-register integer loads.
- ADD/SUB/AND/OR memory sources and supported memory-destination arithmetic,
  including XOR, quick operations and immediate payloads.
- Address pushes using PEA.
- Direct normal calls and tail calls, including an otherwise adjacent tail
  call separated by an empty epilogue blockage. Real restores and SP changes
  are not crossed. Pointer-result calls may reuse their target register: a
  dedicated single-SET pattern represents the returned A0 value without an
  overlapping scratch clobber. Folding still rejects an input argument using
  that register; old target liveness and new result liveness are distinct.

For example, `lea object(PC),A0; movea.l (A0),A0` becomes one direct MOVEA when
near. GCC proves the old address is dead or overwritten before allowing it to
vanish. Nonfolded operands may not depend on a scratch whose assignment could
be removed. Otherwise the linker still produces the original full address in
the original register. It never guesses register liveness.

All address-formation alternatives preserve CCR. Loads/stores and arithmetic
retain the original operation's flag behavior; PEA is modeled as preserving
flags, and calls invalidate cached flag information. The final operation is
not removed merely to save an instruction. Volatile zero stores remain MOVE:
68000 CLR performs an extra read and is used only where the normal backend
permits it. No multiply/rotate constant tricks or extra D-register clobber
contracts are enabled.

## Late folding and shared ROM bases

A final `-mos3k-relax` machine pass, after register allocation, folds remaining
address definitions into supported loads/stores, integer comparisons and calls.
It can cross unrelated argument setup while checking intervening definitions,
register death and call-result overlap. It does not move memory operations,
cross control-flow boundaries or change the general m68k register allocator.
CMP/CMPA can use legal PC operands; TST/CMPI retain a scratch fallback for ROM.
Functions containing inline assembly remain conservative.

When a preserved physical A2/A3/A4/A6 already holds a known function address,
GCC may emit `.os3k.regions` metadata tying a normal call to that anchor. ld can
use `JSR (An)` or `JSR d16(An)` when valid, otherwise retaining the ordinary
relative fallback. No new register, frame slot or base initialization is added.
Definitions, call clobbers and control boundaries invalidate cached knowledge.
Creating arbitrary new shared bases and extending complex epilogues are deferred.

`crt0-native.S` is an isolated copy of the SDK CRT with a declared relaxable
`BwProcessMessage` dispatcher and explicit local branch records. Its initialization
and legacy GOT handling remain intact. Comparison overlays restore the original
SDK CRT after each mode; the common SDK and A-line stubs are unchanged.

## Relative encodings and shrinking

| Result / operation | Final form | Bytes |
| --- | --- | ---: |
| RAM offset zero, address / simple payload | MOVEA A5 / operation through `(A5)` | 2 |
| Very near ROM call / tail jump | BSR.S / BRA.S | 2 |
| Near ROM/RAM address | LEA d16(PC/A5),An | 4 |
| Near simple folded operation | Direct legal d16 PC/A5 operand | 4 |
| ROM address within two signed words | LEA d16(PC),An; ADDA.W #d16,An | 8 |
| Simple payload within two signed words | LEA d16(PC/A5),An; operation d16(An) | 8 |
| General far ROM address | LEA PC,An; ADDA.L #delta,An | 10 |
| General far RAM address | MOVEA A5,An; ADDA.L #offset,An | 8 |
| General far simple read/call/PEA | MOVEA.L #delta,An; indexed PC/A5 operation | 10 |

Immediate constants and a MOVE's other memory operand add their normal
extension words. BFD preserves source-before-destination extension order.
ROM stores cannot use PC destinations; near ones use LEA plus indirect store,
and general far ones retain full address formation. Indexed forms use an
explicit long index. Word operands/indexes sign-extend; there is no unsigned
word-immediate address add or 24-bit immediate encoding.

Shrinking remaps code symbols, sizes, relocation locations and code-pointer
addends. GCC records GAS-resolved branches and relative switch tables in
`.os3k.edges`; BFD repairs them after layout. Declared local BRA/Bcc word
branches can shrink to byte displacements, sharing the group remapping,
rollback and width-regrowth handling. DBcc stays word-sized; opaque sections
retain their footprint. Optional GAS branch relocations are consumed before
their deleted word could overwrite the following instruction.
PC-indexed switch-table loads
retain an explicit standard PC8 relocation, including when an address group
between the load and table shrinks. Inline-assembly/debug functions
mark their input section opaque: optimized forms retain the original footprint
with NOP padding. Declared branches to their fall-through are deleted outside opaque sections.
If alignment makes a shortened group grow out of range, ld widens and pins
that group to its full form, preventing invalid output or oscillation.

Unmarked objects retain ordinary GNU GOT semantics. Compiler-marked references
create no fallback GOT entries. A surviving ordinary reference can still keep
a slot; DebugTool's assembly `g_busError` reference is the remaining cohort
example. The old `--os3k-relax-rom` diagnostic option is retained but unused by
normal comparison builds.

## Native placement

After archive selection and GC, ld retains the original order and tries bounded
native candidates based on: weighted reference chains, stable object/code/constant
adjacency, and small moves toward strong reference partners. It reorders only
matched ordinary ROM input sections; KEEP entries, fixed font regions,
archive extraction and symbol providers are preserved.

Each candidate gets a real layout and relaxation pass. Size-first placement
is the default: a candidate must reduce ROM and retain ordinary PC8/PC16 reach.
The small-move planner includes fixed-source references and ordinary PC-relative
constraints, estimates final instruction bytes, and tries both sides of strong
partners. Shared-base anchor/target edges also guide clustering. Three additional
proposals are planned without shared-base hints, then measured with all valid
shared-base forms enabled. Actual relaxed image size decides acceptance. Rejected candidates restore immutable snapshots; the best accepted
layout is used. Size-first placement can make an individual reference slower
when a different set of references becomes smaller; no whole-program timing
claim follows without execution frequencies.

`--os3k-speed-placement` additionally rejects per-reference modeled cycle
regressions. `--os3k-size-placement` explicitly selects the default policy;
`--os3k-no-place` keeps the original section order. The timing model uses
68000 instruction/EA core cycles, including padding, without flash wait states.

Call islands are omitted. There is no island planner or emitter in the native
link path. The historical read-only `tests/island_estimate.py` remains available
for estimates; it does not produce applet images.

The explored A-line inlining/cloning was removed. Syscall names remain real
call targets so entry breakpoints work. An inline A-line SDK API, if pursued
separately, needs the firmware-call return slot; PC-relative PEA plus the A-line
word would be six bytes. It is not part of these compiler/linker patches.

## Allocation and cost experiments

Early call formation, pre-allocation data scratch groups and explicit relative
address costs were prototyped and measured. None beat the historical branch-only
build (before the late-folding changes below): placed cohort ROM increased by 1,086–2,072 bytes. Some frames shrank, but
repeated far calls can benefit from cached target addresses and allocation
changes can introduce other costs. No experimental allocation/cost hook is enabled.

These experiments concern the opt-in addressing representation, rather than
changes to the general m68k allocator. A separately applied representative patch,
measurements and reproduction notes are in [experiments](experiments/README.md).
`build.sh` does not apply that experimental patch.

## Native packaging

The GCC A5 patch keeps the separate-data save rule: ordinary functions inherit
fixed A5 without saving it solely for GOT/constant-pool use. Normal PIC and
save-all rules remain unchanged.

ld counts surviving initialized-data pointers after GC, sizes `.os3k.fixups`
before allocation and emits sorted big-endian RAM offsets after final layout.
BFD preserves ordinary GOT8O/16O/32O slice addends and rejects unsupported
slices, nonrebasable targets, invalid pointer locations/targets, odd sites and
duplicates. Header exceptions and the CRT table format are preserved.

The native script keeps the generated fixup table and discards compiler
metadata. One final ld invocation produces the complete ELF; objcopy extracts
bytes using existing load addresses. No new objcopy binary format is needed.

## Reproduce

Use the usual Debian C/C++ build tools, GNU make, patch, xz, curl, GMP/MPFR/MPC
development libraries, GCC 12 m68k cross compiler/headers,
`binutils-m68k-linux-gnu`, `qemu-user` and `python3-pyelftools`. Neo acceptance
also requires the workspace emulator, firmware and Pillow fixtures.

From the workspace root, with a fresh toolchain directory:

```sh
NATIVE_WORK=/tmp/os3k-tools betawise/research/toolchains/native-os3k/build.sh all
make -f betawise/research/toolchains/native-os3k/Makefile PREFIX=/tmp/os3k-tools/install OUT=/tmp/os3k-demo
make -f betawise/research/toolchains/native-os3k/Makefile PREFIX=/tmp/os3k-tools/install check
python3 betawise/research/toolchains/native-os3k/compare.py --prefix /tmp/os3k-tools/install/bin --work /tmp/os3k-comparison
python3 betawise/research/toolchains/native-os3k/accept.py --artifacts /tmp/os3k-comparison/artifacts/native-full
```

`NATIVE_WORK` defaults to `.research-work/os3k-native-toolchain`; `JOBS` defaults
to four. The script checks upstream archive hashes and applied patch
fingerprints. Binutils installs only ld; GAS, objcopy and the other utilities
are system-tool symlinks. GCC remains C-only and reuses installed target
headers/runtime and the SDK's compiler-rt; no new ABI or system install is made.

The demo defaults to the isolated local tools and writes outputs outside the
SDK. Its existing version header is an explicit input. `APPLET=DebugTool`
selects another single-source example. Use a fresh OUT when changing flags.

`compare.py` freezes SDK/app/font inputs and version metadata in a private tree,
then builds Python, ordinary native GOT, broader folds without placement, and
broader folds with native placement. Native paths use one ld plus stock
objcopy. Font/data preparation still runs normally. Overlays are restored after
each mode. A new source cohort needs a fresh comparison directory.
`--modes python-no-islands` builds a Python control with `OS3K_PC_ISLANDS=0`.
`tests/compare_shared_bases.py` performs a diagnostic relink without region
metadata in temporary object copies; it is not part of the native build pipeline.
`--report-only` renders saved measurements. `--os3k-no-place` is the ld control;
`--os3k-report` prints placement decisions.

## Validation and limits

Thirty-four focused tests pass. They include storage-class selection from the
same object, in-place/field pointer loads, variable-length MOVE/immediate/ALU/
PEA payloads, live registers, direct/tail calls, all ordinary GOT slices,
merged strings, GC/archives, malformed groups, stock objcopy renaming/extraction,
ordinary-toolchain equivalence and exact pointer tables. A placement fixture
shrinks ROM while rebasing pointers; another forbids trading away existing
near calls under the strict speed policy. Branch tests cover forward/backward
shortening, optional GAS relocations, duplicate metadata and fall-through deletion, shared-base metadata and dead-code metadata GC. An A-line regression requires calls to retain the original stub.

The native CRT variant runs under `qemu-m68k -cpu m68000` across O0/Os/O2,
frame-pointer modes, independent ROM/RAM placements and 40/80 KiB gaps.
Coverage includes dirty RAM/BSS, initialized pointers, struct pointer fields,
PEA arguments, overlapping A0 call targets/results, memory updates/copies,
varargs, VLA, hidden structure-return arguments, computed gotos, dense switches,
A5 preservation and all 32 CCR states in address fixtures.

All 28 images pass independent fixup-table and header/flat-size audits; all 19
fonts are identical across the comparison modes. Neo acceptance passed 127 deterministic
RAM/glyph/bitmap assertions, including Logo graphics and all four MicroPython
levels, using disposable flash/RAM. Diagnostics were deleted after success;
no model vision was used. Exported patches reproduce the tested GCC/BFD/ld sources exactly.

This is a supplied-script prototype, not arbitrary-script relaxation or
production optimization parity. Simultaneous
folding of two symbolic memory addresses, more complex epilogues and register
reallocation after relaxation remain unsupported. Size-first placement trades
individual-reference cycle costs for smaller final ROM. Constant tricks below are a
historical audit only, not enabled optimizations.

## Historical constant-builder audit

The audit is restricted to m68000, independent ROM/RAM rebasing, unknown incoming
scratch values, unchanged A5/stack, and the compiler's existing register/CCR
contract. No literal pool, extra known register, shared ROM base, bus-address
alias, or 68020 extension is assumed. It is a bounded instruction-family audit,
not a formal proof over arbitrary-length programs or arbitrary compiler context.

The ISA facts are in the [Motorola programmer's reference manual](https://www.nxp.com/docs/en/reference-manual/M68000PRM.pdf):
addressing sections 2.2.6/7/11/12/16 and the MOVEA, LEA, ADDA and SWAP entries.
The family manual also describes later processors; the audit uses stock GAS
`-m68000` to reject their longer-index, scaled-index and register-only variants.

| Proposed route | Result under the present contract |
| --- | --- |
| `LEA (value).W,An` | Four bytes, but the absolute word sign-extends. Positive `0xffff` needs absolute-long LEA, six bytes. |
| Zero An, then load its word | `SUBA.L An,An` zeros in two bytes, but the following MOVEA.W replaces all 32 bits by a sign-extended word again. |
| Load only An's high word | There is no high-half write or SWAP on An. Arbitrary `MOVEA.L #high<<16,An` is six bytes. |
| `MOVEQ #high,Dn; SWAP Dn` | Four bytes for certain constants, in a data register. It changes NZVC, and indexed PC/A5 addressing then has only d8. |
| Clear Dn, load word, use long index | Six bytes to build the zero-extended word, then a four-byte indexed operation: ten total. |
| Shift/multiply a small constant | Shifts and MUL operate on Dn. An doubling with ADDA is available, but small-word load plus doubling already costs six bytes before adding PC. No generic saving. |
| Multiply a PC/A5-derived address | Also multiplies the unknown runtime base. Compensating for that loses the apparent benefit. |
| Add/subtract another word | Extends reach, but each immediate word arithmetic instruction costs four bytes. Three word fields need twelve bytes. |
| LEA plus ADDQ/SUBQ | Six-byte address result in a tiny band just beyond signed-word reach; a genuine special case. |
| Relative constant pool | Can reduce a reference to eight instruction bytes, plus pool storage and placement. This is a separate sharing/island strategy. |

For an arbitrary far offset, the reviewed inline families require:

| Required result | Bytes | Reason |
| --- | ---: | --- |
| Live ROM address in An, CCR unchanged | 10 | A generic long constant needs six bytes; reading/adding PC requires a four-byte EA instruction. Two signed-word fields cover only about ±64 KiB. |
| Live RAM address in An, CCR unchanged | 8 | A5 is already a register: two-byte copy plus six-byte immediate add, or the reverse order. |
| Folded far read/call with only the existing An scratch | 10 | Six-byte relative constant plus four-byte indexed operation. |
| Far ROM store with only that scratch | 12 | PC-indexed destinations are unavailable; form the address before storing. |

Special constants can beat those general cases if GCC authorizes additional
clobbers. For example, MOVEQ + SWAP + PC-indexed JSR is eight bytes when the
required delta is within d8 of a representable upper-word constant. A long
memory load can instead use its own data-register result as the temporary:
its final MOVE.L replaces NZVC, while the selected builders preserve X. This
does not apply automatically to pointer results in An or partial-register
byte/word loads.

`tests/address_forms.py` enumerates all 256 MOVEQ seeds with 88 useful two-byte
single-known-Dn transforms: SWAP, immediate/register-count rotates, EXT,
clear/complement/logical-self operations, self-indexed bit operations,
self-multiply, TAS and Scc. Identity-only families are dominated; shifts,
ADD/SUB/NEG and rotate-through-X cannot preserve unknown X; instructions with
memory/other-register inputs or traps are outside the constant-builder model.
This yields **22,528 recipes / 4,267 distinct constants**. Stock GAS verifies
four-byte builder sizes, and QEMU checks every result with both incoming X
values. Additional address cases preserve all 32 CCR states; seven illegal
forms are rejected by stock GAS.

The pre-broader-folding cohort had 52 syntactic sparse-call sites, 75 sparse
ROM-address sites, and one LEA+quick opportunity: an optimistic **256 bytes**
before new compiler liveness/flag certificates, timing costs and layout changes.
Some recipes use slow register-count rotates or multiply. There are no current
general indexed long-data loads that can consume their own output this way.
These are potential sites, not implemented relaxations or a rebuilt size
result. The audit does not establish register availability at those call/address
sites, and does not claim that all compiler patterns are already optimal.

Reproduce from the workspace root:

```sh
python3 betawise/research/toolchains/native-os3k/tests/address_forms.py --artifacts .research-work/os3k-native-toolchain/comparison-full/artifacts/native-full
```

