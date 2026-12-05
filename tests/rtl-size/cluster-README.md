> Historical Python-pipeline measurements; source preserved at `9739504`.

# Deterministic clustering and RAM-first checked selection

GCC 12.2.0; the same 851 canonical objects and frozen source as the sequential RTL experiment. Extensions #1–#3 remain enabled; #4 is omitted. All 529 metadata records match stage #3. No compiler-version gate, optimization eligibility or applet/font source changed.

The original 66,000-proposal search remains an unchanged control. Each control trial reproduces its saved stage-3 packaged-image SHA-256. Fixed-resource images bypass section search and remain byte-identical. Every selected image is no worse in lexicographic (RAM, ROM) order than its control. GOT is included in RAM.

| Image | Winner | ΔROM | ΔRAM | ΔGOT |
| --- | --- | ---: | ---: | ---: |
| BetaWriter a000/BetaWriter | previous-winner | -2 | +0 | +0 |
| BetaWriter private/BetaWriter | previous-winner | -2 | +0 | +0 |
| BibleWise KJV/BibleWise | fixed bulk-resource placement | +0 | +0 | +0 |
| BibleWise NASB/BibleWise-NASB | fixed bulk-resource placement | +0 | +0 | +0 |
| BibleWise NKJV/BibleWise-NKJV | fixed bulk-resource placement | +0 | +0 | +0 |
| CoWriterBetaWise journal/CoWriterBetaWise | current-search | +0 | +0 | +0 |
| DebugTool DebugTool | current-search | +0 | +0 | +0 |
| FileManager FileManager | cluster | -2 | +0 | +0 |
| HelloWorld HelloWorld | current-search | +0 | +0 | +0 |
| MicroPython basic/MicroPython | incumbent-refined | -400 | -80 | -80 |
| MicroPython core/MicroPython | incumbent-refined | -300 | -116 | -116 |
| MicroPython extra/MicroPython | cluster-refined | -332 | -172 | -172 |
| MicroPython minimal/MicroPython | incumbent-refined | -228 | -72 | -72 |
| UCBLogo UCBLogo | incumbent-refined | -4 | +0 | +0 |
| BetaWiseBook-Large/BetaWiseBook-Large | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseBook-Medium/BetaWiseBook-Medium | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseBook-Small/BetaWiseBook-Small | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseBook-Tiny/BetaWiseBook-Tiny | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseMono-Large/BetaWiseMono-Large | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseMono-Medium/BetaWiseMono-Medium | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseMono-Small/BetaWiseMono-Small | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseMono-Tiny/BetaWiseMono-Tiny | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseSans-Large/BetaWiseSans-Large | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseSans-Medium/BetaWiseSans-Medium | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseSans-Small/BetaWiseSans-Small | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseSans-Tiny/BetaWiseSans-Tiny | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseSerif-Large/BetaWiseSerif-Large | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseSerif-Medium/BetaWiseSerif-Medium | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseSerif-Small/BetaWiseSerif-Small | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseSerif-Tiny/BetaWiseSerif-Tiny | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseTerminal-Medium/BetaWiseTerminal-Medium | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseTerminal-Small/BetaWiseTerminal-Small | original search requires the fixed entry first | +0 | +0 | +0 |
| BetaWiseTerminal-Tiny/BetaWiseTerminal-Tiny | original search requires the fixed entry first | +0 | +0 | +0 |

All 33 images versus stage #3: **-1270 ROM / -440 RAM / -440 GOT**.

## Candidate construction

- Deterministic greedy chain clustering keeps chains within 30,000 bytes. Fixed PC-relative pairs get first merge priority, then closure of all modeled references to a GOT target, then code savings per occupied byte. Entry remains fixed; ties use stable section IDs. Unknown non-call GOT users protect their slots.
- Both the clustered order and the original-search order receive up to three deterministic local-refinement sweeps. Moves/swaps around up to twelve strongest graph neighbors use a native scorer with strict hard-range, retained-slot, then code-byte priority. This is a bounded heuristic, not an optimality claim.
- The initial checked image, unchanged search winner, raw clusters, refined clusters, refined incumbent and any compatible saved previous order are compared using final linked RAM, then ROM. Duplicate orders are skipped; failed candidates cannot displace a successful incumbent. Saved orders are matched by section identity and relinked with current objects/proofs.
- Island planner settings remain fixed. RAM-first priority governs the new refinement model and selection of checked final images.
- Surrogate scores do not model every island, alignment or rewrite cost. GNU ld and the existing range/provider/fixup/GOT guards remain authoritative. More conversions alone do not earn a GOT-slot saving.
- This performs more checked links than the previous search. Raw clustering is reported separately even when refinement of the existing winner does better. `OS3K_CLUSTER=0` skips clustering/refinement and the saved-order trial; the checked-size selection guard remains.

## Validation

- Sum of measured original-search baseline/search/relink times: 180.0 s; full multi-candidate build time for the same images: 414.1 s. This is the cost of checked candidate comparison, not just the clustering calculation.

MicroPython core ends at 26,300 RAM / 344 GOT bytes, versus 26,416 / 460 after stage #3. This recovers 29 of the 30 additional slots; the older pre-extension RTL-on image had 26,296 / 340. The no-regression guarantee here is against the unchanged current search and the explicitly retained preceding clustering winner, not every historical eligibility configuration.

- 136 fresh native Neo assertions: the canonical full extra suite and terminal/interrupt suites for basic/core/minimal. Exact LCD RAM/text, cursor/DDRAM and graphics references; disposable flash/RAM only.
- All 19 fonts execute at both QEMU placements against their independent BDF sources. HelloWorld passes the exact firmware-font bitmap/text and RAM/cursor checks.
- Python tool tests and m68000 operand/fixup tests are recorded in the retained validation logs. No screenshots or model inference are test oracles.
- Full candidate sizes/timings are in `cluster-candidates.csv`; hashes and detailed selection evidence are in `cluster-results.json`. Alternative applet/font variants are summed for comparison, not one installed configuration.

Reproduce: `PYTHONHASHSEED=0 python3 tests/rtl-size/stages.py NEW_STAGE --previous stage3-groups --retain-previous-order --seed-stage stage5-cluster`, then `python3 tests/rtl-size/accept_cluster.py NEW_STAGE` and `python3 tests/rtl-size/report_cluster.py NEW_STAGE`.

The complete acceptance run used stage6 images. The final stage7 relink has byte-identical copies of every installed acceptance image and all 19 fonts. `certify_cluster_acceptance.py` verifies all input-manifest hashes and the HelloWorld oracle RAM-symbol offset before attaching the evidence. Current production sources match the final stage7 tools exactly.

The retained-winner run explicitly seeds stage5. This preserves 2 ROM bytes per BetaWriter variant found by the initial clustering trial. With only the stage3 saved order, the preceding run saved 1,266 ROM / 440 RAM / 440 GOT bytes; retaining the earlier trial saves 1,270 ROM with the same RAM/GOT savings. No experimental saved winner is needed for the MicroPython gains.

Carried-forward frontend exclusions remain EhBASIC and Bible ESV/NIV/CSB. This relink experiment does not retry those frontend failures. The compiler-version gate is byte-identical to the preceding fixed-order baseline.

Validation: 93 Python tool tests, 12 independent RTL semantic tests, 3,264 m68000 operand states and the full relative-fixup regression pass. Hash-verified evidence archives and per-file manifests are in `build/cluster-evidence/`. Restore archived stage3/stage5 snapshots under `/tmp/alphasmart-rtl-stages/` before reproducing with their saved orders if the temporary originals have expired.
