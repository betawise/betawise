# Compact rANS and tANS versus predictive Huffman on Neo

Retention update (2026-11-30): generated builds, caches and raw test diagnostics were retired after validation. Reports, compact results/provenance and reproduction sources remain; see the [cleanup and unchanged-production decision](../../../cleanup-20261130.md). Generated paths below identify the original runs or outputs a rerun creates.
Only one study-level `results.json` is retained; repeat records and full build/validation diagnostics are generated under ignored `build/`.

Research performed 2026-11-30. These measurements retain the same KJV→NKJV and
ESV→NASB source-conditioned predictors, alignments and source text as the
[previous prediction study](../README.md). They replace only the entropy coding
and its ready-to-use ROM structures. No BibleWise applet, loading UI or saved
session was changed.

## Findings and recommendation

**Compact ANS does not materially improve the complete storage/speed tradeoff
for these predictors. Keep fast predictive Huffman as the default candidate.**
The older 50.93 ms versus 95.43 ms global-model result remains valid, but this
workload includes dynamic context selection, base decoding and shared spelling
lookup. The table advantage is much smaller in the complete pipeline.

With all lookup tables and models counted, fast Huffman costs **2,164.8 KiB for
KJV/NKJV** and **2,192.0 KiB for ESV/NASB**. The smallest rANS/Huffman hybrid saves
only **4.8 KiB** on KJV/NKJV and takes **0.47% longer** on Psalm 119. On ESV/NASB,
the smallest rANS variant is **1.6 KiB larger** and **0.16% slower**. This is not a
meaningful data-footprint upgrade; dedicated decoder-code sizes could outweigh
the few KiB involved and were not compared separately.

The fastest pure-rANS lookup layout is **1.13% / 1.67% faster** than fast Huffman
on Psalm 119, at **142.8 / 146.9 KiB** extra complete data. Compact CDF search
without acceleration is slower than Huffman on both pairs. A small bucket table
gets close to Huffman speed, with a larger model. rANS state updates use the
native 16-bit multiply and fixed-16-bit mask/high-word fast path; this result is
not caused by substituting software division for the intended kernel.

**tANS is workable as a small-context hybrid, but its table cost is unattractive
for this storage-first applet.** The smallest tested tANS hybrids add
**89.4 / 80.6 KiB**, for **1.33% / 1.65%** faster Psalm 119 decoding. The fastest
packed tANS hybrid adds **286.8 / 293.9 KiB**, for **1.97% / 2.25%** faster decoding.
Packed four-byte entries were actually tested. Their additional table coverage
within the same budget gives only modest gains; the result does not rely solely
on a padded six-byte layout.

The native full-pipeline Psalm 119 medians are:

| Pair | Fast Huffman | Smallest rANS hybrid | Fastest rANS | Fastest packed tANS |
|---|---:|---:|---:|---:|
| KJV/NKJV | 1.270 s | 1.276 s | 1.256 s | 1.245 s |
| ESV/NASB | 1.165 s | 1.167 s | 1.146 s | 1.139 s |

The body-only KJV/NKJV predictor has more favorable ANS data costs (see below),
but it is a diagnostic without headings/styles and uses its prior fixed source
predictor. It is not evidence that the fully formatted predictor has the same
benefit, or a fresh joint search over each coder's best statistical model.

The larger storage gain came from source-conditioned prediction rather than
changing the entropy coder. Optimizing the common context directory or changing
the statistical/phrase model is a more promising next investigation than paying
roughly 0.1–0.3 MiB for the measured 1–2% entropy-coder speed gains. That is an
engineering recommendation from these implementations, not a bound on ANS/tANS
or a claim that native multiply cannot beat Huffman.

## Scope and accounting

The full-format comparisons hold the prior 32 KiB-budget contextual edit model
fixed for each pair. Body-only diagnostics hold their previous winning predictor
fixed: aligned source for KJV/NKJV, contextual edits for ESV/NASB. There is no
model retraining to favor a coder. Context choice remains causal, using current
and adjacent source tokens and decoded target history; COPY, skip, substitute,
insert, length and literal decisions are all encoded.

Complete data totals include the directly encoded base, shared front dictionary,
both separate Full search indices, metadata, verse counts, caches, source/target
ID mappings, all probability and context directories, every lookup/transition
table, chapter framing and all payload bytes. Actual serialized ROM-ready models
are counted, rather than estimating payload entropy or omitting decoder tables.

