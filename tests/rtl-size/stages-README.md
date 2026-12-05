> Historical Python-pipeline measurements; source preserved at `9739504`.

# Four sequential GCC12 RTL extensions

Each row is measured on top of the preceding stage, starting from the fixed-archive-order RTL-on baseline. All stages relink the same 851 canonical GCC 12.2.0 objects, at the same original paths, with identical full-search controls. Negative deltas are savings. GOT is included in RAM. Totals combine alternative variants/translations, not one installation.

| Stage | Incremental ΔROM | ΔRAM | ΔGOT | Cumulative ΔROM | ΔRAM | ΔGOT |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct-call/tail-call flow | -704 | 32 | 32 | -704 | 32 | 32 |
| Verified switch/jump-table CFGs | -150 | 0 | 0 | -854 | 32 | 32 |
| Verified multi-instruction groups | -556 | 16 | 16 | -1410 | 48 | 48 |
| Bounded symbolic addresses | 0 | 0 | 0 | -1410 | 48 | 48 |

All 33 images: **-1410 ROM / +48 RAM / +48 GOT** versus the previous RTL-on baseline. The 28 default builds: **-1088 ROM / +48 RAM / +48 GOT**.

Against the frozen previous RTL-off results, the final profiles total **-2468 ROM / -112 RAM / -112 GOT**. This is a derived comparison; the RTL-off suite was not rerun for these extensions.

## Per-image increments

| Image | Stage 1 ROM / RAM | Stage 2 ROM / RAM | Stage 3 ROM / RAM | Stage 4 ROM / RAM | Total ROM / RAM |
| --- | ---: | ---: | ---: | ---: | ---: |
| BetaWriter a000 | -18 / +0 | +0 / +0 | -24 / +0 | +0 / +0 | -42 / +0 |
| BetaWriter private | -18 / +0 | +0 / +0 | -24 / +0 | +0 / +0 | -42 / +0 |
| BibleWise KJV | -22 / +0 | -30 / +0 | -58 / +0 | +0 / +0 | -110 / +0 |
| BibleWise-NASB | -22 / +0 | -30 / +0 | -58 / +0 | +0 / +0 | -110 / +0 |
| BibleWise-NKJV | -22 / +0 | -30 / +0 | -58 / +0 | +0 / +0 | -110 / +0 |
| CoWriterBetaWise | -16 / +0 | -6 / +0 | -46 / +0 | +0 / +0 | -68 / +0 |
| DebugTool | -16 / +0 | +0 / +0 | -2 / +0 | +0 / +0 | -18 / +0 |
| FileManager | -16 / +0 | +0 / +0 | -2 / +0 | +0 / +0 | -18 / +0 |
| HelloWorld | -8 / +0 | +0 / +0 | -2 / +0 | +0 / +0 | -10 / +0 |
| MicroPython basic | -144 / -12 | -36 / -36 | -52 / -12 | +0 / +0 | -232 / -60 |
| MicroPython core | -72 / +68 | -140 / -12 | +204 / +64 | +0 / +0 | -8 / +120 |
| MicroPython extra | -96 / +4 | -12 / -36 | -100 / +8 | +0 / +0 | -208 / -24 |
| MicroPython minimal | -192 / -28 | +112 / +64 | -104 / -24 | +0 / +0 | -184 / +12 |
| UCBLogo | -42 / +0 | +22 / +20 | -230 / -20 | +0 / +0 | -250 / +0 |
| BetaWiseBook-Large | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseBook-Medium | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseBook-Small | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseBook-Tiny | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseMono-Large | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseMono-Medium | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseMono-Small | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseMono-Tiny | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseSans-Large | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseSans-Medium | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseSans-Small | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseSans-Tiny | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseSerif-Large | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseSerif-Medium | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseSerif-Small | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseSerif-Tiny | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseTerminal-Medium | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseTerminal-Small | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |
| BetaWiseTerminal-Tiny | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 | +0 / +0 |

## Implementation and limits

