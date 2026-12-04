# File tables, passwords, linked text, and clipboard

## Scope

A190–A228, `FileInfo_t`, allocator reservations, and text-format conversion.

Caller contracts remain in [`os3k_file.h`](../../../os3k/os3k_file.h). This page records
**evidence and confidence**, not a duplicate normative API reference. No new
reverse-engineering claims are inferred from the documentation reorganization.

## Findings and open questions

| Finding | Status and evidence |
|---|---|
| 0x48-byte file entry, mirrors, position/length/capacity | ROM traces and historical RAM/file probes. Mirrors are addresses of caller-owned variables, not duplicate inline metadata. |
| Offset 10 reservation | Allocator minimum-retained length, separate from logical/saved length. The maintained legacy fixture checks saved-length restore and reservation updates. |
| Offset 1F | **Unresolved reserved byte.** No portable policy established. |
| Flags 01/04/08 (plus 10 on Neo 3.21) | Acceptance mask is ROM-dependent: 0D on AS3000/Neo 3.01, 1D on Neo 3.21. Accepted operations use the entire 32-bit mask; see the matrix below. Broader policy meaning remains **incomplete**. Do not infer read-only/selection/source-file meanings from operation names. Bit 02 participates in current-file fallback. |
| Linked `<FORM>` content | Receive-side conversion creates internal marker sequences; view state was separate from these entry fields in the traced paths. This is not a claim that every clipboard/linked-file interaction is understood. |
| Clipboard plain versus raw conversion | Marker stripping and byte conversion observed. Plain `ClipboardGet` had a stack-dependent limit concern; do not treat that exploratory result as a fully verified bounded-copy contract. |
| Password reset / defaults | Earlier native-dialog and candidate-password observations are recorded here. Distinguish accepted master-password paths from unverified policy assumptions. |
| File IDs and applet ownership | IDs resolve in selected applet tables; do not assume a universal 256-files-per-type scheme from a 16-bit token alone. |

The three file/clipboard pointer-return services use the production D0-to-A0
bridges in os3k_abi_bridge.c; QEMU checks argument forwarding and both pointer
results, while MAME checks the original ROM behavior. Native
installation/persistence is distinct from a seeded RAM record used to test a
resolver or pointer return.

## Tests and reproduction

The [complete suite](../coverage/README.md) now exercises seek/read/write,
length/reservation changes, flags, password copying and dialog cancellation,
file creation/deletion, tags, and clipboard transfers on both live ROMs.
Fixtures seed disposable RAM tables; installation and persistence are separate
workflows. The text suite tests linked-marker conversion. Full allocator stress,
password-reset success, and every linked-text UI workflow remain outside coverage.

The maintained combined runner, executed from the workspace root, is:

```sh
python3 betawise/research/abi-audit/run.py /tmp/os3k-syscall-validation
```

Only the cases explicitly described here are covered; running that command is
not blanket certification of this entire subsystem. The shared
[ROM inventory](../../abi-audit/rom-inventory.json),
[slot table](../../abi-audit/slots.tsv), and
[ABI audit](../../abi-audit/README.md) define firmware/ABI scope.

## Slots 146–150: protection, master password, and users

A248/A258 get/set a shared protection byte (AS 4472, Neo 3.21 118A2).
Control Panel's original caller ties it to the file-password ON/OFF setting;
these calls themselves neither check passwords nor rewrite file entries.
A24C compares the separate master-password string case-insensitively; A250
prompts with masked six-byte input and retries until a match or Escape.
A254 reads four 30-byte user-name slots (AS 3D7A, Neo 3E0A); slot zero resolves
the active slot from the low seven bits of the selection byte. The ROM does
not validate an unset zero active slot, so that input is excluded from the API.
These are profile indices, not an applet/file ID partition claim.

See the [shared integration investigation](../irda/README.md) for runnable probes,
exact coverage, and remaining transport/UI limits.

## Native editor and forms follow-up

