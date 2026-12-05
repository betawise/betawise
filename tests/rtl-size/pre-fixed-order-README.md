> Historical Python-pipeline measurements; source preserved at `9739504`.

# Controlled GCC 12 RTL on/off size comparison

Follow-up: [checked island link investigation and selective repair](island-repair/README.md)
explains the merged-string failures and reports focused MicroPython improvements.
The measurements below remain the original frozen comparison, before that repair.

All measurements use the same frozen working-tree sources, GCC **12.2.0 (Debian 12.2.0-13)**, canonical objects, CPU/ABI flags, and optimizer settings. Only `OS3K_RTL_HINTS=0/1` changes. This measures the current pipeline; it is not a v0.3 release comparison.

Across **33 built images**, RTL-on changes ROM by **−698 bytes**, RAM by **+204 bytes**, and GOT by **+204 bytes**. Across the **28 default published builds**, the changes are **−390 ROM / +204 RAM / +204 GOT**. Totals combine alternative MicroPython levels, translations, fonts and development fixtures; they are not a single-device installation footprint. GOT is already included in RAM, so do not add those two deltas.

RTL enables actual instruction-size improvements, but the current full layout/call-island policy can lose more than it gains in individual images. The results below preserve those regressions. No production optimizer implementation or version eligibility gate was changed.

## Exact controls

- The snapshot contains the current uncommitted source changes as well as committed inputs. `source-manifest.json` records every frozen input and the captured version header.
- Both clean builds use the **same absolute source/build path**. The version generator output, MicroPython version/date environment, locale, toolchain prefix, Python hash seed and all optimizer settings are fixed.
- The complete set of **851 original object files is byte-identical**, including compiler-runtime, generated-resource and font objects. Every generated header also matches. Thus the GCC dump options used when RTL is on do not change the compiled program input to the adapter.
- Normal policy is `OS3K_OPTIMIZE=full`, with the same fixed PCG64 stream and 66,000-proposal section search. Original GOT objects remain canonical; final per-link transformations use the corresponding saved metadata.
- Both snapshots are hash-verified before/after building. Accepted links retain normal displacement, relocation, provider and packaging checks.
- The staged Logo git metadata and SDK version output are frozen for reproducibility. These substitutions are identical in both runs; no applet implementation is patched.

## Final image sizes

