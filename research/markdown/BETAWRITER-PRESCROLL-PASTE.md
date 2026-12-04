# Pre-scroll and low-memory paste

2026-11-30. Production applet implementation following the
[scanner experiment](BETAWRITER-SCROLL-EXPERIMENTS.md).

## Behavior

Before Enter near the bottom of an editable Neo viewport, a bounded native
scan finds complete visual lines that can be removed from the top. The applet
copies the resulting offset, flags and opaque line state into its owned editor
and adjusts caret Y. Enter supplies the only redraw. No intermediate key is
queued. An unsuccessful scan changes no descriptor fields. Active selections,
forms, read-only editors, missing fonts and unsupported hardware skip this
optimization; selection replacement first completes its native deletion.

Encoded scanning with a one-byte budget stops at visual wrap boundaries, but
cannot consume three-byte font/quote controls. Retrying those complete tokens
lets the scan cross mixed faces. Plain counting instead skips wrap tokens and
would miss the exact visual-line boundary. The implementation has a 1,024-step
budget and uses the tallest configured font when checking available room.

This remains a Neo 3.21-verified owned-descriptor adapter, not a documented
set-viewport service. Validation covers all four Sans Small faces (different
glyph widths, common 13-pixel height), plus the terminal profile. Arbitrary
mixed font heights and other firmware are not qualified by these results.

Native Copy/Cut output is compacted in place into plain source bytes. B1/B2
font controls, wrappers and native wrap/gap markers are removed; B0-quoted
literal characters survive as their original bytes. Markdown delimiters remain
literal source. The preview alone adds destination formatting temporarily and
restores the clipboard afterward. Incoming external encoded clipboards retain
the existing validated backup/restore path.

Selection paste prepares the combined replacement before performing either
native Delete or Paste. Maximum-length/style-expansion failure therefore leaves
the original selection intact. Future undo must capture the original selected
source before deletion and group both native calls into one replacement.

When initial clipboard staging cannot obtain memory, an ordinary plain
clipboard can fall back to native paste followed by a full styling pass. The
clipboard is not rewritten. Capacity and maximum-length checks conservatively
reserve the complete encoded payload and derived controls before deleting a
selection; a paste that cannot safely fit is rejected rather than silently
truncated by the ROM. External encoded clipboard fallback is intentionally
excluded because native paste can change its boundary bytes.

The slow pass reuses the owned gap for metadata insertion. It preserves logical
caret/anchor/viewport/IO marks and A7 gap sentinels. Interior reflow uses native
TextEditorSetFonts, then source-ordinal seeking, rather than TextEditorRefresh:
the latter can reopen the file and reset unrelated saved recovery lengths under
memory pressure. No recovery extent or undo history is deliberately cleared.

## Reproduction and validation

With the SDK and reviewed terminal/Sans font fixtures built, build both applet
identities, then run each case with a fresh output directory.
The workspace's default full optimizer currently fails in the unrelated
`LayoutResults.__init__` deepcopy of a mappingproxy. The verified build uses the
supported object optimization mode; compiler sources were not changed here:

```
make -C betawise/applets/BetaWriter PRODUCTION=1 OS3K_OPTIMIZE=objects OS3K_INTERNAL_ORDERS=0
make -C betawise/applets/BetaWriter PRODUCTION=0 OS3K_OPTIMIZE=objects OS3K_INTERNAL_ORDERS=0
python3 betawise/tests/mame/asneo/check-writer.py --case prescroll --font sans --no-build --output /tmp/bw-prescroll
python3 betawise/tests/mame/asneo/check-writer.py --case paste-fallback-styled --font sans --no-build --output /tmp/bw-fallback-styled
python3 betawise/tests/mame/asneo/check-writer.py --case paste-fallback --no-build --output /tmp/bw-fallback
python3 betawise/tests/mame/asneo/check-writer.py --case splice-limits --no-build --output /tmp/bw-limits
```