The original target frequency tables, grammar, pruning summaries, payload and
chapter records are replaced using the same ledger as the prior study. The new
archive contains a 64-byte wrapper, its model (including a 64-byte model header),
20-byte chapter records and payloads. All alignment, deduplication and padding in
the stored model is counted. No runtime model construction or allocation is used.
Model tables share byte-identical arrays when possible; tANS state tables can be
shared between different outcomes having the same normalized frequency vector.

For the timed combined path, the base's local-to-union mapping is a direct
16-bit ROM table. Its additional **9,828 bytes for KJV** and the separately
recorded ESV cost are charged, replacing the former compressed mapping. The
256-slot production-style target spelling cache is rebuilt for shared global
IDs and its actual replacement-size difference is charged. It is a ROM lookup,
not a free host-side dictionary. This ready-to-run layout explains differences
from the earlier host frequency-table totals. Decoder code is reported separately;
these are not installed applet sizes or a comparison of specialized executable
sizes for each coder.

## Entropy variants

* `huffman` has canonical code groups and eight-bit ROM lookups for large base
  distributions. `huffman-fast` adds four-bit lookups to suitable small contexts.
  Stored outcomes/code groups replace the old training-frequency descriptions.
* `rans-cdf` finds the outcome by binary search over compact cumulative ends.
  `rans-bucket4/8` add 16/256-bucket bounds for larger distributions.
* `rans-flat-global` uses direct 65,536-slot uint16 tables for large global
  distributions and small bucket tables elsewhere. Every table is charged.
* `rans-huff` uses Huffman for large fallback alphabets and rANS for sparse
  distributions, avoiding a large rANS fallback lookup. Two independently framed
  entropy streams are selected causally by the known distribution.
* `rans-mixed12` and `rans-adaptive8` reduce probability precision for small
  alphabets; the latter starts at eight bits. `rans-huff8` applies that precision
  policy with the Huffman fallback.
* `tans{5,7,9}-64` and `tans7-256` are hybrids with uniform 32/128/512-state tANS
  on selected small distributions and bucketed rANS for the remaining outcomes.
  The suffix caps tANS transition tables at 64/256 KiB; other model and fallback
  lookup bytes remain additional and counted. Hot identical shapes share tables.
* `tansp...` packs transitions into four bytes when the local alphabet fits 256
  outcomes, retaining six-byte entries if a larger local alphabet needs them.
  Local indices map through counted uint16 outcome arrays to full word IDs.
  These variants use the same caps and charge all packed tables.