Slots 175–194 consume file flag 04, maintain a 512-byte encoded gap, and use a
separate clipboard file for form control editing. These are new consumer
observations, not a complete naming of file flag 04. See
[text research](../text/README.md).

## FileAccessPassword length boundaries

The focused probe runs original A1DC through the normal dispatcher on all three
hash-verified inventory images: AS3000 3.01, Neo 3.01, and Neo 3.21.

```sh
python3 betawise/research/syscalls/file/password-lengths.py
```

Result (2026-12-02): all 18 writes and 18 subsequent reads passed.
Lengths exclude the terminating NUL and count bytes, not Unicode characters.

| Input bytes | AS3000 3.01 | Neo 3.01 | Neo 3.21 |
|---|---|---|---|
| 0, 4, 5, 6 | Resolved ID 1; exact readback | Same | Same |
| 7, 64 | -8; prior password unchanged | Same | Same |

Zero length stores an empty password. Every write checks the entire bounded
source buffer and its guards. Accepted writes check the stored string and all
record bytes outside the seven-byte password field. Rejected writes compare
both complete 0x48-byte file/clipboard records and then read back the prior
six-byte password. Every read checks return ID, exact bytes through NUL,
leading/trailing guards around the seven-byte output area, and unchanged records.
Return PC and SP are checked with a bounded deadline; no screen oracle is used.
The fixture follows the maintained core suite's native bootstrap and seeds valid
allocator records so the firmware consistency check can run normally.

Required inputs are the private ROM inventory files, matching SmallROM files,
and the workspace MAME binaries/AS3000 ROM directory. Neo 3.01 uses its older
flat-package flash map and RAM globals; its flash is constructed only in a
fresh temporary NVRAM directory. All runs use disposable state and automatically
remove generated files. This matrix establishes these bounded inputs only;
it does not certify unterminated strings or arbitrarily large lengths.

## File flag mask and set-value matrix

Run the focused A1D0/A1D4 probe with the same private inputs and disposable
ROM setup as the password probe:

```sh
python3 betawise/research/syscalls/file/flag-masks.py
```

Both services accept a mask when `(mask & acceptance_mask) != 0`.
AS3000 3.01 and Neo 3.01 use `0x0D` (bits 0, 2, 3); Neo 3.21 uses `0x1D`
(bits 0, 2, 3, 4). Acceptance does not require that all other bits be zero.
On a valid file, a rejected mask returns -14 from both update and query.

| Tested masks | AS3000 3.01 / Neo 3.01 | Neo 3.21 |
|---|---|---|
| `0`, `2`, `0x20`, `0x40`, `0x80`, `0x80000000`, `0x80000002` | Rejected | Rejected |
| `0x10` | Rejected | Accepted |
| `1`, `4`, `8`, `3`, `6`, `0x0A`, `0x0F`, `0x80000001` | Accepted | Accepted |

Accepted update returns resolved ID 1 for the fixture. `set=1` computes
`flags | mask`; both `set=0` and `set=2` compute `flags & ~mask`.
Only masked bits change, including bits outside the ROM acceptance mask in accepted mixed masks.
For example, initial flags `6`, mask `3`: set 1 produces `7`; set 0 or 2 produces
`4`. Initial flags `0x80000002`, mask `0x80000001`: set 1 produces
`0x80000003`; set 0 or 2 produces `2`.

Query returns 1 when **any** bit of the entire accepted mask intersects the
flags, otherwise 0, and never changes the record. Initial `0x80000002` queried
with `3` returns 1 through bit 1 alone; queried with `0x80000001` it returns 1
through bit 31 alone. Thus the acceptance bits do not limit which bits are
updated or queried. This establishes mechanics, not policy meanings for the
individual flags.

