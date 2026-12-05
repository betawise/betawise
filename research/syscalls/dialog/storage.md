# Borrowable dialog storage audit

Read-only original-ROM audit, 2026-12-05. System 3.15 is the newer Neo image;
earlier research mislabeled it by converting minor byte 0x15 to decimal.
No user session, RAM or firmware image was changed. This establishes layouts,
not safe borrowing across arbitrary firmware callbacks or dialogs.

Reproduce from the workspace root:

```sh
python3 betawise/research/syscalls/dialog/audit-storage.py
```

Both hash-pinned Neo profiles passed. The script checks the actual dispatch
entries, six table-address operands in DialogAddItem, its 64-item limit, and
the complete final A0/D0 sequence of DialogGetItemText. It searches both ROM
images for the reviewed font-pool instruction signatures. Raw disassembly is
reproducible with m68k-linux-gnu-objdump and need not be retained.

## Ordinary singleton dialog

| Array | Bytes | Neo 3.01 | Neo 3.15 |
|---|---:|---:|---:|
| Markers | 64 | 3E96 | 3ED0 |
| Text pointers | 256 | 3ED6 | 3F10 |
| Display lengths | 64 | 3FD6 | 4010 |
| Shortcut keys | 64 | 4016 | 4050 |
| Item IDs | 256 | 4056 | 4090 |
| File-size annotations | 256 | 4156 | 4190 |

These six adjacent arrays total **960 bytes**, ending immediately before
4256 / 4290 respectively. Do not extend the reservation beyond those ends:
other firmware state follows. Dialog control/exit-key bytes precede the arrays
and are excluded. Starting at the text-pointer table instead gives **896 bytes**.

An assembly wrapper can call slot 69 with index 1 and a valid length-output
byte, capturing secondary A0 immediately: its final instructions are
`movea.l d1,a0; move.l (a0),d0; rts`. A0 is the first pointer-table entry;
D0 is the caller's retained string pointer. To satisfy the API's existing-item
precondition, initialize an ordinary dialog and add one item first. Neither
step displays a dialog. The public C pointer return is D0 under the current
ELF ABI; it does not expose this secondary A0 result. A dedicated wrapper is
needed. A0 itself yields the 896-byte span; subtract 64 for all 960 bytes on
these qualified layouts. No whole-ROM search or hardcoded RAM base is needed.

Borrowing destroys stored dialog item data. Leave the control block intact,
reinitialize before drawing an ordinary dialog, and rebuild caches after any
firmware use of those tables. In particular, do not let stale nonzero item
counts cause firmware to interpret sprite bytes as string pointers. The production SDK now provides BorrowForegroundStorage, exposing the 896-byte
span. See tests/dialog/README.md for original-ROM helper checks and BrainWise's
native AlphaWord/MathFacts switching and refresh-recovery acceptance.

## New font-aware engine

The newer image has one global pool at 7E92..F411 (30080 bytes), containing
20 objects of 1504 bytes. Init at 433B18 clears each count word with stride
1504 and sets its focus byte to 5. Allocator 434298 scans count words until
zero or index 20, with no applet index, owner pointer or ownership table.
Create 433B86 initializes at most five 300-byte regions, sets the count and
returns the object in D0. Destroy 4342D4 clears shared input state for the
object's counted regions, then marks the object free. There is a single global
active object/region, not twenty concurrently active dialogs. Earlier runtime
pool tests established exhaustion and cross-context destroy/reuse; that does
not qualify arbitrary mutations of object contents.

`FontDialogCreate(FONT_DIALOG_LAYOUT_7)` directly supplies a normal C pointer.
This one-region template leaves four 300-byte region slots (1200 bytes) outside
its initialized/counted region. A proposed cache could use object+304 through
object+1503, preserving the four-byte header and first region, without activating
or passing that object to drawing/input services. This is a candidate private
layout use, not yet a tested borrowed-memory API. Destroy is not an ordinary
free: it also resets shared input records, and retained active references need
care. The unmodified public opaque type intentionally provides no raw storage.

