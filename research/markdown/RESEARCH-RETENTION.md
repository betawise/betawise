# Markdown research retention and reproduction

Journal is the selected implementation. Inline BWI6 and the fixed-metadata BWH1
hybrid have been moved out of the applet into [history-prototypes/](history-prototypes/README.md).
The normal applet builds journal or the no-history control only. The MAME runner
routes explicit inline/hybrid comparisons to the archived sources; `--app-source`
can select another exact source snapshot.

## Conclusions retained

| Attempt | Conclusion and maintained source/report |
| --- | --- |
| Native rich-text faces and hidden Markdown delimiters | Four face slots work; retaining visible ASCII markers avoids relying on hidden source surviving every transfer. [Live Markdown](LIVE-MARKDOWN.md), historical probe sources. |
| Document-sized formatting buffers | Replaced by streaming/local edits and bounded scratch. [Local editing](UNDO-LOCAL-EDITS.md). |
| Same-file before/after journal | Selected: simpler native editing integration, smaller code and faster bulk replacement. [Current comparison](HYBRID-HISTORY.md); applet `History.inc`. |
| Inline birth/death runs | Saves payload copying but adds run, scanner and layout maintenance. Frozen source in `history-prototypes`. |
| Fixed-size trailer with inline retention | No benefit from the fixed reservation over inline; unused slots worsen memory pressure. [Hybrid findings](HYBRID-HISTORY.md). Not selected. |
| Repeated context/format/layout scans | Bound-RAM spans, local context, viewport preservation and reformatting on replay reduce costs. [Viewport findings](UNDO-VIEWPORT.md). |
| Gap and caret corruption | Exhausted A7 gap sentinel and stale pre-edit total fixed with explicit regressions. [Gap](BACKSPACE-GAP-FIX.md), [caret](INLINE-CARET-FIX.md). |
| Recorded edit traces and random editing | Preserve importers, pinned dataset manifests, arbitrary/oracle/reducer sources, fixtures and commands. [Corpus findings](EDITING-CORPUS.md), [fuzz runner](../../tests/mame/asneo/editor-fuzz/README.md). |
| Native Find, replacement tools and Clear File | Find tested across records; native replacements bypass typing history; guarded pending integration. Clear/recovery keeps native semantics. [Native tools](FIND-REPLACE.md), [Clear File](UNDO-VIEWPORT.md#02d-refresh-clear-file-and-implementation-choice). |
| Scanner interception without ROM entry offsets | A-line exception observer research is separate from the applet. [Scanner hook](scanner-hook/README.md). It does not yet provide native-tool undo. |

## Retention policy after review

The temporary 44 MB output archive and its per-file inventories have been
removed. Old `.research-work` paths in historical reports are run labels, not
required files or reproduction inputs. Keep authored sources, compact findings,
independently authored references, reduced regression inputs and pinned external
input manifests. Regenerate logs, RAM/LCD captures and build products when needed;
keep failure artifacts during diagnosis rather than accumulating every old run.

The reduced native cursor failure is preserved explicitly in
`tests/mame/asneo/editor-fuzz/regressions.json`. The same file indexes the
physical-key regressions for gap exhaustion, held Backspace, ordinary sentence
deletion, Markdown selection/deletion, paste/branch history and Find boundaries.
The redo-final-space fixture qualifies the reference undo engine. See
[the maintained regression commands](../../tests/mame/asneo/editor-fuzz/README.md#permanent-regressions).
Before removing the archive, the retained cursor fixture was compared directly
with the archived shrunk counterexample.

The original downloaded KUPA CSVs and partial copies are removed. Their pinned
upstream identities/checksums remain in `kupa-manifest.json`. Fetch on demand:

```sh
npm --prefix betawise/tests/mame/asneo/editor-fuzz run corpus:download -- --directory /tmp/kupa-keys
```

Use maintained runners with new disposable output directories and current SDK
inputs. Historical timings describe the recorded implementation; they do not
promise byte-identical results from a newer SDK/toolchain. Generated copies of
SDK libraries and firmware images are not retained as research evidence.

Authored prototype code stays under `history-prototypes`; the chosen journal
implementation and current build remain in the applet. Original firmware and
interactive user sessions are untouched. The previously requested final 18 KB
Markdown demonstration GIF is kept separately at workspace
`demos/neo-markdown-20261122.gif`, labelled historical rather than current behavior.

## Validation results

Journal-only 0.2f passed 61 checkpoints and 57 exact bitmap comparisons covering
undo/redo, automatic edits, native-tool guards, native Find across history and
Markdown. The architectural scanner observer passed 156 baseline/hooked native
state comparisons across AS3000 3.01 and Neo 3.15. Production native-tool undo
interception remains disabled pending journal integration.

The two maintained minimal regressions were generated with GtkSourceView and
replayed on the journal implementation using the current SDK: 23 transitions
and two exact screen comparisons passed. No historical output archive was needed
as an execution input.
