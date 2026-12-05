Provider and search bookkeeping benchmark
========================================

Run started 2026-12-04 05:38 MST; GCC 12, 14 applet builds/variants and 19 fonts.
Host load (1/5/15 min): start 0.33/0.24/0.25; finish 4.93/3.32/1.93.

| Cumulative step | Wall seconds | CPU seconds | CPU delta vs previous |
| --- | ---: | ---: | ---: |
| 6-cleanup-scans | 189.67 | 177.47 | — |
| 7-provider | 180.90 | 172.75 | -2.7% |
| 8-cluster | 167.14 | 161.87 | -6.3% |
| 9-refine | 182.54 | 171.47 | +5.9% |

Total change: wall -3.8%; CPU -3.4%.

All candidate orders/statuses/sizes/hashes, selected section orders,
and final ELF/applet hashes matched. ROM/RAM/GOT deltas: zero.
Optimization eligibility and search policy were unchanged.
The tool suite passed 115 tests before and after the timing run.

Unavailable ESV/NIV/CSB Bible inputs and unfinished EhBASIC were
excluded. Timing order used a balanced Latin square per image.
Reproduce with inputs.py stage/build, then bookkeeping.py --fresh.
The generated corpus and timing artifacts were cleaned after this run.

Component recheck: three alternating runs on the same Extra-derived model
(1,418 sections), using median process CPU seconds:

| Component | Before | After |
| --- | ---: | ---: |
| Provider queries (three passes) | 1.140 | 0.012 |
| Clustering | 3.484 | 1.192 |
| Refinement | 3.245 | 2.884 |

Orders, scores and reports matched, including 65,378 refinement evaluations
and 365 accepted moves. Refinement saved 11% in isolation, but its end-to-end
benefit was not demonstrated by this full-suite pass. Rising host load limits
attribution of the smaller timing differences. Component artifacts were cleaned.