The allocation algorithm is global and has no per-applet rule. Prebuilding
several dialog configurations is a plausible use, but the original rationale
for the limit 20 is not established by these binaries.

## Neo 3.01 internal implementation search

No equivalent newer font-dialog engine/pool was identified. Evidence goes beyond
its absent syscall slots: the exact 1504-byte allocator/init stride instructions
and allocator loop signatures are absent throughout the old ROM. The only two
raw 05E0 words in that image are branch displacements at 5C01CC and 5E8E9E,
not object-size operands. The newer ROM has three explicit multiply-by-1504
instructions in pool init/allocation, and many multiply-by-300 operations in
its region API; the old linear disassembly has no such multiply-by-300 region
cluster. Searches include internal code rather than only exports.

This rules out the observed implementation and straightforward relocation of
it. It cannot prove that no differently implemented font-aware dialog or
unrelated reserve exists. No 30-KiB old-ROM region has been established as
borrowable. Never use the newer pool's numeric addresses on the older ROM.

## Focus lifetime and vendor consumers

Follow-up 2026-12-05: all four images with resolved FontDialogCreate calls in
the vendor census have reviewed MSG_KILLFOCUS cleanup paths. The updated audit
hash-checks each image and verifies each indexed call into its cleanup helper,
the cached A4 pointer to A418 (FontDialogDestroy), and repeated stored-pointer
calls. Counts describe destructor call sites, not a runtime live-object count.

| Image | Kill-focus cleanup call | Helper | Destroy calls |
|---|---:|---:|---:|
| MathFacts Offline | 03C6 | 0758 | 12 |
| MathFacts RP | 0480 | 0890 | 11 |
| Accelerated Reader | 03AE | 09B4 | 9 |
| KeyWords Wireless | 0BAE | 164C4 | 11 |

For example, MathFacts Offline dispatch compares message 1A at 01B6 and branches
to 037E. Its call at 03C6 reaches 0758, which destroys A5-stored pointers at
22,26,2A,2E,36,3A,3E,42,46,4A,4E,32. Its cached A4 target is stub A7E6, opcode
A418. KeyWords Wireless compares 1A at 0890, branches to 0B66 and calls 164C4
at 0BAE, releasing eleven stored pointers through A418 at 16F14. AR compares
1A at 01B6, branches 0380, and calls 09B4 at 03AE. RP compares 1A at 0214,
branches 0438 and calls 0890 at 0480.

Thus these vendor clients explicitly retire dialog sets on deactivation rather
than relying on their contents across applet switches. Multiple prebuilt screens
explain substantial use of the twenty-slot pool; the choice of twenty is still
not documented. The allocator has no applet-owner bookkeeping; an allocated
object is excluded by its nonzero count word until destroyed/reset. Do not
confuse that allocation exclusion with permission to overwrite any global slot.
No manufacturer-published cross-focus lifetime contract was located in these
binary-only inputs, and no new native-switch runtime test was performed here.

Ordinary dialog tables have no allocations at all. On Neo 3.15 the firmware
applet-list builder calls DialogInit at 417F56, and the font chooser calls it at
422868. The latter is independently identified in the display/font audit.
DialogAddItem writes the same six global tables. SaveScreen snapshots screen,
text and cursor/font state; it does not snapshot these dialog item tables.
Consequently applet switching/native dialogs can replace ordinary dialog data;
there is no per-applet preserved copy established by these paths. The ordinary
tables are suitable only for caches discarded before another dialog uses them,
and rebuilt on return. Keep item count zero while storing arbitrary bytes.

The direct C result of DialogGetItemText is the retained *string pointer*, not
the pointer-table entry. Subtracting from it cannot discover firmware storage.
For a string supplied by the caller, it simply points back into that caller's
ROM/RAM. The independent secondary A0 entry address is the useful result.