- Stage 1 tracks a GOT target through up to 16 straight-line instructions and address-register copies. It can use A0–A4/A6 when final RTL proves every removed target alias dead and absent from call arguments. Gaps remain in their original order. Actual call-field markers and per-site byte savings feed layout/island checks. All original sequences remain available for GOT fallback.
- Stage 2 accepts only reviewed `addr_diff_vec:HI`/`addr_vec:SI` table dispatches. Every RTL entry, including duplicates, must match the emitted `.word`/`.long` table in order and remain in the same function. Unknown computed gotos and abnormal/asm functions stay rejected. It recovers 67 previously rejected function instances in this corpus.
- Stage 3 validates the physical GP effects and flag boundaries of an instruction group. Liveness runs backward through the actual group; no inner instruction inherits the final RTL node’s dead-after state. Unknown groups remain unqualified. New group facts are additive to all old facts in the cached cross-version probes.
- Stage 4 supports full-width address/data copies, bounded constant arithmetic in address registers, memory folds, address transfers/pushes, and GOT address sums separated from pushes by X-preserving argument setup. Data-register NZVC writes may disappear only when unobserved and overwritten equivalently. General X-changing arithmetic, spills, control-flow merges and unbounded def-use chains remain unsupported. Correct ordinary/GOT fallback is retained when folding or an addressing mode is unavailable.
- Stage 4 produced no additional qualifying sites in this GCC12 applet/font corpus. Both the initial An-only trial and the full-copy trial are retained as `stage4-symbolic-results.json` and `stage4-symbolic-full-results.json`. Hand-authored positive cases exercise the implemented forms under QEMU, including carry/overflow and folding-disabled fallback.
- Image sizes are not monotonic even though each local rewrite has a non-growing cost check. The fixed-budget layout search makes different choices as opportunities change; GOT usage can increase. All regressions above are retained. Further layout scoring/selection work is separate from these measurements.

## Validation and reproduction

- All 95 Python tool tests and 12 independent RTL semantic tests pass. New QEMU cases cover target copies/argument setup, partial writes, symbolic offsets, address pushes, X/carry/overflow, all 32 input CCR states, PC/A5 placement and disabled-fold fallback.
- Each of the four reported stages passed 54 fresh local Neo assertions: MicroPython-extra terminal 11 and interrupts 9; Logo text 14 and graphics 20. Raw LCD RAM, decoded text, cursor/firmware observations and independent bitmap assertions are retained. No model/vision oracle was used.
- The final cached GCC13–16 replay passed 208 original/assembly/RTL/full executable images and 648,960 differential rows across both optimization profiles and both placements, with independent result/argument/stack/register/flag assertions. This tests reader/rewriter compatibility; production GCC eligibility remains 12.x. The compiler-driver gate is byte-identical to the baseline.
- A final safety review rejects mismatched conditional/unconditional branch groups, malformed label/table patterns, and aliases still read by other operands. Reanalysis reproduced all 529 measured records exactly, and all 156 capture hint dictionaries exactly match the executable replay’s qualified expectations.
- Reconstructing all 529 records’ original instructions matches the baseline exactly for every stage. Original canonical-object and frozen source hashes are checked before/after each run. Tables use fresh final linked sizes; no frontend compiler, applet, font, API, optimization search budget or Neo oracle was changed.
- Durable, hash-verified copies of each complete stage are in `build/stages-evidence/<stage>.tar.gz` with per-file manifests. Original working artifacts are under `/tmp/alphasmart-rtl-stages/<stage>/`. Stage 1’s temporary directory disappeared; it was reconstructed from the next frozen tools snapshot plus the original RTL reader. All 33 packaged image hashes reproduce the saved original stage-1 run exactly, and all 54 native assertions were rerun. Earlier QEMU configuration trees may be losslessly archived in `qemu-corpus/configurations.tar.gz`, with every file SHA-256 verified against `archive-manifest.json`; summary/expectation files remain unpacked. These are disposable artifacts, not saved device sessions.
- Reproduce stage measurements with `PYTHONHASHSEED=0 python3 tests/rtl-size/stages.py STAGE --previous PREVIOUS_STAGE` (omit `--previous` for stage 1), then `python3 tests/rtl-size/accept_stage.py STAGE`. Frozen tool snapshots prevent later edits from changing an in-flight stage. Use a fresh stage name to measure new code.
- Original frontend exclusions remain unchanged: EhBASIC, ESV, NIV and CSB. This relink experiment does not retry those frontend failures.
- Machine-readable evidence: [stages-results.json](https://github.com/betawise/betawise/blob/9739504/tests/rtl-size/stages-results.json), [stages-sizes.csv](https://github.com/betawise/betawise/blob/9739504/tests/rtl-size/stages-sizes.csv), and the individual `stage*-results.json` files. The original [fixed-order baseline](README.md) remains intact.
