> Historical Python-pipeline measurements; source preserved at `9739504`.

# GCC 12 RTL savings with fixed archive ordering

The scripts, manifests and compact reports here are committed research inputs
and results. `build/` holds disposable compiler snapshots, records, binaries and
emulator evidence and is ignored. To regenerate a fresh comparison, run
`PYTHONHASHSEED=0 python3 tests/rtl-size/run.py all` before the relink/stage
commands below. This requires the normal applet prerequisites, including any
private translation inputs for those variants; missing inputs remain reported
exclusions. Later clustering/island reports are experimental follow-ups, not
additional production features of the RTL-extension commit.

This is the frozen baseline before the four optimization extensions. See the
[sequential implementation and current results](stages-README.md) for their
individual and cumulative deltas, validation, and per-applet regressions.


Current comparison: GCC **12.2.0 (Debian 12.2.0-13)**, all **33 previously buildable images**, normal full-search policy, and the fixed archive-order linker. Negative deltas are savings; GOT is included in RAM.

Across all 33 images: **-1058 ROM / -160 RAM / -160 GOT bytes**. Across the 28 default published builds: **-750 ROM / -160 RAM / -160 GOT bytes**. These totals combine alternative applet variants/translations and are not one installed-device footprint.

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
| MicroPython basic | 160616 | 160628 | 12 | 26420 | 26428 | 8 | 396 | 404 | 8 |
| MicroPython core | 157992 | 157900 | -92 | 26340 | 26296 | -44 | 384 | 340 | -44 |
| MicroPython extra | 213892 | 213832 | -60 | 80388 | 80356 | -32 | 744 | 712 | -32 |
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

## Controls and evidence

- This relinks the exact original 851 canonical GCC12 objects and saved per-mode metadata. Object hashes and the frozen source manifest are verified before and after; no applet is recompiled or changed.
- Both modes use an identical frozen tools snapshot, source/build paths, CPU/ABI flags, locale, hash seed, SDK version, and fixed full-search settings. Only `OS3K_RTL_HINTS` differs. Each mode performs its own normal section search; orders are not pinned across modes.
- Archive member selection/order is frozen from each discovery link for island links. Ordinary linker, displacement, hop, provider, fixup-count and RAM checks remain mandatory. RTL optimization eligibility is unchanged.
- All 19 fonts are byte-identical between modes.
- MicroPython-extra: 40 fresh local native terminal/interrupt assertions across both modes. Logo: 68 previous text/graphics assertions remain applicable because both new packaged images are byte-identical to their accepted predecessors. All screen validation uses the deterministic local oracle with preserved raw RAM/text/cursor evidence.
- The previous frontend exclusions remain excluded: EhBASIC (16-bit BSS relocation overflow), ESV/NIV/CSB (searchable-source validation). This relink does not retry those frontend builds.
- Machine-readable results: [fixed-order-results.json](https://github.com/betawise/betawise/blob/9739504/tests/rtl-size/fixed-order-results.json), [fixed-order-sizes.csv](https://github.com/betawise/betawise/blob/9739504/tests/rtl-size/fixed-order-sizes.csv), and [fixed-order-sites.json](https://github.com/betawise/betawise/blob/9739504/tests/rtl-size/fixed-order-sites.json). Frozen tools/manifest, images, ELF/map files, call/order reports and logs are in `build/fixed-order/`.
- Reproduce with `PYTHONHASHSEED=0 python3 tests/rtl-size/relink.py`, then `python3 tests/rtl-size/fixed_report.py`. Existing completed images are resumed from their completion records; use a fresh private output directory for a new tools snapshot.

## Additional transformations

RTL enables 449 live operand folds (1034 instruction bytes), 16 additional address-push folds, and 488 newly optimized scratch-register substitutions. There are 681 total substitutions with RTL scratch proofs, including sites already optimized by another proof/register in the off build. These local counts do not directly predict final image deltas because section layout, alignment, GOT slots and islands also change.

## Historical comparison

The original pre-fix table and evidence remain in [pre-fixed-order-README.md](pre-fixed-order-README.md), `results.json`, `sizes.csv`, `sites.json` and `build/artifacts/`. Its aggregate RAM regression is superseded by this fixed-order comparison. [The island investigation](island-repair/README.md) explains the root cause and intermediate repair results.