`prescroll` independently constructs wrap/caret/selection references from
reviewed glyph widths, then checks exact complete bitmaps, source faces, native
gap bytes, viewport offsets, hardware caret geometry and optimization counts.
It covers all four faces across a 9 KB paragraph, forward/reverse selection
replacement, and subsequent navigation/selection. Native Enter must stay below
100 ms and must not enter the costly viewport recovery routine.

Fallback cases check forward/reverse/no-selection paste, styled output, copying
only part of emphasis, exact plain clipboard bytes, another file's recoverable
text, and rejection before selection deletion when the payload cannot fit.
`splice-limits` additionally checks failure while expanding preview styles.
The reusable comparator and existing cursor-hide/three-sample protocol remain
the test oracle; no screenshot inference is used. Generated outputs are
disposable and do not touch user sessions.

250 checkpoints pass on the final images: 205 A000 and 45 FF60. A000 coverage
includes foundation, Markdown/capacity/incremental/edge cases, editing, lists,
punctuation, splice/long/memory/limits, both fallback cases, pre-scroll,
scroll-cost/typing-cost, styled USB Send and styled Manager. FF60 repeats
pre-scroll (9), splice (28) and styled fallback (8), checking the stock namespace
remains untouched. Menu/transport-notice assertions use the verified terminal
profile; mixed-face document assertions use Sans. The app-specific terminal
text expectation now matches the canonical reader's empty-row normalization;
independent complete bitmaps continue to assert leading/trailing row geometry.
Python compilation checks and `git diff --check` pass. No physical device or
user session was changed.

## Timing and limits

The warmed typing-flow fixture's Enter callback takes 65.45 ms including applet
preparation and scanning; native Enter itself takes 42.10 ms. The earlier native
bottom-row baseline was about 637 ms. Mixed-face Enter takes 46–48 ms inside the
native handler and avoids viewport recovery.

These are not universal whole-event latency claims. Cold navigation in the
mixed-face fixture still spends about 1.36 seconds in pre-format assistance
checks (only four glyphs are reparsed), producing a 1.43-second total callback.
Native selection deletion in these long paragraphs still takes 1.74–1.81
seconds before Enter. Those separate costs are not removed by pre-scrolling.
The low-memory fallback intentionally performs an extra formatting reflow.

Both verified images are 34,642 bytes with 3,884 bytes of static RAM:

- A000 SHA-256: `3f09c0121a571869d295d691b526bf28a493ef150266f101959905189b2d27e8`.
- FF60 SHA-256: `bbdf659deb235d675e246acd210802325ef9990bafdf6c0e6b3596fa5d4d47a0`.

Changes are uncommitted. Journal undo/redo and physical transport qualification
remain separate milestones.

## C module refactor

The implementation fragments have subsequently been replaced by separately
compiled `EditorFeatures`, `TextSource`, `Markdown`, `Editing`, `Clipboard` and
`NativeEditor` C modules. Their headers declare explicit interfaces; the private
`EditorInternal.h` names editor, Markdown and preview state. Token/flag constants,
source positions and parser/checkpoint names are explicit, and the local
`.clang-format` records the existing four-space style. Small hot-path address
helpers use ordinary static inline definitions in `TextSource.h`.

257 deterministic checkpoints pass after refactoring: 212 A000 and 45 FF60,
including the earlier coverage plus seven ordinary bottom-row wrap checks.
The warmed Enter callback remains 65.57 ms; measured wrapping callbacks remain
53.48–62.51 ms. Both identities build without warnings using the object-mode
commands above. Strict prototype/shadow syntax checks, formatting consistency,
Python compilation and `git diff --check` pass. Test manifests now collect C
and header sources rather than implementation fragments.

The refactored images are 35,032 bytes with 3,888 bytes static RAM:

- A000 SHA-256: `19a99e5a8173da222c4ba34b584af9f8c4586977c5cc7fc2b06aa228cecd519d`.
- FF60 SHA-256: `c2aa34fc271052a060bd994cb7d87f3e7d422bb46babcc83e298f4a309d7078b`.

This is a source organization/naming change; the retained CoWriter reference
and unrelated compiler work are unchanged by the refactor. Changes remain
uncommitted.