The matrix independently seeds initial flags `6`, `0x80000002`, and
`0xFFFFFFFF` for every mask/set pair. It queries before and after each update,
asserts exact 32-bit flags and signed status, compares all other bytes in both
file/clipboard records, and checks scratch guards and bounded return PC/SP.
Result (2026-12-02): AS3000 3.01, Neo 3.01, and Neo 3.21 each passed 144 updates
and 288 queries (432 updates and 864 queries total). The probes share
`rom_probe.py`; generated firmware/state/logs are temporary and automatically
removed. No screenshots or model inference are involved.

## FileBindState retains caller addresses

A1C4 / slot 113 is a binding operation, not merely a one-time state query.
On success it stores the four caller addresses at record offsets `24`, `28`,
`2C`, and `30`, and immediately writes the current data pointer, logical length,
capacity, and position through nonnull addresses. Subsequent native operations
refresh those variables. NULL arguments clear the corresponding bindings;
a successful call with four NULL outputs explicitly unbinds all four.
`FileClose` only clears the cached current file: it does not unbind outputs.

Use long-lived variables and keep their storage valid until a successful
unbind/rebind. Passing short-lived local variables and then returning while
still bound leaves firmware with addresses into expired storage. The probe
uses persistent guest RAM cells and reuses them only after unbind has returned;
it does not deliberately dereference expired C objects.

```sh
python3 betawise/research/syscalls/file/bind-state.py
python3 betawise/tests/qemu/abi-bridges.py
```

Result (2026-12-02): AS3000 3.01, Neo 3.01, and Neo 3.21 passed:

- Immediate output initialization and exact retained-address checks, with
  independent guards before and after each four-byte output cell.
- Native FileOpen, FileSeek, logical shrink, EOF clamp, allocator relocation,
  and capacity changes; outputs match the live record after every operation.
- FileClose retains bindings; an explicit-ID seek afterward still updates them.
- Failed-ID bind returns NULL without removing existing bindings or changing outputs.
- Four-NULL unbind clears the stored addresses. Reopening, seeking, shrinking,
  and compacting afterward leave reused output cells and guards untouched.
- Rebinding restores updates; restoring saved length returns 1300 and updates
  the length output. All retained payload bytes remain exact throughout.

The disposable fixture has a clipboard and two ordinary files, contiguous
allocations, bounded logical/saved lengths and positions, independent payload
patterns, and explicit capacity/relocation assertions. Output cells live outside
the allocator arena. Native calls use ordered return-PC predicates and bounded
deadlines, with independent SP checks. The shared runner removes generated state.

Original-ROM MAME calls verify the backing-buffer pointer in **D0** on successful
bind/unbind and zero on lookup failure. The separately executed QEMU test uses
production `os3k_abi_bridge.c` with D0-only mock handlers and checks argument
forwarding plus NULL/non-NULL C pointer results for all 18 bridges, including
FileBindState. This validates the SDK's D0-to-A0 adaptation; QEMU mocks are not
used as evidence of firmware binding behavior. The returned pointer is a borrowed
copy: it can become stale after relocation even while the bound data variable
continues to receive the current pointer. It is not a FileInfo_t pointer.

## Saved-length selectors and compaction

```sh
python3 betawise/research/syscalls/file/length-selectors.py
```

The matrix starts from ten **valid** target records `(live, saved, reserved,
capacity)`: `(0,0,0,512)`, `(6,20,0,512)`, `(6,46,512,512)`,
`(6,100,512,512)`, `(512,512,512,512)`, `(600,1300,2000,4096)`,
`(1000,1000,512,1536)`, `(600,1536,1536,1536)`, `(600,1300,800,4096)`,
and `(512,513,0,1024)`. All have `position <= live <= saved <= capacity`
and `reserved <= capacity`, contiguous allocations, and enough free space for
the preserving compaction path. Separate clipboard and neighbor records have
independent payloads and guarded state mirrors.

For each fixture, every row below runs independently, queries saved length,
then restores it. Capacity and bytes throughout the target allocation remain
unchanged by the length selector itself; all four mirrors are checked after
selector and restore. No assertion relies on guessed screen contents.

