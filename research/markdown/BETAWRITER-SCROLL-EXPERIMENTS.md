# Native Enter and viewport experiment

The `scroll-cost` Writer harness case compares stock AlphaWord and BetaWriter
on disposable Neo 3.21 sessions, using a 9,000-character ASCII paragraph and
the verified Sans font profile. Each passes ten independently specified text,
bitmap, caret and viewport checkpoints. No screenshots or model inference are
used as an oracle. Raw records remain disposable test output.

Reproduce with fresh output directories:

```
python3 tests/mame/asneo/check-writer.py --case scroll-cost --stock --font sans --no-build --output /tmp/writer-scroll-stock
python3 tests/mame/asneo/check-writer.py --case scroll-cost --font sans --no-build --output /tmp/writer-scroll-beta
```

## Results

| Operation | Stock native CPU time |
| --- | ---: |
| Enter with visible room below the caret | 27.9 ms |
| Up entering the long paragraph in the costly recovery case | 618.1 ms |
| Down scrolling past its end | 21.0 ms |
| Another upward scroll with usable state | 24.8 ms |
| Public scan to advance viewport one visual line | 19.0 ms |
| Enter after advancing viewport | 47.8–47.9 ms |

BetaWriter gives essentially identical native timings. The earlier bottom-row
Enter baseline was 637 ms, dominated by reconstructing viewport state, rather
than text insertion. These measurements show that scrolling cost depends on
direction and retained state; scrolling is not uniformly expensive.

The prototype calls public TextScanInit/TextScanRead, starting at the current
viewport and stopping at the next visual line. It copies the resulting offset,
flags and opaque line state into the owned editor descriptor and subtracts the
line height from caret Y, preserving the source and logical caret. The real
Enter then performs the final redraw. Scan plus Enter costs approximately 67 ms
of native execution, excluding small fixture bookkeeping. An explicit redraw
between scanning and Enter adds another 30.4 ms and is unnecessary.

This is a test-only prototype, not enabled in the applet. There is no dedicated
documented set-viewport API: although scanning uses public calls, updating the
descriptor includes ROM-managed opaque state. The tested mapping is verified
on Neo 3.21. Mixed fonts, selections, changing line metrics, other firmware and
other edit contexts need validation before automatic use. No private routine
is called or patched by the proposed applet approach.

## Validation

Stock and BetaWriter each pass all ten scroll-cost checkpoints. The existing
stock layout case also passes its two checkpoints after the timing harness
refactor. Timing records distinguish character messages from key messages
(Down and Enter share the numeric parameter 13 but have different types).
Scanner timings exclude artificial fixture waits between firmware calls.

The experiment changes neither production clipboard policy nor editor code.
It supports trying bounded pre-scroll before replacing the native editor solely
to address Enter latency. An independent editor could still simplify derived
Markdown styles and history, but its main speed opportunity is retaining line
state and avoiding redundant work, rather than compiler optimization alone.

## Ordinary bottom-row wrapping

The subsequent `wrap-cost --font sans` case passes seven exact source, complete
bitmap, caret and viewport checkpoints in each of stock AlphaWord and
BetaWriter. It uses a 9 KB paragraph, first filling the last visual line and
then typing the character that wraps and scrolls it. A second fixture includes
a preceding space, so the complete trailing word moves to the new line.

| Native operation | Stock | BetaWriter |
| --- | ---: | ---: |
| Last glyph fitting the bottom row | 60.02 ms | 60.01 ms |
| Forced glyph wrap and scroll | 56.06 ms | 56.61 ms |
| Whole-word wrap and scroll | 55.93 ms | 55.83 ms |

BetaWriter's entire wrap callbacks take 57.63 and 56.85 ms respectively. Its
pre-scroll optimization applies only to Enter, so these results do not depend
on that adapter. Ordinary wrapping does not incur the measured 637 ms Enter
penalty in these cases. This is not a claim that every scrolling/editing state
has bounded latency; the expensive upward/Enter recovery cases above remain
distinct. Reproduce with fresh output directories, using `--stock` for stock
and `--no-build --image-dir` for an immutable existing BetaWriter build.

Retained CoWriter source review distinguishes inherited costs from new adapter
work. `CoWriterBetaWise/Editing.inc` invokes native edits before `format_from`;
its `Markdown.inc` can reparse the paragraph and uses public refresh/seek or
the private 42B5D0 incremental-layout entry after changing styles. Its literal
context check also walks the preceding unbroken word. It has no pre-scroll
adapter, so the native Enter recovery remains an inherited risk (source-based
inference; CoWriter itself was not retimed in this follow-up). Temporary
clipboard styling/backup, combined replacement preview and the new plain
Copy/Cut policy are BetaWriter changes, not equivalent old CoWriter bugs.
