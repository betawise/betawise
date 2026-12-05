# Actual applet: Huffman decoder optimization levels

Retention update (2026-11-30): generated builds, caches and raw test diagnostics were retired after validation. Reports, compact results/provenance and reproduction sources remain; see the [cleanup and unchanged-production decision](../cleanup-20261130.md). Generated paths below identify the original runs or outputs a rerun creates.
Only one study-level `results.json` is retained; repeat records and full build/validation diagnostics are generated under ignored `build/`.

Fresh decoder-only `-O1`, `-O3` and `-Oz` follow-up, 2026-11-30, against the unchanged `-Os`/`-O2` baseline. **`-O2` remains the best choice here.** `-O3` is slower while saving only 56 bytes relative to `-O2`; `-O1` gives a smaller speed improvement while saving only 42 bytes. `-Oz` produces byte-identical applets to `-Os` with this GCC 12.2.0 toolchain.

Every other application translation unit remains at `-Os`. These are actual packaged `BibleWise.OS3KApp` lengths, including the Full search index, resources, SDK code, initialization data and relocation/header costs. Optional font applets are separate and identical between runs.

| Decoder flags | Release bytes | Growth vs current | Genesis 1 load | Psalm 119 load | John 3 load | Psalm 117 load |
|---|---:|---:|---:|---:|---:|---:|
| `-Os` | 1,306,972 | +0 | 481.5 ms | 1523.2 ms | 483.9 ms | 90.1 ms |
| `-O1` | 1,307,728 | +756 | 471.1 ms | 1482.2 ms | 473.4 ms | 89.6 ms |
| `-O2` | 1,307,770 | +798 | 447.4 ms | 1395.5 ms | 450.3 ms | 88.5 ms |
| `-O3` | 1,307,714 | +742 | 458.1 ms | 1428.8 ms | 460.6 ms | 89.0 ms |
| `-Oz` | 1,306,972 | +0 | 481.5 ms | 1523.2 ms | 483.9 ms | 90.1 ms |

`-O2` adds **798 bytes (0.061%)** and reduces complete chapter-load time by 7.1% for Genesis 1, 8.4% for Psalm 119 and 6.9% for John 3. Compared with `-O2`, `-O3` takes 33.2 ms longer for Psalm 119 (2.4% more load time); `-O1` takes 86.6 ms longer (6.2% more). Static initialized RAM and BSS remain **22 + 354 = 376 bytes** for every release build.

`-Os` is not simply `-O1`. It enables many `-O2` optimizations while favoring size and disabling transformations judged likely to grow code. The installed compiler’s `-Q --help=optimizers` output confirms, for example, that caller saves, cross-jumping, small-function inlining and sibling-call optimization are enabled at `-Os` but disabled at `-O1`. The effective flags and compiler option dumps were captured in `build/`; compiler identity and source hashes remain in `results.json`. More aggressive optimization is not guaranteed to produce faster code on this CPU.

## Neo chapter-load measurements

Book Small, 13 px, verse numbers enabled, ordinary reference navigation to the start of each chapter. Three measured reloads of each chapter; each load follows a different chapter, so none is a same-chapter seek or cached display. Values are medians of emulated instruction time. The `-Os` and `-O2` timing runs are retained from the initial comparison after verifying that the application sources, emulator and acceptance harness are unchanged. `-O1` and `-O3` are fresh native runs. Since both release and test packages from `-Oz` are byte-identical to `-Os`, its times are explicitly aliases of the `-Os` measurements; no redundant emulator run is claimed.

| Chapter | Decode + format `-Os` | `-O1` | `-O2` | `-O3` | `-Oz` (identical to `-Os`) |
|---|---:|---:|---:|---:|---:|
| Genesis1 | 337.7 ms | 327.3 ms | 303.6 ms | 314.3 ms | 337.7 ms |
| Psalm119 | 1206.4 ms | 1165.4 ms | 1078.8 ms | 1112.0 ms | 1206.4 ms |
| John3 | 337.2 ms | 326.7 ms | 303.6 ms | 313.8 ms | 337.2 ms |
| Psalm117 | 18.0 ms | 17.5 ms | 16.4 ms | 16.9 ms | 18.0 ms |

