# Foreground-only workspace candidates

Source review, 2026-12-05. No applets except BrainWise were changed. Rebuildable
or cancelable foreground data can be borrowed; persistent language/editor/user
state cannot simply be moved out of A5. Plain dialog tables cannot also back
strings or state needed while the same native dialog is being constructed.

| Applet/source | Current reservation | Assessment |
|---|---:|---|
| BrainWise sprite caches | 576 bytes | Implemented: borrowed plain-dialog tables, four pointers in A5, rebuilt on focus/refresh. Default RAM 416 versus 976 bytes. |
| BetaWriter/Search.c | 700 bytes | failure[100], folded[100], positions[100] of uint32, previous_characters[100]. Recomputed per search; fits 896 bytes. It may also be suitable for bounded automatic storage since FindRange is synchronous. Verify all native calls and message boundaries before sharing the dialog tables. |
| BetaWriter/BetaWriter.c catalog | 2286 bytes | `list_ids[127]` (254) plus `list_names[127][16]` (2032), retained across list navigation. Larger than the plain span; it supplies native DialogAddItem strings, so borrowing that same span is incompatible with the current dialog. Newer scratch arena or bounded catalog paging is a possible redesign. |
| BetaWriter/WordTools.c | `list_bytes[4096]`, `labels[64][66]` (4224), plus other state | WordToolsCancel runs on kill-focus. Some generated response/list buffers could use the newer 8-KiB arena after lifecycle audit, but these two arrays alone total 8320 bytes and the whole tool will not fit. Native dialogs and provider calls constrain sharing. |
| BibleWise/BibleWise.c | input[33], last_find[33], editor/search state | Small input buffer is temporary in places, but last query and editor state are intended to survive navigation/switches. Little gain from this helper; preserve user state. |
| MicroPython and UCBLogo | VM heaps, transcript, source/definition state | Intended to survive applet switching; unsuitable without a real persistent backing strategy. |

BetaWriter already cancels FontMenu, WordTools and Search on MSG_KILLFOCUS,
which makes selected tool workspaces better candidates than its persistent
document checkpoints, editor state, undo data or transfer ownership records.
This is a candidate inventory, not a qualification of native-dialog reentrancy
or asynchronous providers. No blanket conversion of static variables is valid.
