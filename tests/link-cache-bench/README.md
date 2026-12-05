This benchmark freezes current sources and version strings, builds the GCC 12
inputs once, then packages every applet and font twice. Both runs use the same
canonical object/archive bytes, flags and fixed search. Output paths are fresh,
with no previous-winner hint; before/after execution order alternates by image.
The before run disables `OS3K_LINK_CACHE`; the after run enables it. Existing
rendering and layout caches stay enabled in both runs.

From the repository root:

```sh
python3 tests/link-cache-bench/inputs.py stage
python3 tests/link-cache-bench/inputs.py build
python3 tests/link-cache-bench/run.py
python3 tests/link-cache-bench/run.py --profile
```

The paired run asserts identical candidate names, deduplications, orders,
statuses, sizes and candidate applet hashes, selected section orders, and final
ELF/applet hashes. It also checks source and canonical input hashes. Profiling
is separate from timing: cProfile, subprocess counts/durations, and a live main
thread stack sample every 20 ms cover HelloWorld, MicroPython extra and one font.
These counters include tool identity/version queries. Build failures for the
unavailable Bible translations and unfinished EhBASIC are expected; only the
33 produced images enter the paired comparison.

`build/` is disposable. After recording a brief summary in `tools/README.md`:

```sh
make -C tests clean GENERATED_DIRS=link-cache-bench/build
```

For the cumulative hotspot measurements, `inputs.py stage` reconstructs the
cached baseline and cumulative implementations using the small source fixtures in
`steps/`. These fixtures preserve code revisions, not generated binaries or
experimental layouts. Their forward/reverse reconstruction is checked against
the measured tool sources. After staging and building inputs once, run:

```sh
python3 tests/link-cache-bench/stages.py 0-baseline
python3 tests/link-cache-bench/stages.py 1-assembly
python3 tests/link-cache-bench/stages.py 2-elf
python3 tests/link-cache-bench/stages.py 3-got
python3 tests/link-cache-bench/stages.py 4-scorer
```

Every cumulative step is checked against the baseline for all candidate and
binary fields. The worker records peak process RSS separately from logical
cached byte payloads; the latter exclude Python container overhead and the
other analysis caches. ELF cache input bytes are also reported separately.
Memory counters are diagnostic, and are collected outside the measured interval
where possible. The same cleanup command removes all generated variants and
measurement outputs.

The follow-up rendering/ELF entry-decoding change is source step
`5-render-elf`. To compare it against the preceding production implementation,
use fresh staged inputs and run:

```sh
python3 tests/link-cache-bench/stages.py 4-scorer --reference 4-scorer
python3 tests/link-cache-bench/stages.py 5-render-elf --reference 4-scorer
```