| Input to FileSetCurrentLength | Successful effect |
|---|---|
| Nonnegative N | Set live to min(N, capacity); raise saved if live exceeds saved; clamp position to live |
| -2 | Set live to saved (capacity-clamped); expose retained bytes; do not undo content edits |
| -3 | Set saved to live; preserve allocation and bytes immediately, but relinquish the former saved extent |
| -4, file cached open | Return 0; no snapshot, compaction, or extent change |
| -4, cache cleared with FileClose | Snapshot live to saved throughout the global table, **including clipboard**; compact; return 0 |
| -5 | Replace reservation with max(live, 512), potentially lowering an existing reservation; live and saved otherwise unchanged |
| -6 | Set live to min(saved, old live + 40), capacity-clamped; clamp position if necessary |
| -1 or tested unknown negative -7 | Unsigned clamp selects capacity; saved rises to capacity |

Reservation is distinct from both logical and saved length. A selector does not
zero or initialize newly exposed bytes. Restoring saved length re-exposes an
extent, not a saved copy: the explicit shrink/overwrite/restore case retains the
new `XY` prefix and the remaining original bytes.

Two independent compaction paths run from fresh copies of every valid fixture:

- With room preflighted and the cache closed, create/delete a temporary 512-byte
  file. This compacts while preserving every original live/saved/reserved extent.
  Subsequent -2 restores the original saved length and exact saved payload.
- Close the cache and call -4. This replaces **all** saved lengths with live
  lengths first, including clipboard 256 -> 200. Subsequent -2 restores only
  the new saved length. Reservations remain unchanged.

Both paths pack allocations to `max(512, round_up(max(saved, reserved), 512))`,
move payloads as needed, and refresh registered pointer/length/capacity/position
variables. Retained bytes through max(saved, reserved) are checked exactly;
bytes beyond that extent have no preservation guarantee after compaction.
All guards, contiguity, arena bounds and extent invariants are checked. Public
free-space after packing equals the vacant arena tail.

| Initial live/saved/reserved/capacity | Preserving packed capacity | Snapshot saved / packed capacity |
|---|---|---|
| 600 / 1300 / 800 / 4096 | 1536 | 600 / 1024 |
| 600 / 1300 / 2000 / 4096 | 2048 | 600 / 2048 |
| 512 / 513 / 0 / 1024 | 1024 | 512 / 512 |
| 0 / 0 / 0 / 512 | 512 | 0 / 512 |

The reservation-dominated case retains the old tail physically despite reducing
saved length; restoring still uses the new saved extent. The preserving route
is qualified here with adequate space. FileCreate's destructive fallback under
pressure is a separate, documented behavior in the
[saved-length investigation](../../memory-allocation/saved-lengths-and-public-compaction.md).
These valid fixtures do not claim that malformed lengths/capacities are safe.

Result (2026-12-02): all three inventoried ROMs passed 100 selector/restore cases,
20 independent compaction paths, and a shrink/overwrite/restore case each.
The shared runner uses disposable flash/RAM and automatically removes generated
state. The probe retains expected fixture parameters and assertions rather than
archiving raw records or payloads.

### Clipboard binding qualification (2026-12-02)

The [modern lifetime probe](../../memory-allocation/README.md#supported-interface-lifetime-matrix-2026-12-02)
adds an exception to the broad phrase "native operations refresh bindings":
`ClipboardResize` invokes allocation/mirror maintenance before overwriting its
own live/saved lengths. In all three ROMs, growing a clipboard from live 200 to
9000 updates relocation/capacity mirrors but leaves its bound live-length cell
at 200. Shrinking to 32 can still leave that cell at 200. Explicitly rebinding
with `FileBindState(FILE_ID_CLIPBOARD, ...)` refreshes it to 32.
The ordinary-file seek/length/compaction assertions above still pass; do not
extend them to an unconditional promise for every clipboard mutator.