These are table-ANS kernels using FSE-style symbol spreading and inverse-state
construction, with custom chapter framing and forward MSB-first bit reads. They
are not stock interoperable FSE files. The table-building equations follow the
[primary FSE implementation](https://github.com/Cyan4973/FiniteStateEntropy/blob/dev/lib/fse_compress.c).
The rANS recurrence and stack direction follow the
[primary rANS reference](https://github.com/rygorous/ryg_rans/blob/master/rans_byte.h).
Single-outcome distributions bypass all entropy coders, including Huffman.

Encoding records the forward distribution/outcome sequence, then pushes ANS
symbols backward. Runtime decoding selects distributions and emits the target
forward without receiving that decision tape, target text or alignment plan.
All frequency normalization and restart-state costs are measured. rANS uses
positive power-of-two frequencies and state bounds that keep both update operands
within 16 bits. The m68000 build contains native `MULU.W` and no software divide
or 64-bit arithmetic. Its 16-bit scale fast path uses constant masks and high-word
extraction. Huffman's original root decoder is retained after an attempted
constant-root branch made its measured implementation slower.

## Why the measured tANS implementation is a hybrid

A uniform full-table tANS model covering the large fallback alphabet requires
at least 14 state bits. Applying the tested six-byte table format to every
non-singleton normalized shape, even with sharing, costs roughly 80–90 MiB for
these models before payload or other resources. Packed uniform tables still cost roughly 55–60 MiB. The exact size-only analysis
is in the validation section of `results.json`; this is not a measured payload or a fundamental bound on
all possible tANS implementations. The measured hybrid gives small alphabets
small tables and leaves the large fallback to rANS. Packed four-byte tables are
also measured rather than rejecting tANS on avoidable padding alone.

## Neo measurements and validation

The timed decoder runs freestanding m68000 `-O2` code under the local original-ROM
Neo 3.15 MAME configuration, measuring **emulated instruction time**, not host
wall time. IRQs are masked during each call. Models, dictionary, caches, mappings,
base compressed data and target payloads are read directly from staged Flash.
All models/lookup structures needed by the kernel are prebuilt in the counted
ROM resources; initialization is included in each measurement.

Each variant is measured three times on Genesis 1, Psalm 119, John 3 and Psalm 117:

* Source-ready byte mode supplies an already decoded source-ID fixture and
  reconstructs target native-byte tokens using the spelling cache/front dictionary.
* Combined byte mode really decodes the base's production HUF04 word/phrase stream,
  maps its IDs and feeds the predictor through a bounded lookahead. It receives
  no predecoded source-ID assistance.
* Source-ready ID mode isolates prediction and entropy work from spelling lookup.
  Its predecoded fixture is diagnostic, not an uncounted proposed deployment file.

The output is the exact backend token stream, preserving inline style/layout
controls. UI formatting, font rendering, OS file layout and search execution are
outside these times. The benchmark captures a full chapter into a separate 64 KiB
RAM buffer. Stack measurements include decoder state and word scratch; they do
not establish a 512-byte resumable output API or a formal stack bound.

Every timed output is dumped from guest RAM and compared byte-for-byte with
independent corpus expectations. Raw output, control records, boot state,
instruction-phase timestamps, code, Flash/RAM images, compiler flags and hashes
are preserved under ignored `build/neo-*` directories. All runs use disposable
Flash/RAM. Boot uses ordered OS key-wait/RAM predicates with a bounded deadline;
case completion requires both the phase marker and return trampoline. There is
no screenshot or model-vision oracle and no display outcome is asserted.

The same C decoder also checks every chapter on the host: source-ready output,
real combined base output, and cached combined output. Regressions cover empty
streams, singleton/biased/uniform distributions, edits/copies, and both cached
bytes and ID output. tANS construction exhaustively checks inverse transitions
for every state/symbol in every selected table. See the validation section of [results.json](results.json)
for counts, model costs, aggregate timings and source/compiler identities. Raw artifact hashes are regenerated under ignored `build/`.

The reported final comparisons use one frozen decoder build with native rANS16
fast paths, the retained Huffman root implementation, and packed/unpacked tANS
support. Earlier generic and cache-control cohorts are retained as diagnostics,
not mixed into the final timing matrix. These are measured implementations,
not proof of a universal speed ordering; context-directory optimization could
change how much time remains in the entropy kernels.

## Final validation totals

The frozen final decoder passes **1,296 Neo/MAME cases**: 18 layouts × 2 pairs ×
4 chapters × 3 pipeline modes × 3 repetitions. Every captured output matched
byte-for-byte. All three repeated timings are identical at the recorded
nanosecond precision. The maximum observed stack high-water is **532 bytes**,
including decoder state; the 64 KiB diagnostic output buffer is additional.
The common all-codec decoder is **4,078 text bytes**. No dynamic model RAM or
runtime table construction is used.

Host validation covers **72 complete archives**, **171,216 uncached chapter
checks**, **85,608 cached combined checks**, and **90 regression cases**, in
addition to exhaustive inverse-state checks for each selected tANS table. All
model/payload costs, source identities and aggregate timings are retained; per-output hashes and repeated diagnostic records are regenerated under ignored `build/`.
Earlier boot-predicate diagnostics and intermediate code/layout trials are kept
under `build/`; only the final frozen cohort supplies the tables below.

## Reproduce

The previous prediction study's generated model archives and input plans must
exist first; follow its reproduction commands if starting from a clean checkout.
A host C++17 compiler, gcc, m68k-linux-gnu toolchain, local Neo firmware and the
workspace's `mame/neodiag` binary are required. From the workspace root:

```sh
python3 betawise/research/bible-reader/multi-translation/prediction/ans/measure.py --compile
python3 betawise/research/bible-reader/multi-translation/prediction/ans/measure.py --pair KJV-NKJV --view full
python3 betawise/research/bible-reader/multi-translation/prediction/ans/measure.py --pair ESV-NASB --view full
python3 betawise/research/bible-reader/multi-translation/prediction/ans/measure.py --pair KJV-NKJV --view body
python3 betawise/research/bible-reader/multi-translation/prediction/ans/measure.py --pair ESV-NASB --view body
python3 betawise/research/bible-reader/multi-translation/prediction/ans/verify.py
python3 betawise/research/bible-reader/multi-translation/prediction/ans/neo.py --pair KJV-NKJV --cached --repeats 3 --output betawise/research/bible-reader/multi-translation/prediction/ans/build/neo-KJV-NKJV-packed
python3 betawise/research/bible-reader/multi-translation/prediction/ans/neo.py --pair ESV-NASB --cached --repeats 3 --output betawise/research/bible-reader/multi-translation/prediction/ans/build/neo-ESV-NASB-packed
python3 betawise/research/bible-reader/multi-translation/prediction/ans/summarize.py
```

Pair/view host jobs may run independently after compilation. Native jobs may run
independently. Existing native output directories are deliberately not reused;
choose fresh names or a fresh build tree for repeat runs. Generated decision tapes
are input-specific; remove them when changing the upstream predictor/source.

## Measured results

These are complete backend data totals with both Full search indices, ready-to-use
ROM models/lookups, fixed source-ID mapping, and the production-style target
spelling cache. Decoder code/UI/fonts are additional. Times are median of three
Neo/MAME runs; combined mode decodes the compressed base and reconstructs the
target native-byte token stream. No target text is supplied to the decoder.

### Useful full-format profiles

| Pair | Profile | Variant | Complete KiB | Psalm 119 ms | Faster than fast Huffman | Extra KiB |
|---|---|---|---|---|---|---|
| KJV-NKJV | Fast Huffman | huffman-fast | 2,164.8 | 1270.12 | 0.00% | 0.0 |
| KJV-NKJV | Smallest rANS | rans-huff | 2,160.0 | 1276.05 | -0.47% | -4.8 |
| KJV-NKJV | Fastest rANS | rans-flat-global | 2,307.6 | 1255.76 | 1.13% | 142.8 |
| KJV-NKJV | Smallest tANS hybrid | tans9-64 | 2,254.2 | 1253.22 | 1.33% | 89.4 |
| KJV-NKJV | Fastest tANS hybrid | tansp7-256 | 2,451.6 | 1245.04 | 1.97% | 286.8 |
| ESV-NASB | Fast Huffman | huffman-fast | 2,192.0 | 1165.26 | 0.00% | 0.0 |
| ESV-NASB | Smallest rANS | rans-huff8 | 2,193.5 | 1167.14 | -0.16% | 1.6 |
| ESV-NASB | Fastest rANS | rans-flat-global | 2,338.9 | 1145.76 | 1.67% | 146.9 |
| ESV-NASB | Smallest tANS hybrid | tansp5-64 | 2,272.5 | 1146.08 | 1.65% | 80.6 |
| ESV-NASB | Fastest tANS hybrid | tansp7-256 | 2,485.9 | 1139.05 | 2.25% | 293.9 |

### KJV-NKJV full matrix

| Variant | Complete KiB | All entropy model KiB | Lookup subset KiB | Payload KiB | Psalm 119 ms | Faster vs fast Huffman |
|---|---|---|---|---|---|---|
| huffman | 2,162.0 | 70.9 | 3.0 | 465.6 | 1300.19 | -2.37% |
| huffman-fast | 2,164.8 | 73.7 | 5.8 | 465.6 | 1270.12 | 0.00% |
| rans-cdf | 2,174.0 | 99.3 | 0.0 | 449.2 | 1306.42 | -2.86% |
| rans-bucket4 | 2,179.6 | 104.9 | 5.3 | 449.2 | 1273.70 | -0.28% |
| rans-bucket8 | 2,247.7 | 172.9 | 73.3 | 449.2 | 1262.17 | 0.63% |
| rans-flat-global | 2,307.6 | 232.8 | 133.3 | 449.2 | 1255.76 | 1.13% |
| rans-mixed12 | 2,174.2 | 99.2 | 0.0 | 449.4 | 1314.65 | -3.51% |
| rans-huff | 2,160.0 | 79.8 | 6.3 | 454.6 | 1276.05 | -0.47% |
| rans-adaptive8 | 2,175.5 | 98.6 | 0.0 | 451.4 | 1312.83 | -3.36% |
| rans-huff8 | 2,161.2 | 79.1 | 6.3 | 456.5 | 1281.48 | -0.89% |
| tans5-64 | 2,264.8 | 158.7 | 65.8 | 480.5 | 1255.11 | 1.18% |
| tans7-64 | 2,268.6 | 165.1 | 67.9 | 477.9 | 1250.35 | 1.56% |
| tans9-64 | 2,254.2 | 166.4 | 68.0 | 462.3 | 1253.22 | 1.33% |
| tans7-256 | 2,453.8 | 350.4 | 257.4 | 477.8 | 1246.33 | 1.87% |
| tansp5-64 | 2,261.1 | 155.1 | 64.3 | 480.4 | 1254.51 | 1.23% |
| tansp7-64 | 2,267.6 | 164.1 | 67.7 | 477.9 | 1248.40 | 1.71% |
| tansp9-64 | 2,254.3 | 166.5 | 68.8 | 462.3 | 1252.21 | 1.41% |
| tansp7-256 | 2,451.6 | 348.3 | 257.0 | 477.8 | 1245.04 | 1.97% |

### ESV-NASB full matrix

| Variant | Complete KiB | All entropy model KiB | Lookup subset KiB | Payload KiB | Psalm 119 ms | Faster vs fast Huffman |
|---|---|---|---|---|---|---|
| huffman | 2,188.7 | 71.4 | 4.0 | 414.9 | 1185.65 | -1.75% |
| huffman-fast | 2,192.0 | 74.7 | 7.2 | 414.9 | 1165.26 | 0.00% |
| rans-cdf | 2,205.9 | 98.0 | 0.0 | 405.6 | 1190.90 | -2.20% |
| rans-bucket4 | 2,210.9 | 103.0 | 4.8 | 405.6 | 1165.88 | -0.05% |
| rans-bucket8 | 2,273.0 | 165.0 | 66.8 | 405.6 | 1153.67 | 0.99% |
| rans-flat-global | 2,338.9 | 231.0 | 132.7 | 405.6 | 1145.76 | 1.67% |
| rans-mixed12 | 2,206.2 | 98.0 | 0.0 | 405.9 | 1197.62 | -2.78% |
| rans-huff | 2,193.6 | 79.6 | 6.7 | 411.7 | 1163.59 | 0.14% |
| rans-adaptive8 | 2,206.5 | 97.3 | 0.0 | 406.9 | 1196.13 | -2.65% |
| rans-huff8 | 2,193.5 | 78.9 | 6.7 | 412.3 | 1167.14 | -0.16% |
| tans5-64 | 2,279.6 | 156.9 | 65.4 | 420.4 | 1146.49 | 1.61% |
| tans7-64 | 2,302.4 | 163.3 | 67.5 | 436.8 | 1144.63 | 1.77% |
| tans9-64 | 2,285.5 | 164.4 | 67.4 | 418.8 | 1148.78 | 1.41% |
| tans7-256 | 2,488.0 | 348.9 | 257.1 | 436.8 | 1140.29 | 2.14% |
| tansp5-64 | 2,272.5 | 149.8 | 59.8 | 420.4 | 1146.08 | 1.65% |
| tansp7-64 | 2,301.3 | 162.1 | 67.1 | 436.8 | 1142.55 | 1.95% |
| tansp9-64 | 2,285.9 | 164.8 | 68.2 | 418.8 | 1148.29 | 1.46% |
| tansp7-256 | 2,485.9 | 346.7 | 256.8 | 436.8 | 1139.05 | 2.25% |

### Chapter and pipeline comparison

| Pair | Variant | Sample | Source-ready bytes ms | Base plus target bytes ms | Source-ready IDs ms |
|---|---|---|---|---|---|
| KJV-NKJV | huffman-fast | Genesis1 | 242.14 | 298.34 | 198.41 |
| KJV-NKJV | huffman-fast | Psalm119 | 1065.05 | 1270.12 | 909.30 |
| KJV-NKJV | huffman-fast | John3 | 244.84 | 300.47 | 198.88 |
| KJV-NKJV | huffman-fast | Psalm117 | 17.25 | 19.83 | 14.73 |
| KJV-NKJV | rans-huff | Genesis1 | 242.93 | 299.13 | 199.19 |
| KJV-NKJV | rans-huff | Psalm119 | 1070.98 | 1276.05 | 915.23 |
| KJV-NKJV | rans-huff | John3 | 245.95 | 301.57 | 199.99 |
| KJV-NKJV | rans-huff | Psalm117 | 17.38 | 19.96 | 14.86 |
| KJV-NKJV | rans-flat-global | Genesis1 | 238.78 | 294.98 | 195.05 |
| KJV-NKJV | rans-flat-global | Psalm119 | 1050.69 | 1255.76 | 894.94 |
| KJV-NKJV | rans-flat-global | John3 | 239.62 | 295.24 | 193.65 |
| KJV-NKJV | rans-flat-global | Psalm117 | 16.70 | 19.28 | 14.18 |
| KJV-NKJV | tans9-64 | Genesis1 | 237.60 | 293.80 | 193.87 |
| KJV-NKJV | tans9-64 | Psalm119 | 1048.15 | 1253.22 | 892.40 |
| KJV-NKJV | tans9-64 | John3 | 240.19 | 295.82 | 194.23 |
| KJV-NKJV | tans9-64 | Psalm117 | 16.97 | 19.55 | 14.45 |
| KJV-NKJV | tansp7-256 | Genesis1 | 236.13 | 292.33 | 192.40 |
| KJV-NKJV | tansp7-256 | Psalm119 | 1039.97 | 1245.04 | 884.22 |
| KJV-NKJV | tansp7-256 | John3 | 237.72 | 293.34 | 191.76 |
| KJV-NKJV | tansp7-256 | Psalm117 | 16.71 | 19.29 | 14.19 |
| ESV-NASB | huffman-fast | Genesis1 | 193.05 | 251.31 | 149.19 |
| ESV-NASB | huffman-fast | Psalm119 | 955.84 | 1165.26 | 764.37 |
| ESV-NASB | huffman-fast | John3 | 210.82 | 269.67 | 167.93 |
| ESV-NASB | huffman-fast | Psalm117 | 12.31 | 15.67 | 9.90 |
| ESV-NASB | rans-huff8 | Genesis1 | 192.48 | 250.74 | 148.61 |
| ESV-NASB | rans-huff8 | Psalm119 | 957.72 | 1167.14 | 766.25 |
| ESV-NASB | rans-huff8 | John3 | 210.77 | 269.61 | 167.87 |
| ESV-NASB | rans-huff8 | Psalm117 | 12.34 | 15.70 | 9.92 |
| ESV-NASB | rans-flat-global | Genesis1 | 188.99 | 247.25 | 145.12 |
| ESV-NASB | rans-flat-global | Psalm119 | 936.34 | 1145.76 | 744.87 |
| ESV-NASB | rans-flat-global | John3 | 206.76 | 265.60 | 163.87 |
| ESV-NASB | rans-flat-global | Psalm117 | 11.96 | 15.32 | 9.54 |
| ESV-NASB | tansp5-64 | Genesis1 | 189.43 | 247.69 | 145.57 |
| ESV-NASB | tansp5-64 | Psalm119 | 936.66 | 1146.08 | 745.20 |
| ESV-NASB | tansp5-64 | John3 | 208.42 | 267.26 | 165.52 |
| ESV-NASB | tansp5-64 | Psalm117 | 12.17 | 15.53 | 9.76 |
| ESV-NASB | tansp7-256 | Genesis1 | 187.59 | 245.85 | 143.73 |
| ESV-NASB | tansp7-256 | Psalm119 | 929.63 | 1139.05 | 738.17 |
| ESV-NASB | tansp7-256 | John3 | 206.66 | 265.50 | 163.77 |
| ESV-NASB | tansp7-256 | Psalm117 | 12.11 | 15.47 | 9.69 |

### Body-only data diagnostic

| Pair | Family | Smallest data variant | Complete KiB | Model KiB | Lookup subset KiB |
|---|---|---|---|---|---|
| KJV-NKJV | Huffman | huffman | 2,071.8 | 64.9 | 2.0 |
| KJV-NKJV | rANS / Huffman hybrid | rans-huff8 | 2,039.7 | 70.7 | 4.6 |
| KJV-NKJV | tANS hybrid | tansp5-64 | 2,128.7 | 131.6 | 48.9 |
| ESV-NASB | Huffman | huffman | 2,057.1 | 67.3 | 3.0 |
| ESV-NASB | rANS / Huffman hybrid | rans-huff8 | 2,063.5 | 75.9 | 6.6 |
| ESV-NASB | tANS hybrid | tans9-64 | 2,151.8 | 158.2 | 67.4 |

Frozen final decoder: **4,078 bytes** of binary, **4078 text bytes**, supporting all tested coders. Diagnostic BSS is 65596 bytes, including the 65,536-byte output capture. Maximum observed stack high-water is **532 bytes**, including the decoder state; it is not additive to the state struct size. The final cohort passes **1,296 native cases**, with maximum three-repeat spread **0.000000 ms**.