Deltas are **RTL-on minus RTL-off**; negative numbers are savings. ROM is `__os3k_rom_size`, RAM is `__os3k_ram_size` including unchanged heap reservations, and GOT is `__os3k_got_size`. Full machine-readable rows are in [sizes.csv](https://github.com/betawise/betawise/blob/9739504/tests/rtl-size/sizes.csv) and [results.json](https://github.com/betawise/betawise/blob/9739504/tests/rtl-size/results.json).

| Image | ROM off | ROM on | ΔROM | RAM off | RAM on | ΔRAM | GOT off | GOT on | ΔGOT |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BetaWriter a000 | 9984 | 9944 | -40 | 3180 | 3180 | 0 | 0 | 0 | 0 |
| BetaWriter private | 9984 | 9944 | -40 | 3180 | 3180 | 0 | 0 | 0 | 0 |
| BibleWise KJV | 1307092 | 1306978 | -114 | 376 | 376 | 0 | 16 | 16 | 0 |
| BibleWise NASB | 1449496 | 1449382 | -114 | 376 | 376 | 0 | 16 | 16 | 0 |
| BibleWise NKJV | 1437620 | 1437506 | -114 | 376 | 376 | 0 | 16 | 16 | 0 |
| CoWriterBetaWise | 25904 | 25888 | -16 | 732 | 732 | 0 | 0 | 0 | 0 |
| DebugTool | 7554 | 7524 | -30 | 484 | 484 | 0 | 16 | 16 | 0 |
| FileManager | 4734 | 4734 | 0 | 632 | 632 | 0 | 0 | 0 | 0 |
| HelloWorld | 1444 | 1444 | 0 | 72 | 72 | 0 | 0 | 0 | 0 |
| MicroPython basic | 160544 | 160540 | -4 | 26376 | 26376 | 0 | 352 | 352 | 0 |
| MicroPython core | 157992 | 158196 | 204 | 26340 | 26608 | 268 | 384 | 652 | 268 |
| MicroPython extra | 214208 | 214228 | 20 | 80668 | 80696 | 28 | 1024 | 1052 | 28 |
| MicroPython minimal | 114212 | 114088 | -124 | 23052 | 22960 | -92 | 216 | 124 | -92 |
| UCBLogo | 71072 | 70746 | -326 | 79008 | 79008 | 0 | 0 | 0 | 0 |
| BetaWiseBook-Large | 38734 | 38734 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseBook-Medium | 21786 | 21786 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseBook-Small | 19876 | 19876 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseBook-Tiny | 17784 | 17784 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseMono-Large | 43690 | 43690 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseMono-Medium | 24780 | 24780 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseMono-Small | 17744 | 17744 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseMono-Tiny | 16032 | 16032 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseSans-Large | 38432 | 38432 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseSans-Medium | 22584 | 22584 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseSans-Small | 19292 | 19292 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseSans-Tiny | 17130 | 17130 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseSerif-Large | 36188 | 36188 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseSerif-Medium | 21296 | 21296 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseSerif-Small | 18556 | 18556 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseSerif-Tiny | 16552 | 16552 | 0 | 80 | 80 | 0 | 0 | 0 | 0 |
| BetaWiseTerminal-Medium | 1826 | 1826 | 0 | 16 | 16 | 0 | 0 | 0 | 0 |
| BetaWiseTerminal-Small | 1568 | 1568 | 0 | 16 | 16 | 0 | 0 | 0 | 0 |
| BetaWiseTerminal-Tiny | 1312 | 1312 | 0 | 16 | 16 | 0 | 0 | 0 | 0 |

**All 19 font binaries are byte-identical**, not merely equal-sized. The font C entries use `-mpcrel` without `-msep-data`, so they bypass PIC RTL capture. HelloWorld and FileManager have equal sizes, but their bytes change through additional equal-size scratch substitutions.

## Optimizations attributable to RTL

Final linked labels and per-site proofs establish:

- **449 additional live operand folds**, eliminating address materialization before a supported direct PC-relative/A5-relative operation. The reported instruction-size reduction attributable to additional live folds is **1,034 bytes** before global layout effects.
- **16 additional address-arithmetic/push folds**, removing another **32 instruction bytes** before global layout effects.
- **471 newly optimized scratch-transfer sites** that were not scratch-optimized in the off image. These replace `PEA`/stack-pop traffic with `LEA`/register traffic at equal code size.
- The on images contain **668 RTL-proved scratch substitutions** in total. **197 were already optimized in the off images** through another assembly proof/register choice, so 668 must not be described as 668 newly optimized sites. The total stack-pair replacement count rises by **486**, including changes in assembly-proved opportunities after rewriting.
- **Zero additional A5-cleaned functions**. No new RTL condition-code or call-conversion rule is enabled.

Counts are totals across the alternative build suite, not execution frequencies. They do not establish a whole-app speedup. `sites.json` retains object/function/target/label/proof provenance; `examples.json` decodes raw before/after bytes without confusing internal relocation labels with instruction boundaries.

A concrete 2-byte saving in DebugTool `UninstallBusErrorHandler` is:

```asm
; RTL off: 8 bytes
lea    26(a5),a0
move.l (a0),8.w
; RTL on: 6 bytes
move.l 26(a5),8.w
```

RTL proves A0 dead after the use; the opcode/operand and relocation checks still come from the normal assembly/link path. Register substitutions preserve physical flags; the experiment does not replace physical flag proofs with RTL cc0 semantics.

## Why some complete images grow

MicroPython-core grows **204 ROM / 268 GOT/RAM bytes** under the normal policy even though it gains 15 live RTL operand folds. Its off build accepts **117 islands covering 206 calls**. Its on build plans islands, but the checked island link fails; the adapter safely retries without islands, retaining GOT references. Both final links are accepted and preserve symbol providers. The current report records `PIC_retry=true`, rather than silently accepting an out-of-range image.

The fixed policy/seed does not mean the same heuristic result: smaller instruction sequences change section positions, scores, pool choices and eligibility. GOT data also occupies ROM, so retaining more GOT entries can outweigh local code savings. The raw reports retain direct/fallback counts, island histories and final sizes.

### Section-order control

`pinned.py` relinks the same canonical objects and saved metadata with the **off build's complete section order held identically for both modes**. All **14 pinned off images reproduce the normal off binaries byte for byte**, and actual section-order lists are asserted equal. This controls section search without changing the optimizer implementation.

| Applet/variant | Pinned ΔROM | Pinned ΔRAM | Pinned ΔGOT |
| --- | ---: | ---: | ---: |
| BetaWriter a000 | -40 | 0 | 0 |
| BetaWriter private | -40 | 0 | 0 |
| BibleWise KJV | -114 | 0 | 0 |
| BibleWise NASB | -114 | 0 | 0 |
| BibleWise NKJV | -114 | 0 | 0 |
| CoWriterBetaWise | -16 | 0 | 0 |
| DebugTool | -30 | 0 | 0 |
| FileManager | 0 | 0 | 0 |
| HelloWorld | 0 | 0 | 0 |
| MicroPython basic | 256 | 296 | 296 |
| MicroPython core | -64 | -12 | -12 |
| MicroPython extra | -40 | 0 | 0 |
| MicroPython minimal | -28 | -8 | -8 |
| UCBLogo | -318 | 0 | 0 |

Fixing section order removes the ordinary core regression (**−64 ROM / −12 GOT/RAM**) but does not freeze call-island decisions. Pinned basic instead loses its accepted off island plan and grows **256 ROM / 296 GOT/RAM**. Thus section order alone is not a sufficient control for the island discontinuity. Across pinned applets, the deltas are **−662 ROM / +276 RAM/GOT**; unchanged fonts contribute zero.

A passive subprocess trace of pinned basic captures the actual rejection:

```text
objnamedtuple.c:(.text.namedtuple_print+0x18): relocation truncated to fit:
R_68K_PC16 against `.rodata.singleton_print.str1.1'
```

The on plan adds islands and the checked final link rejects this existing data reference. The adapter then discards the island plan and uses the checked PIC fallback. This is a layout/island quality issue exposed by different instruction sizes, not evidence that the accepted RTL register facts are invalid. This experiment does not fix that separate planner issue. `pinned-results.json` and `pinned-trace-results.json` preserve both the controlled sizes and the captured linker diagnostic.

## Build exclusions

All regular applets and fonts build in both modes. Additional build coverage includes opt-in FileManager, both private/A000 BetaWriter fixtures, and all BibleWise translations that the current data pipeline can generate. Four attempted targets fail identically in both modes:

- **EhBASIC:** disabled assembly applet; existing `R_68K_16` relocation overflows against `.bss`.
- **BibleWise ESV, NIV and CSB:** existing source-format validation failure, `Inline controls changed the searchable source`, before GCC runs.

No size numbers are fabricated for these targets and their sources were not changed to make this measurement pass. Complete per-target commands/status/logs are in the off/on `run.json` files under `build/artifacts/`. Opt-in builds do not imply deployment or hardware qualification.

## Validation

In addition to exact source/header/object controls and checked packaging, both ordinary profiles passed the same representative native Neo cases:

| Case | Off assertions | On assertions |
| --- | ---: | ---: |
| MicroPython-extra terminal | 11 | 11 |
| MicroPython-extra Ctrl-C/tracebacks | 9 | 9 |
| Logo text | 14 | 14 |
| Logo graphics | 20 | 20 |

**108 total assertions.** Each run uses disposable flash/RAM, the canonical offline reader, exact text/bitmap expectations, normal firmware cursor hide/restore with observed returns, and three identical LCD RAM samples. No model/vision oracle is involved. Raw RAM, logs, manifests and assertion results remain under `build/accept-{off,on}-*`. Common oracle-input hashes and expected checks match across modes.

These are representative runtime checks, not exhaustive acceptance of every applet, font or input. The secondary pinned links have normal checked packaging and exact off-image reproduction, but their changed on images were not separately claimed as native acceptance passes.

## Reproduction and artifacts

```sh
# Fresh experiment only: freezes current inputs; refuses to overwrite a snapshot.
python3 tests/rtl-size/run.py stage
python3 tests/rtl-size/run.py off
python3 tests/rtl-size/run.py on
python3 tests/rtl-size/run.py compare
python3 tests/rtl-size/sites.py
python3 tests/rtl-size/examples.py
# Optional ordering diagnostic, using the exact same original objects:
PYTHONHASHSEED=0 python3 tests/rtl-size/pinned.py
PYTHONHASHSEED=0 python3 tests/rtl-size/pinned.py --only /basic/ --trace
```

The retained `build/` directory contains frozen sources, canonical objects, complete final ELF/images and call/order/package reports for both modes, compressed compiler records, all commands/logs and native artifacts. `summary.json`, `results.json`, `sizes.csv`, `sites.json`, `examples.json`, and the pinned reports are compact retained results. No production code was changed by this comparison.
