# Native edit preview and Enter viewport cost

2026-11-30. Extends the single-character preview described in
[BETAWRITER-TYPING-COST.md](BETAWRITER-TYPING-COST.md).

## Implemented

Delete/backspace, native Cut/Paste and character/Enter/Tab selection replacement
now prepare derived formatting before each real native edit. A prospective view
reads prefix + replacement + suffix without staging source glyphs in the document.
Metadata operations split at omitted ranges and clipboard boundaries; original
caret, selection, viewport and file-position bookmarks are tracked separately.
The native editor retains source editing, geometry, wrapping and drawing.

Paste streams the original clipboard to a temporary native file, prepares an
encoded clipboard payload, dispatches native paste, then restores the original
bytes, format, saved length and position. The backup name avoids user-file
collisions and is deleted on success. Token copies use byte accesses because
68000 clipboard token boundaries can be odd-aligned. Preflight checks memory and
maximum length before deleting a selection. Unsupported encoded objects and
hidden/protected clipboard state are rejected with source/clipboard preserved.
No new private ROM calls, A-line hooks, journal or custom layout engine is used.

Boundary controls account for the native editor preserving the old font state
when deleting a selection and resetting derived flags at the end of paste.
Those controls are prepared before layout, not corrected with another reflow.
Failures may use public refresh/seek to reconcile the actual surviving source.

EOF checkpoints survive successful, predicted range edits. Replay starts at a
checkpoint only when it precedes the changed range and line classification is
unchanged. Actual native wrap positions are reconciled afterward; interior edits
invalidate inappropriate EOF bookmarks. Broader parsing remains necessary for
changes preceding the checkpoint, such as cutting the entire trailing emphasis.

## Acceptance

The `splice` case checks changing emphasis through deletion, styled cut, forward
and reverse selection paste, destination heading/code context, empty/plain and
multiline clipboards, quoted reserved bytes, native delete aliases, no-op keys,
name collisions and clipboard growth across allocation boundaries. Clipboard
bytes/format/saved length/position and file count are checked independently.
`splice-memory` also verifies another workspace's recovery extent; `splice-limits`
checks maximum-length, opaque-object and protected-header rejection.

`splice-long` uses a 9 KB paragraph. Its parsed-glyph deltas are:

| Operation | Parsed glyphs |
| --- | ---: |
| Backspace the closing delimiter | 1 |
| Type the closing delimiter again | 2 |
| Cut the trailing emphasis | 9,000 |
| Paste it back | 8 |
| Append ` **tail**` | 6 |
| Enter | 3 |

The successful splice suites request no extra formatter refresh/seek/font reflow.
The long test also checks internal native layout requests: full layout occurs
inside native Cut and Paste, with no additional formatter full-layout request.
Native full layouts required by selection deletion/paste remain intentional.
All screen/source/style/caret assertions use the deterministic Neo harness and
reviewed font profiles; there is no screenshot/model oracle.

Reproduce with a disposable output directory, building the SDK first:

```sh
make -C betawise/os3k
python3 betawise/tests/mame/asneo/check-writer.py --case splice --font sans --output /tmp/bw-preview-splice
python3 betawise/tests/mame/asneo/check-writer.py --case splice-long --font sans --output /tmp/bw-preview-long
python3 betawise/tests/mame/asneo/check-writer.py --case splice-memory --output /tmp/bw-preview-memory
python3 betawise/tests/mame/asneo/check-writer.py --case splice-limits --output /tmp/bw-preview-limits
```

Use `--private` for coexistence testing. Generated captures/logs are disposable;
the scripts, source expectations and brief results here are the reproducible record.

## What Enter does during 637 ms

The matched stock AlphaWord `typing-cost --stock --font sans` test passively
observes Neo 3.21 native instruction points. Approximate time inside its handler:

| Work | Time |
| --- | ---: |
| Initial insertion/setup | 0.35 ms |
| Layout before viewport repositioning | 12.14 ms |
| Viewport repositioning/state recovery | 593.76 ms |
| Final redraw | 30.76 ms |

The layout routine moves the viewport to the new caret, then invokes the native
backward viewport routine at 42D58A to show preceding visual lines. Its unknown
line state triggers recovery through the paragraph boundary and a forward replay:
9,182 backward token-reader calls and 9,010 forward calls in this fixture. About
305 ms lies in the backward-reading interval and 288 ms in forward reconstruction.
Thus almost all of the pause is scrolling-state reconstruction, not inserting CR
or parsing Markdown. This identifies the bottleneck; it does not yet establish
a cheaper public API for preserving that viewport state.

Profiler addresses appear only in the test harness. JSR/BSR stack shapes and known
return sites reject speculative prefetch into adjacent helper routines when
counting calls. No native routine or data is patched by this measurement.

## Result summary

219 checkpoints pass: 182 across the A000 suites (including matched stock tests)
and 37 private-identity Markdown/splice coexistence checkpoints. This includes
clipboard growth beyond its initial allocation, all parsing budgets, absence of
extra formatting layouts, recovery preservation and styled USB/Manager regressions.
Both builds package without warnings: 32,952-byte images, 3,788-byte static RAM.

- A000 SHA-256: `9baf991eb3dea90bc3de77461ec031f732acc068d5174a2e900122c1778f3c63`.
- FF60 SHA-256: `34c046107de957993834b402de74590b529f4ec8239d195f44481c4abdbdc708`.

Python compilation checks and `git diff --check` pass. Changes are uncommitted.
Physical transport qualification and journal undo/redo retain their existing
separate milestones; these results concern the native edit-preview foundation.

Subsequent [viewport experiments](BETAWRITER-SCROLL-EXPERIMENTS.md) isolate the
long-Enter delay and demonstrate a test-only pre-scroll prototype.
The [implemented adapter and paste fallback](BETAWRITER-PRESCROLL-PASTE.md) also
change ordinary Copy/Cut to plain clipboard bytes and prepare selection paste
as one combined replacement before native deletion.
