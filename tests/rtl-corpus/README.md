> Historical Python-pipeline measurements; source preserved at `9739504`.

# m68k final RTL compatibility corpus

Compiler requests and compressed responses are committed offline fixtures.
Run `python3 tests/rtl-corpus/run.py` and then the same command with
`--profile o2` to regenerate ignored assembly, RTL and analysis files before
running `executable.py` or the size-stage qualification drivers. No network is
used unless `--fetch` is explicitly supplied. Local captures, executable build
outputs and emulator sessions are generated artifacts and are not committed.
`baseline-reader.py` is the pre-extension reader from placement commit
`b6ed7b7`; stage qualification uses it as an independent historical reference,
without requiring an old generated tools snapshot.

## Optimization-extension qualification

The four incremental GCC12 optimization extensions are documented in
[the measured stage report](../rtl-size/stages-README.md). The current
`expected.json` includes verified multi-instruction group facts; the original
strict-reader parity hashes remain in `expected-pre-extensions.json`.

Before publishing the new hashes, every old capture was checked with the
frozen old reader against its original hash. All old hint dictionaries,
assembly text and UID mappings were required to remain identical. Added facts
were allowed only for multi-instruction UIDs, then checked by independent
architectural assertions and the complete cached executable differential matrix.
The final run passed 208 images / 648,960 differential rows, across both
profiles, both placements, all 13 listed compiler versions and all 32 input CCR
states. It also checks results, arguments, preserved registers, stack/guards and
flags. The final safety review reproduces those 156 capture dictionaries exactly.
Production compiler eligibility remains GCC12; this does not qualify GCC13–16
for production optimizations or certify unexercised constructs.

The original parity workflow below is historical evidence from before these
explicit optimization extensions. Replay commands still validate the current
qualified hashes. `tests/rtl-size/qualify_stages.py` creates isolated expectation
files and preserves prior executable reports; `executable.py --expected PATH`
selects such a reviewed expectation file for a replay.


