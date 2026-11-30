# Invocation-local layout and rendering reuse

Historical measurement record. The experimental replay scripts and generated
artifacts named below were disposable and have been removed. Their paths describe
the original measurement, not maintained reproduction entry points. See
[README.md](README.md) for current reproduction commands and
[ORIGINAL-SEARCH.md](ORIGINAL-SEARCH.md) for the final full mode.

The optimizer now keeps exact layout projections and cleaned assembly text in
RAM for one link/package invocation. It does not render or assemble candidates
to score them. Layout evaluations use a frozen discovery model and group
geometry, with normalized order, margin and ROM policy as keys. The winning
projection is reused by island planning. Returned mutable results are copied.
Order normalization also uses set membership instead of repeated list scans.

The rendering cache keys the complete compiler record (including island edits),
local enabled/disabled decisions, renderer and optimizer environment. Hits restore
all three cleanup report tables, including absent entries. Nested packaging and
linking share the cache; entries are cleared on exit, including failures. There
is no cross-build filename cache or stale-file invalidation problem. Both caches
are enabled by default, with diagnostic `OS3K_LAYOUT_CACHE=0` and
`OS3K_RENDER_CACHE=0` switches.

## Reproduction and scope

Run `python3 research/function-placement-extra/bench_cache_reuse.py PHASE`.
The script rebuilds and packages Extra from frozen original compiler objects,
with both caches off and on for each placement policy. C compilation is excluded;
the measured wall and CPU times cover the optimized link/package pipeline.
The optional disk assembler cache is disabled. Input and tool hashes, complete
profiles, reports and images are retained under `cache-reuse/PHASE/`.

`before` captures the previous implementation. `final` and `repeat` use the new
implementation with caches off/on. `after` is an intermediate measurement before
the set-membership/copy optimization. Host load and CPU throughput varied enough
that a single wall-time speedup would be misleading; all samples are retained.

## Correctness

Both applet images are byte-identical to the prior artifacts:

| Policy | ROM bytes | RAM bytes | Applet SHA-256 |
|---|---:|---:|---|
| Baseline placement | 214056 | 80404 | `ccae14a03954afc92e5b9027dbb2ba3c3b348261f2bf66f90f86bcab339cf6c7` |
| Improved cold ordering | 213912 | 80388 | `4274d52dbcd91a12f211ce5a1fa31b4059c742507ccc4ae26fd70059f9fe01f8` |

Cleanup report contents also match between cache-off/on runs. Checked fast layouts
were accepted without PIC fallback. `cache-reuse/verify.py` verifies images and
reports and writes `verification.json`. The prior cold image's 57 deterministic
Neo assertions remain applicable by byte identity; that suite was not rerun.

42 focused tests pass: memory caches (11), build tools (5), canonical linker
layout (5), ELF reader/zero-GOT pointer rebasing with real m68000 execution (5),
PC islands (8), section ordering (8). Log: `cache-reuse/tests.log`.

## What the rendering timer means

There are 227 object records in discovery and 227 in the final assembly pass:
454 requests, independent of candidate count. These include repeated SDK records.
Cold ordering now renders/cleans 311 unique variants (143 hits); baseline renders
309 (145 hits). There are still 454 assembler subprocesses: this change caches
text and analysis, not object bytes. A separate optional assembler cache exists.

In the final uncached baseline profile, actual text emission takes 0.396 CPU s.
The A5 pass takes 1.543 s, liveness 1.433 s, and post-cleanup 3.828 s. The old
combined timer therefore mostly measures analysis/proofs, not string rendering.
The profiler now distinguishes these stages and request overhead.

Cold layout evaluations fall from 93 to 26 (67 hits); baseline from 6 to 4.
Peak Python RSS in the final cold pair rises from 150736 to 219648 KiB
(about 147 to 215 MiB). The cache lifetime is bounded to one invocation.
The remaining cold profile is led by island-network planning and ordering;
ELF parsing is approximately 1.24 CPU s in the final cached cold sample.

## Link/package timing samples

| Run | Caches | Placement | Wall seconds | CPU seconds |
|---|---|---|---:|---:|
| before | off | baseline | 21.380 | 15.709 |
| before | off | heuristic | 64.848 | 43.701 |
| final | off | baseline | 19.995 | 14.896 |
| final | off | heuristic | 27.491 | 27.391 |
| final | on | baseline | 14.229 | 13.071 |
| final | on | heuristic | 27.179 | 26.471 |
| repeat | off | baseline | 12.392 | 11.882 |
| repeat | off | heuristic | 90.973 | 45.491 |
| repeat | on | baseline | 28.986 | 15.863 |
| repeat | on | heuristic | 84.134 | 40.561 |

The final cold on/off pair improves by 0.31 wall s / 0.92 CPU s; the
repeat pair by 6.84 wall s / 4.93 CPU s. Baseline on/off timings disagree
between samples as host conditions change. These data establish eliminated
work and unchanged output, but do not establish a stable wall-time percentage.
The pre-change cold sample is 64.85 wall s / 43.70 CPU s, versus cached new
samples of 27.18–84.13 wall s / 26.47–40.56 CPU s.
