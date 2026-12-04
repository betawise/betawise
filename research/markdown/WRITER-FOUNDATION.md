# Native writer foundation acceptance

2026-11-30. First implementation of the native editor and file/workspace stages
of the [replacement plan](WRITER-REPLACEMENT-PLAN.md). Source and commands are in
[BetaWriter](../../applets/BetaWriter/README.md). No shared SDK changes,
CoWriter state, A-line hooks or custom editing/layout engine are required.

The applet owns eight native editor descriptors. Its controllers implement
slot discovery, naming/list/open/close, confirmed clear/delete, saved-extent
recovery, password authorization, and rebinding after file IDs renumber.
Native key/character/idle processing supplies editing, selection, clipboard,
wrapping, scrolling and fonts. Unsupported embedded records and multi-user
mode are rejected before editable initialization.

Default development ID is FF60; production A000 is opt-in. Both package through
the normal optimizer. The applet is excluded from the default publication set.
The original foundation images (before the BetaWriter rename) were 9,942
bytes. Their hashes are retained to identify the evidence below:

| Identity | SHA-256 |
| --- | --- |
| A000 | `a40ea2c2dcd58e95b576e7754128e1f2fe5a42ee4dae89c8e3dab95d4e61f5df` |
| FF60 | `71b5d9df48f366ff59d9f4ab5d9abf59e96cd4f5757ca80d7f4d0590cbf2bd90` |

## Deterministic results

Neo 3.21 disposable MAME sessions; explicit expected text and independently
authored selection/wrap geometry. Exact local glyph/bitmap assertions, three
identical cursor-hidden LCD samples, and separate file, caret, viewport and
cursor checks. No screenshot/model test oracle. Raw records, logs, binaries,
input hashes and assertion results remain in the directories below.

| Case | Checkpoints | Evidence directory |
| --- | ---: | --- |
| A000 editing, eight slots, selection, clipboard, focus | 18 | `/tmp/writer-v01a/foundation` |
| Names, close/open, clear/recovery, delete/ID renumber | 18 | `/tmp/writer-v01a/files` |
| Low memory, clipboard and dormant recovery preservation | 7 | `/tmp/writer-v01a/memory` |
| Password entry/cancel and unsupported records | 10 | `/tmp/writer-v01a/protected` |
| Independent viewports and native automatic word wrap | 8 | `/tmp/writer-v01a/viewport` |
| Stock AlphaWord file adoption | 8 | `/tmp/writer-v01a/adopt` |
| Retained-RAM restart, same writer image | 2 | `/tmp/writer-v01a-resume` |
| Return to original AlphaWord | 8 | `/tmp/writer-v01a-rollback` |
| FF60 foundation, with stock AlphaWord present | 18 | `/tmp/writer-v01a-private-final` |

All 97 checkpoints pass. Original AlphaWord fixture creation separately passes
10 checkpoints in `/tmp/writer-stock-2`. Adoption and rollback additionally
preserve all nine document names, source texts, physical tags and passwords;
the unopened Archive also retains its exact raw hash. The test-only in-place
flash swap preserves the directory marker and invalidates only applet A5
initialization. It is **not an installer test**. ROM reinitialization changes
eight reservations from 512 to 46,592 bytes during adoption; rollback retains
those values. Installer-time attribute preservation remains unresolved.

The small ASCII foundation workload records median character callback time
13.14 ms, maximum 13.77 ms in emulated time. Observed callback stack use peaks
at 674 bytes. These are measurements of this workload, not bounds for large
files, all fonts, ROM internals or every message path.

## BetaWriter rename verification

The applet display name, source directory, C entry source, package/ELF names,
registry links, build exclusion and test expectations now use BetaWriter.
Both renamed images build successfully and are 9,938 bytes:

| Identity | SHA-256 |
| --- | --- |
| A000 | `38f8cd14c47ce59aade421c3dd558119f9148d65b46ed6e3eaa301cc43e30cb1` |
| FF60 | `64c479337c616949d239eb1eb9c36ce680790230fede51e98f62c79f37d2568d` |

The renamed A000 password/unsupported-record suite and FF60 foundation suite
are retained in `/tmp/betawriter-rename-protected` and
`/tmp/betawriter-rename-private`, respectively. These specifically exercise
renamed notice screens and native Applets-menu entry.

## Implementation findings

Native SavePosition/Refresh compacts the gap and clears selection. The applet
retains selection as validated source ordinals, then restores native anchor,
flags and scan position through public APIs. This small token walker does not
edit text or compute layout. Workspace return tests assert exact highlights.

Neo 3.21 FileOpen takes a global recovery-destructive path when it cannot obtain
25 KiB of spare capacity (ROM 43A8EE onward). File changes conservatively require
27,136 free bytes. The pressure test deliberately leaves the logical current
file selected without reopening it under pressure, and checks another file's
retained bytes plus clipboard and current source after refusal.

The native fullscreen geometry is legacy 40 by 4, expanded by the ROM to
264 by 66 for the terminal font with a 64-pixel layout extent. Passing pixel
height 64 directly can lose a stock-font line. Current acceptance uses the
verified terminal profile; broader font qualification remains pending.

## Remaining release gates

USB Send and System/updater integration have since been implemented; see
[transfer acceptance](BETAWRITER-TRANSFERS.md) for its separate evidence and
remaining transport qualification. This record describes the earlier foundation. Real installer/update,
physical power/wake, arbitrary long documents and broader font/format coverage
remain unqualified. Configurable reservations/maximum size and preferences,
Find, Markdown, alternate layouts, selection replacement and journal undo/redo
are subsequent work. Existing supported reservations are not deliberately
changed by the ordinary writer controllers; installer preservation still needs
a separate demonstrated path. Multi-user mode remains explicitly unsupported.
