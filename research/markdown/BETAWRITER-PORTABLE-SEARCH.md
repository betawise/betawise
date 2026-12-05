# Shared AS3000 / Neo editor and search

BetaWriter uses one source tree and `AS3000=1` at build time (the C define is
`WRITER_AS3000`). The AS3000 build excludes `Markdown.c` and the prospective
formatting / Neo pre-scroll paths. A separate small prefix parser preserves
bullet and numbered list continuation, empty-item exit and indentation.
Default `AS3000=0` retains the Neo Markdown implementation. File/workspace,
search, dialog and native-editor controllers are shared.

AS3000 builds explicitly disable the optimizer's direct ROM references, whose
address table targets Neo. Calls use the common public A-line API instead.
This is ordinary syscall use, with no interception or replacement handlers.

## Dialogs and fields

Application dialogs use public text/cursor drawing and classic native list
builders. They select the ROM system dialog grid independently of the document
font: AS3000's 40x4 character LCD, or Neo's centered 40x4 system 6x16 grid.
Returning to the editor restores its document rendering. No bitmap drawing,
private font getter, alternate dialog implementation or device-specific source
copy is needed. The smaller Neo-only font/dialog APIs are not required.

The common ROM TextBox only appends and backspaces. BetaWriter therefore owns a
bounded 100-character field buffer, caret and horizontal viewport, but firmware
draws every character. Left/Right, Home/End, Backspace/Delete and Clear File edit
the field; Tab switches Find/With fields. Tab and Backspace may arrive as
character events, so the controller accepts both native event paths.

Find / Ctrl-F opens search; Ctrl-G or Ctrl-Find finds again. Ctrl-Shift-F opens
Find/Replace. Ctrl-T toggles case sensitivity and Ctrl-W toggles whole-word
matching in the fields. The replace menu offers next, replace-and-next, replace
all, options and editing the query. An empty With field deletes matches.

Search traverses source characters across native zero-width controls with a
bounded KMP matcher. Find wraps; Replace All scans forward once, continuing
past inserted text and yielding between replacements. Escape stops remaining
replacements. Bulk replacement is not atomic. Individual replacements check
space before deletion, retain original source for insertion failure recovery,
and resolve insertion/caret boundaries by source character position. They do
not borrow the clipboard. Journal undo is still a later milestone.

## Native prerequisite investigation

`python3 betawise/research/syscalls/text/probe-portable-tokens.py OUTPUT`
checks hash-pinned original AS3000 3.01 and Neo 3.15 ROMs using disposable RAM.
Each passed 169 assertions over 55 native calls. AS3000 supports B0 quoted
literals, B1/B2 hidden/protected regions and opaque BF packets, including the
61-/64-byte framing used by the selected CoWriter journal. It does not implement
the Neo font setter. These are native prerequisites, not journal replay or
end-to-end undo qualification.

Both ROMs have the same reverse plain scanner defect for B0 quoted literals:
`a B0 B1 B0 b` reads backward as `baa` rather than `b B1 a`. The probe explicitly
characterizes the defect; BetaWriter's own source traversal unwraps the payload
instead. Do not interpret that probe expectation as correct conversion.

## Reproducible acceptance

From the workspace root, build using the existing object optimization workaround
while the unrelated full optimizer issue remains:

```sh
make -C betawise/applets/BetaWriter PRODUCTION=1 OS3K_OPTIMIZE=objects OS3K_INTERNAL_ORDERS=0
python3 betawise/tests/mame/asneo/check-writer.py --case search --no-build --output /tmp/writer-search
python3 betawise/tests/mame/asneo/check-writer.py --case search --font sans --no-build --output /tmp/writer-search-sans
python3 betawise/tests/mame/asma3k/check-writer.py --output /tmp/writer-as3000
```

The Neo search suite checks wrapping, case/word options, selections, styled and
plain replacement, empty replacement, not-found behavior, 100-character fields,
clipboard preservation and return to editing. Its system-font profile comes
from the hash-pinned ROM, independently of captured pixels; full exact bitmap
comparisons use the standard hide/three-equal-samples/restore protocol. Dialog
cursor geometry is checked before hiding. Both Terminal and proportional Sans
Small document font runs are required.

AS3000's 18 ordered checkpoints use exact four-row controller DDRAM, independent
native file bytes, and bounded input/drawing readiness. Selected cells are
explicitly expected as ROM block/end-marker bytes; they are not decoded into
covered letters. The run covers lists, Find, Replace All, name, close and open.
All sessions are disposable. Raw captures and logs under /tmp are generated
outputs, not archived evidence. These tests do not qualify AS3000 transports,
physical hardware, updater installation, printing or future journal replay.

## Result summary (2026-12-01)

Passed: Neo search 19 checkpoints each with Terminal and four-face Sans Small
under A000, plus the same 19 under FF60; Neo file operations 18, lists 9 and
foundation 18; AS3000 FF60 18 checkpoints. Native prerequisites passed 169
assertions per ROM. All four target/identity combinations build with fixups
enabled, without compiler warnings. Shared SDK and optimizer sources were not
changed for this work.

Final image hashes:

| Target / identity | Bytes | SHA-256 |
| --- | ---: | --- |
| a000 | 40544 | `68e8a2594894b6647eb28dc117727fea6ef2c726bf3d903aeab9ac0a5fdc62b5` |
| private | 40544 | `0e91ce731ecc709977b05f923fa1c9881d48bbc66390e5898bfa8797fcd3d300` |
| as3000-a000 | 25082 | `b2aaefbdf652bf9ed63e4cca303d0545e398f83d7233ad18b08685a50c93ae2a` |
| as3000-private | 25082 | `73f855484016cf6a96d6f8548bda593ece77e9615a3fbc57626c87acf304905f` |