`freeze_components.py build/component-inputs` (with an absolute or
repository-relative destination under this benchmark's `build/`) freezes
available locally built BetaWriter/SDK assembly and MicroPython/BetaWriter/font
ELFs. `followup_components.py TOOLS INPUTS OUTPUT.json` measures three cold parses
per ELF, and three render variants per assembly with whole-render caching
bypassed. Compare its metadata/assembly/report hashes between staged tool
versions. Repeat before/after in opposite orders; these are component timings,
not substitutes for the full link/package comparison. All outputs are disposable.

Source step `6-cleanup-scans` indexes A5 boundaries and reuses post-cleanup
snapshots. For a timing comparison that alternates implementation order per
image (and records self/child CPU time), run after staging/building:

```sh
python3 tests/link-cache-bench/paired.py 5-render-elf 6-cleanup-scans
```

`paired-stages.json` includes every candidate/binary comparison, wall seconds,
combined self/child CPU seconds and peak RSS. These outputs are disposable.

For nested profiling, build a fresh private SDK plus selected applet (use
`make VARIANT=extra` for MicroPython), keep the same inputs, and run `worker.py`
normal / `--profile` plus `deep_profile.py TOOLS REQUEST OUTPUT`. The latter
records nested process-CPU spans and exact render-miss inputs; it is diagnostic
and adds instrumentation/capture overhead. `worker.py --profile` includes the
full caller graph in its output.

`replay_lines.py TOOLS CAPTURE OUTPUT --cases 3` replays every captured miss,
checks assembly and report hashes, and selectively line-traces the heaviest
cases. `replay_probe.py` compares small analysis prototypes (`--prototype`) with
all hashes checked. `deep_prototypes.py TOOLS ELF OUTPUT --parts` tests provider
lookup and exact chain/refinement bookkeeping on an ELF-derived model, checking
orders, scores and reports. `score_breakdown.py TOOLS ELF OUTPUT` separates bulk
packing from native evaluation without a timer around every call. These are
component/model experiments; production qualification still requires paired
full-corpus candidates/binaries and trajectory tests.

`prepare_deep.py` automates that representative build from a fresh benchmark
`build/` directory. Unlike `inputs.py stage`, it keeps current production tools
rather than reconstructing older source steps:

```sh
python3 tests/link-cache-bench/prepare_deep.py
python3 tests/link-cache-bench/worker.py tests/link-cache-bench/build/source/tools tests/link-cache-bench/build/extra-request.json tests/link-cache-bench/build/extra-normal.elf
python3 tests/link-cache-bench/worker.py tests/link-cache-bench/build/source/tools tests/link-cache-bench/build/extra-request.json tests/link-cache-bench/build/extra-calls.elf --profile
python3 tests/link-cache-bench/deep_profile.py tests/link-cache-bench/build/source/tools tests/link-cache-bench/build/extra-request.json tests/link-cache-bench/build/extra-spans.elf
```

Compare candidate/binary hashes across modes; use the resulting
`extra-spans.deep.json` for replay. Nested span rows overlap and split-scorer
per-call timers add overhead; use `score_breakdown.py` for untraced loop-level
calibration. The normal worker gives process/child CPU and wall baselines.

The provider/clustering/refinement bookkeeping comparison uses cumulative
source steps `7-provider`, `8-cluster`, and `9-refine`. Stage/build fresh inputs
with the commands above, then run:

```sh
python3 tests/link-cache-bench/bookkeeping.py
```

It compares production step `6-cleanup-scans` with each cumulative speedup on
all produced applet/font images. A balanced Latin square varies implementation
position and adjacency by image; all four runs use identical canonical inputs,
fixed search settings and fresh output paths. Candidate order hashes, candidate
statuses/sizes/applet hashes, selected orders, final ELF and applet bytes must
match the baseline. Wall and combined self/child CPU times are recorded in
`build/bookkeeping.json`. The existing cleanup command removes all outputs.
`tests/qemu/test_layout_bookkeeping.py` separately compares every refinement
proposal against the frozen baseline on deterministic synthetic graphs, tests
exact rational heap ties, and checks provider range boundaries and overlaps.

Use `--fresh` to discard partial timing outputs before repeating the entire
suite. `--summary tests/link-cache-bench/RESULTS.md` records a brief result;
adding `--clean` removes the generated corpus after a successful comparison.

For a repeated component check, retain the corpus until this finishes:

```sh
python3 tests/link-cache-bench/bookkeeping_components.py \
  tests/link-cache-bench/build/stages/6-cleanup-scans \
  tests/link-cache-bench/build/stages/9-refine \
  tests/link-cache-bench/build/bookkeeping/11/6-cleanup-scans/output.elf \
  tests/link-cache-bench/build/components.json
```

Index 11 is MicroPython extra in the 33-image corpus; choose its matching path
if the available image set changes. The check alternates original/optimized
implementations three times in one process, using the same ELF-derived model
and native scorer. It verifies provider answers, chains, refined orders and
reports, and records median process CPU times. This isolates component costs;
it does not replace full-corpus timing. Summarize briefly, then use the normal
Makefile cleanup command to remove all generated inputs and measurements.
