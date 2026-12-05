# Native Find and Find/Replace with persistent history

## Current behavior (0.2d)

Native **Find** remains enabled in both history implementations. Native
**Find/Replace** is temporarily disabled through the existing companion key hook:
Ctrl+Find, including shifted/modified Ctrl/Cmd+Find events, is consumed without
opening a dialog. History-free builds keep the native command. The guard adds
no firmware addresses, ROM patches, syscall overrides, allocation, or document
scanning. It preserves the current selection and undo/redo state.

AlphaWord implements Find/Replace with its own modal dialog and scanner loop.
The actual replacements call the SDK's `TextScanDelete` and `TextScanInsert`
paths, outside `history_native`, which records native typing/selection edits.
No supported companion callback for individual accepted replacements was found.
Wrapping those private function addresses is deliberately excluded. This is not
a claim that every possible firmware-independent wrapper has been ruled out.

The raw native replacement smoke attempt is retained as diagnostic evidence only;
it is not an acceptance test of replacement, hidden-record safety, or undo.
Selection replacement in the differential fuzzer is a different operation.

## Deterministic regression

From the workspace root, for each of `--history inline` and `--history journal`:

```sh
python3 betawise/tests/mame/asneo/check-cowriter.py \
  --history inline --case find-history --output /tmp/neo-find-inline
python3 betawise/tests/mame/asneo/check-cowriter.py \
  --history inline --case find-hidden-gap --output /tmp/neo-find-gap-inline
python3 betawise/tests/mame/asneo/check-cowriter.py \
  --history inline --case find-replace-blocked --output /tmp/neo-replace-block-inline
```

`find-history` creates `pad cat tail ghost` by inserting `a` into `pad ct tail ghost`, then deletes a later
word. The deleted word was pasted as a unit, so the journal contains the complete
needle `ghost` inside a packet, not just separate one-character records. Checks:

* Find `cat` across inline revision boundaries.
* Find a later visible word at its exact source caret and pixel position.
* Do not find retained deleted `ghost` or redo-only insertion text.
* Type at the expected caret after an unsuccessful search.
* Undo/redo still work after searches, including after searching in an undone state.
* Searching does not modify retained source-body bytes or transaction payloads.

`find-hidden-gap` deletes `ZZ` from `pad caZZt ghost`. Find must match `cat` across
the hidden span, skip `ZZ`, find `ZZ` again after undo, and match `cat` again
after redo. Both buffers and caret positions are explicit expectations. Positive searches
start at Home and must move to an explicit nonzero offset, so failure to find
cannot accidentally satisfy the caret check.

`find-replace-blocked` checks Ctrl+Find, Cmd+Find and shifted Ctrl+Find with a
retained deletion present, confirms the filter actually ran, verifies that the
next character edits the document, and undoes/redoes both that insertion and the
prior deletion. It also verifies that a blocked replacement preserves an active
selection and does not alter retained body bytes or undo payloads.

Each run uses disposable flash/RAM and original AlphaWord. Acceptance includes
complete independently decoded files, persisted counts, paired inline boundary
identities, raw caret state, exact BDF-derived LCD bitmap comparisons and native
cursor hide/restore with three identical controller samples. Screenshots and
model inference are not test oracles. Evidence and source snapshots are under
workspace `.research-work/markdown-betawise/find-replace-20261127/`.

## TODO: undoable native Find/Replace without private entry points

Investigate a supported way to bracket the whole native command or observe its
accepted replacements. Keep the native dialog, matching options, case handling,
selection scope and interactive skip/cancel behavior. Any implementation must:

* Record replacements as meaningful undo transactions for both backends.
* Search only live source and preserve all hidden history and opaque packets.
* Preserve earlier undo/redo positions or translate them correctly.
* Handle unequal replacement lengths, record boundaries, multi-line matches,
  replace-all, cancellation and low-memory/capacity failures.
* Use bounded scratch and public APIs; introduce no native ROM/RAM entry offsets.

Until such an interface is demonstrated and tested, keep the shortcut disabled
rather than applying unrecorded native replacements to history-bearing files.

## Accepted results (2026-11-27)

Both backends passed all three suites: **66 checkpoints and 62 exact LCD bitmap
comparisons**. `acceptance.json` lists the accepted `offset-find-*`, `offset-gap-*`
and `selection-filter-*` runs; earlier experiments are excluded from these
counts. Source snapshots match the final applet C/inc files. An independent
packet check confirms that the full deleted needle `ghost` exists in an A/B
journal payload. Release images for inline, journal and history-free builds,
with hashes, are recorded in `release.json`.

## Spell Check and thesaurus (0.2e)

The spell-check replacement helper repositions a scanner, calls TextScanDelete
and TextScanInsert directly, and updates its own replacement/session counters.
Its replace-all path likewise bypasses our history wrapper. The thesaurus's
replacement helper initializes a scanner on the active editor, advances to the
chosen source range and calls the same delete/insert APIs. Neither helper emits
our ordinary recorded typing operations. Even equal-length replacements can
change text that belongs to existing revision identities; changed lengths also
invalidate persisted counts and source-ordinal undo positions.

Static evidence is in the workspace hybrid experiment's `native-tools.log` and
`thesaurus-replace.log`; addresses there are reverse-engineering evidence only.
No new native entry addresses or ROM patches were added to the applet.

History builds now consume Spell Check (including modified/range variants) and
Ctrl/Cmd+T, along with the existing Find/Replace guard. This blocks lookup as well
as replacement through those editor entry points. History-free builds keep the
native tools. The `native-tools-blocked` suite checks actual physical shortcuts,
positive hook counters, continued document typing, and undo/redo of an earlier
retained deletion. All three history backends passed eleven checkpoints each.
This qualifies the filters, not end-to-end dictionary UI replacement safety.

These restrictions are a real integration cost of the AlphaWord companion
approach. Native editing features must be individually integrated or guarded;
maintaining the typing hook alone cannot record every mutation of the file.

## Scanner interception follow-up

The [A-line observer proof](scanner-hook/README.md) demonstrates pre/post interception on AS3000 3.01 and Neo 3.15 by dynamically chaining the architectural exception vector. It requires no stored firmware handler address. This supplies a potential logging point for all three native replacement helpers, but the production guards remain until journal transaction and lifecycle integration is qualified.