Executable stage-2 coverage, commands and evidence are documented in
[EXECUTABLE.md](EXECUTABLE.md). The compact run report is
[execution-results.json](https://github.com/betawise/betawise/blob/9739504/tests/rtl-corpus/execution-results.json).

Six public, self-contained C translation units exercise 14 functions: narrow and
wide arithmetic, partial writes, global/address/indexed/volatile memory, loops,
switches, direct/indirect/tail calls, inline assembly and setjmp rejection.
This is an initial compatibility corpus, not complete GCC or optimizer qualification.

On 2026-11-30, all six compiled on Compiler Explorer m68k GCC 13.1–13.4,
14.1–14.4, 15.1–15.3 and 16.1–16.2 (156 compilations across two flag profiles). Each returned final RTL
and assembly preserving -dP RTL records, UID comments, directives and labels.
All five ordinary translation units yielded hints without rejected functions;
the two opaque functions were rejected as expected. One-to-many RTL/assembly
mappings still retain the existing fallback. GCC 15 and 16 generate different
code in some probes; no version-specific parsing rules were needed.

Per compiler, the corpus has 12 accepted functions and two expected opaque
rejections. The usable one-to-one mapped-instruction counts are:

| GCC releases | Production profile | O2 profile |
| --- | ---: | ---: |
| 13.1–13.4, 14.1–14.4 | 114 | 131 |
| 15.1–15.3 | 107 | 123 |
| 16.1–16.2 | 106 | 122 |

All 156 analyses match the old reader exactly. Newly accepted functions: zero;
changed hint dictionaries: zero. This intentionally establishes a baseline before
expanding semantic support.

## Independent semantic checks (stage 1)

`test_semantics.py` specifies small RTL functions and their expected effects,
successor UIDs and live-before/live-after sets by hand. There is no reference
liveness solver and no generated semantic snapshot. The independent register map
and ABI-preserved set live in `semantic_checks.py`; expectations do not import
masks or derive answers from the production reader.

The 12 tests cover:

- Whole, narrow and multi-register values; extensions; subregister/bitfield
  destinations; memory addresses, pre-decrement/post-increment, use and clobber.
  Expectations describe conservative liveness transfer masks, not exact physical
  writes: narrow writes retain the old destination as a use, and address updates
  remain uses without killing incoming address liveness.
- Diamond joins, backward loop edges and fixed-point propagation; partial writes
  and deliberately contradictory REG_DEAD notes; condition-code liveness.
- Call argument-use lists and explicit clobbers, values live across calls,
  tail calls, ordinary/simple returns, wide return values and barriers.
- Exact rejection reasons and absence of hints for computed/unknown jumps,
  missing labels, unresolved pseudos, unsupported modes, inline assembly,
  setjmp/nonlocal/exception returns, exception regions and incomplete RTL.
  A rejected function must not discard a valid neighboring function's hints.
- One-to-many UID mappings, and function-wide revocation after an assembly
  register mismatch or a non-C return encountered after an otherwise valid site.

The replay runner also invokes `verify_capture` independently of the frozen
hashes and before allowing baseline recording. Every capture checks the exact
source-defined function set. Additional assertions on three translation units
run in each of the 26 compiler/profile combinations:

| Probe | Independent expectations |
| --- | --- |
| memory/address | GOT-load effects, live return value, restored A5, exact free registers |
| smoke/probe | Node coverage, taken/fallthrough edges, live D0/D1 and A5, terminal returns, no hints for CMP+JLE expansion |
| opaque | Exact rejection reasons and no hints for either function |

A0/D0 pointer-return expectations are specified separately for the installed
Linux compiler's explicit A0-to-D0 copy sequence; this is an ABI/sequence
contract, not a compiler-version exception. An independent synthetic case tests
that contract even when a local cross compiler is unavailable. Fault-injection
checks ensure the capture assertions reject incorrect effects, free registers,
liveness and successors, including borrowing a live pointer-return register.

Run these tests without a compiler, network or emulator:

```sh
python3 tests/rtl-corpus/test_semantics.py
```

The QEMU Makefile runs them before both offline replay profiles. Successful
capture checks are recorded in each capture's `semantics.json` and in the
`semantic_checks` field of the profile results. Local capture mode runs these
checks too. All 156 saved captures and both local GCC 12.2 profiles pass; the
frozen baseline hashes and production optimizer sources are unchanged by stage 1.

These selected independent assertions complement the full parity checks; they
do not independently certify every instruction in every captured function.
Cross-version executable differential testing is implemented separately in
[EXECUTABLE.md](EXECUTABLE.md); real applet/font acceptance remains stage 3. No new constructs or compiler versions
are enabled for optimization here.

Validation also passed `test_rtl_hints.py` (8 tests),
`test_assembly_analysis.py` (2 tests), and `relative-fixups.py`, including its
768 operand/CCR/placement comparisons and 1,536 input states in both proof modes.
No Neo screens or model inference were used.

Run from the repository root, without network access:

```sh
python3 tests/rtl-corpus/run.py
python3 tests/rtl-corpus/run.py --profile o2
```

The runner checks every capture against frozen baseline hashes in `expected.json`.
These hashes were generated with the pre-change `tools/rtl_hints.py` implementation
from the git HEAD used for this work (blob fb03a11), then compared against the
stricter parser. They cover the complete hint dictionaries, rejection reasons,
UID/assembly mapping and cleaned assembly, not just instruction counts.
The production profile follows Makefile.common (-Os, soft float, short enums,
no store merging, section splitting and the firmware FORTIFY settings); the
o2 profile retains the initial -O2/-ffixed-a5 smoke-test configuration. This
frozen-hash comparison checks behavioral parity. The stage 1 tests described
above add independent semantic assertions. Additional register-effect and
malformed-input assertions live in
`tests/qemu/test_rtl_hints.py`; its existing QEMU case compares optimized and
original values, SP and CCR.

Capture with an installed compiler (outputs ignored under `local-captures/`):

```sh
python3 tests/rtl-corpus/run.py --local-cc m68k-linux-gnu-gcc
```

GCC 12.2.0 was also checked locally on all six probes against the old reader,
with identical results. `--baseline /path/to/old/rtl_hints.py` compares the complete
analysis directly for either local captures or remote replay. The local capture
mode records artifacts and analysis; the frozen version matrix checks apply to
remote replay.

To fetch missing remote captures, explicitly opt into sending the public probe sources
to godbolt.org (requires curl/network; sequential requests, 60-second timeout):

```sh
python3 tests/rtl-corpus/run.py --fetch
python3 tests/rtl-corpus/run.py --fetch --profile o2 --versions 16.2
# Use --fetch --refresh to replace existing captures.
```

Remote captures retain the exact request and losslessly compressed raw JSON
response, extracted `original.s` and `final.rtl`, and readable `analysis.json`.
`results-production.json` and `results-o2.json` record compiler IDs, artifact SHA-256 values and per-probe counts.
All assembly filters are disabled; `filteredCount`, compile success, truncation,
compiler `.ident`, final-pass selection and required records are asserted.
Compiler Explorer supplies its own driver arguments (including `-g`); our request
adds `-g0` and `-fno-verbose-asm` as well as the production CPU/PIC/register flags.
The response records the actual complete compilation command. The assembled text
is reconstructed from CE's returned line records; the original response is retained.

Do not regenerate expected hashes to silence a failure. Inspect changed register
facts, mapping and rejection reasons, and add independent semantic assertions
before deliberately updating expectations. New probe/flag/version combinations
need reviewed baseline entries. Capture does not automatically bless them. Deliberate baseline creation uses
`--record-baseline --baseline /path/to/old/rtl_hints.py` and requires exact
comparison against that independent reader before saving expectations.

The production GCC 12 eligibility gate, supported semantic effects, physical flag
proofs, one-to-one mapping restriction and conservative fallback are unchanged.
Cross-version dump compatibility alone does not enable GCC 13–16 optimization.
Future semantic additions should report previously rejected functions newly
accepted, separately from changes in usable mapped instructions.