“Decode + format” includes actual `BibleFormatChapter`, native style/verse records, dictionary and phrase decoding, aligned-line buffering and writing the chapter to its native file. Complete chapter load additionally includes deleting/creating/opening that file, editor/font setup, the busy indication, native layout, drawing and cursor setup. It starts at the existing OpenChapter phase-1 probe and ends at the first observation-entry phase 712 after phase 6, when positioning/drawing has completed. It excludes typing the reference, the caller's subsequent location notice and idle settling/capture time. Decode + format uses phase 3 → 2. The first cold-start Genesis checkpoint is validated but excluded from the timing table because its initial font/setup path differs from a chapter reload.

Only `Decoder.o` differs between optimization variants: `BibleWise.o`, `Search.o`, `Formatting.o` and `Resources.o` are byte-identical. Release and test images show the same ROM delta for each optimization setting. Compiler settings include the real `-msep-data` SDK/PIC path, compiler fixups, package solver and final SmartApplet linker; the selected optimization flag follows the existing `-Os` flag only on the decoder recipe. Source code, Huffman model, index and all Bible resources are unchanged.

The measured applets use the existing `BIBLEWISE_TEST=1` observability hooks; production release packages provide the ROM figures. The test hooks record RAM state and phases and do not substitute a decoder, formatter, text editor or chapter-loading implementation. They add the same diagnostic code to each timed build. This is an applet load-path comparison, not an assertion of exact uninstrumented wall time on physical hardware.

The unchanged [BibleWise acceptance harness](../../../tests/mame/asneo/BibleWiseHarness.lua) runs original Neo 3.15 firmware under Neo/MAME with disposable Flash/RAM. **52 checkpoints passed across four distinct applet variants** source-based native text/style checks, independent exact glyph/pixel comparisons, native editor/cursor and LCD-controller checks. Each cursor-free capture uses three stable RAM samples and the normal cursor-hide/restore protocol. Every corresponding chapter file is also byte-identical between variants. No image/model oracle is used. Timings, raw chapter/editor/probe records, LCD RAM, hashes, expected pixels, comparisons and manifests were captured under ignored `build/neo-Os`, `build/neo-O1`, `build/neo-O2` and `build/neo-O3`, then retired after validation. Compact checks, timings and hashes remain in the result/provenance files.

## Reproduce and artifacts

[results.json](results.json) contains timing aggregates, release/test ROM sizes and hashes, source/compiler identities and validation counts. Repeated case records and duplicate per-object ledgers are regenerated under ignored `build/`. Generated release images are `build/release-/<level>/BibleWise.OS3KApp`, for `Os`, `O1`, `O2`, `O3` and `Oz`.

From the workspace root:

```sh
python3 betawise/research/bible-reader/decoder-o2/build.py
python3 betawise/research/bible-reader/decoder-o2/run.py --opt Os
python3 betawise/research/bible-reader/decoder-o2/run.py --opt O1
python3 betawise/research/bible-reader/decoder-o2/run.py --opt O2
python3 betawise/research/bible-reader/decoder-o2/run.py --opt O3
python3 betawise/research/bible-reader/decoder-o2/summarize.py
```

Run directories must not exist when starting a new timing run. The runner supplies an isolated view of the built applet to the existing acceptance script and replaces its default reader cases with these chapter references. It does not rebuild via that script or change production build outputs. The builder copies unchanged baseline objects into the comparison link to eliminate temporary compiler-label metadata differences, and asserts their complete object hashes match. Reruns recreate dry-run compiler commands and full link/package logs under ignored `build/`.

The opt-in [make fragment](decoder-o2.mk), included after the normal Makefile, applies the module-specific compiler flag (`DECODER_OPT`, default `-O2`). Use `build.py --opts O1 O3` to build only selected variants. The `-Oz` timing alias is guarded by complete release/test image byte comparisons in `summarize.py`. The production Makefile and its default remain unchanged by this experiment.
