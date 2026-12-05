> Historical Python-pipeline measurements; source preserved at `9739504`.

# Executable RTL differential tests (stage 2)

Run from the betawise repository root:

```sh
make -C tests/qemu check-rtl-executable
# Or select a smaller matrix:
python3 tests/rtl-corpus/executable.py --versions 13.1 16.2 --profiles production
```

The full matrix uses the saved Godbolt GCC 13.1–13.4, 14.1–14.4, 15.1–15.3
and 16.1–16.2 captures, both production and O2 profiles, and two data placements.
It needs m68k GNU binutils/GCC, pyelftools and qemu-m68k locally; no network or
Godbolt runtime execution is involved. CROSS_COMPILE selects the local assembler
and linker tool prefix. The local GCC driver only assembles the captured code
and the handwritten driver; it does not recompile the C probes.

## What executes

Every one of the 14 captured functions has runtime cases. The 130 input cases
include both sides of the smoke branch, zero/nonzero/negative loop bounds,
all switch arms and default, direct/indirect/tail calls, array indices and walk
lengths, narrow signed/unsigned boundaries, partial writes and 64-bit carry and
signed-boundary additions without signed overflow. Each case runs with every
one of the 32 initial X/N/Z/V/C states: 4,160 observations per executable.

Each of the 52 compiler/profile/placement configurations executes four modes:

| Mode | Actual assembly/adapter path |
| --- | --- |
| original | Assemble the canonical Godbolt instructions directly; no adapter rewrites |
| assembly | Real make_record/compile_record, with no RTL hints and OS3K_RTL_HINTS=0; folding and post-cleanup off |
| rtl | Same adapter controls as assembly, with captured RTL hints enabled |
| full | Real adapter with captured hints, operand folding and post-cleanup enabled |

The three adapter modes retain A5 cleanup, assembly CFG liveness and generated
TST cleanup. Each record carries the normal allowed A0/A1 metadata and original
source hash. No facts are fabricated or marked free to force a rewrite.

For every configuration, an accepted scratch proof must explicitly be
`rtl-free`, name a function exercised by the driver, and correspond to fewer
PEA stack transfers than the assembly-only run. The no-hints mode must not
report any RTL scratch proofs. This prevents a passing comparison that never
actually tests an RTL-authorized transformation.

Godbolt expands GCC tabs in its assembly presentation. The harness normalizes
only leading whitespace and mnemonic/directive separators, preserving operands,
strings, labels and line positions. It verifies the saved assembly and final RTL
against the lossless API response, the request against the current source/flags,
the original analysis against frozen stage-0 hashes, and equality of all facts
before/after normalization. Stage-1 independent capture assertions run again on
the exact text supplied to the adapter.

## Observations and independent expectations

The handwritten assembly driver snapshots SR and all registers immediately after
each return. Its fixed 38-word records include:

- D0, and D1 for 64-bit results;
- all five output CCR bits and SP before caller argument cleanup;
- D2–D7 and A2–A6, with independently specified sentinels (A5 is the GOT base);
- helper invocation count/identity and all five argument-log slots;
- the global, six array elements, both stack boundary guards and incoming caller
  argument slots.

Each executable is checked against Python arithmetic/source-level expected
results, preserved-register sentinels, SP, helper arguments and watched memory.
Then the complete observation stream from each optimized mode must exactly
match the original, including CCR and incoming argument slots. C does not
specify return CCR, and GCC tail calls may reuse incoming argument slots; those
fields therefore have differential expectations rather than invented C-level
invariants. Non-result caller-clobbered D1/A0/A1 and private stack scratch bytes
are intentionally outside the comparison because valid rewrites may change them.

Small handwritten ABI-compatible helpers implement the external callees and log
all actual arguments before calculating their result. The `setjmp` symbol is a
plain returning stub, testing the rejected-function fallback; this does not test
real setjmp/longjmp or nonlocal control transfer. The empty inline-assembly probe
also remains rejected for RTL hints. Helper logs exercise observable writes;
the current compiler-generated memory probes themselves read their arrays/global.

The global is fixed at 0x80001000 for A5-relative references and 0x16000 inside
.text for PC-relative references. Helpers precede probe code at 0x10000; driver,
stack, GOT and watched memory addresses are fixed across modes. Pointer results
are checked against linked symbols rather than masked away. Linker range errors
and the adapter's overflow_sites relocation check must both pass. These are
in-range placements, not new tests of the solver, call islands or far fallback.

## Evidence

The default output is the ignored `execution-build/` directory. It preserves:

- canonical input assembly, adapter records and emitted assembly/objects;
- driver source, linker scripts, linked ELFs and input artifact hashes;
- exact command lines, assembler/linker diagnostics, raw QEMU observation streams
  and 30-second-bounded QEMU execution logs;
- scratch proofs with function/UID/target provenance, per-image assertion results
  and per-configuration differential results.

`execution-results.json` is the compact retained report. It records the requested
matrix, source hashes, driver hash, tool versions, observation field names, input
artifact hashes, accepted RTL scratch proofs and output hashes for all modes.
The top-level reports are marked running at startup and passed only after the
entire requested matrix succeeds. A failed process exits nonzero and keeps its
artifacts. A subset run records only its explicitly requested matrix.

The full matrix comprises 208 QEMU processes and 648,960 original-versus-optimized
observation comparisons (52 configurations × 3 optimized modes × 4,160 states).
The harness unit tests inject bad results, SP, preserved registers, helper logs,
watched memory, guards, CCR and argument slots to verify that failures are caught.

This harness feeds final-RTL facts directly to make_record only inside the test.
It does not invoke or modify the production compiler's GCC-version eligibility
gate. Passing this corpus supplies executable evidence for the covered forms;
real applet/font builds and deterministic Neo acceptance remain stage 3.
