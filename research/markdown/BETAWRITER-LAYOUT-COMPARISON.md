# AlphaWord versus BetaWriter public layout calls

2026-11-30. A direct comparison using original AlphaWord Plus and the final
[BetaWriter Markdown build](BETAWRITER-MARKDOWN.md), on the same Neo 3.21 ROM,
9,000-byte unbroken paragraph followed by visible `**bold**` source, native
bold controls, and four-face BetaWise Sans Small font. Both source and complete
264x65 screen/style/caret assertions pass before and after the API measurements.

| Public API | AlphaWord, median ms | BetaWriter, median ms |
| --- | ---: | ---: |
| TextEditorRefresh | 435.915 | 435.914 |
| TextEditorSetScanPosition, EOF with drawing | 1740.907 | 1740.907 |
| TextEditorSetFonts, preserve all four faces and redraw | 1740.772 | 1740.772 |

Three trials per operation are effectively identical within each applet.
Refresh plus seek totals approximately **2.177 seconds in either applet**.
These are the same ROM implementations, not applet-local alternatives.
The original applet has no special faster implementation of these public calls.

This does **not** mean ordinary AlphaWord typing takes seconds. Normal native
character insertion takes the incremental layout path, whereas these operations
request full layout/reconciliation. Earlier passive native AlphaWord typing
measurements on 6/18 KiB documents were about 24 ms warm median; their different
workload and call boundary are documented in
[undo optimization](UNDO-OPTIMIZATION.md). The paired public-call benchmark here
measures the actual same operations and document in both applets.

BetaWriter adds derived Markdown metadata, then currently invokes a full public
reflow when that changes glyph widths. Its observed 2.494-second stress callback
therefore includes work that ordinary AlphaWord typing does not request.
Avoiding unnecessary full reflow remains a BetaWriter performance task; the
shared ROM cost is not a reason to accept that delay as normal typing behavior.

## Measurement and reproduction

The existing disposable writer harness now has a `layout` case and `--stock`
selector. It seeds an inactive file through public file APIs, then selects it
through native keys. Passive reads at the inspected Neo 3.21 routine entries
and the fixture's returning instruction measure emulated elapsed time. Return
measurement is armed only after routine entry, excluding early instruction
prefetch. No instruction, exception vector or application hook is patched.
CPU registers/scratch are preserved; no user session or physical device is used.

```sh
python3 betawise/tests/mame/asneo/check-writer.py --case layout --font sans --stock --no-build --output /tmp/alphaword-layout-stock-new
python3 betawise/tests/mame/asneo/check-writer.py --case layout --font sans --no-build --output /tmp/alphaword-layout-betawriter-new
```

The fixture calls public A2C4 (refresh), A2C8 (initialize scanner), A2D8 (seek)
and A2DC (font reflow). It requests EOF using the current raw file length;
font pointers are NULL to preserve the already selected faces. Static ROM
addresses appear only in passive test instrumentation, not BetaWriter code.

Evidence: `/tmp/alphaword-layout-stock` and
`/tmp/alphaword-layout-betawriter`, including `layout-times.json`, logs, exact
bitmap comparisons, source/caret records, binaries and input manifests.
