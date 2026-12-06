# Derive the Neo cursor structure from SetCursor

Research and SDK integration, 2026-12-06. Production `os3k_display.c` now uses
the 18-byte unchecked helper described below instead of fixed address `5C68`.
No supported cursor-structure getter was found in the inspected API; logical
GetCursorPos is not a getter for the bitmap cursor/font structure.

Rather than a ROM-version/language table, `cursor-resolver.c` follows the live
A-line vector at `28`, validates the dispatcher, reads its table pointer at
handler+14, and follows slot 1 (A004/SetCursor). All six pinned Neo images use:

```asm
; offsets from SetCursor
+0:   movem.l ..., -(sp)         ; 48e7 2318
+4:   movea.l #cursor,a3         ; 267c; cursor immediate at +6
+18:  movea.l (a3),a4            ; font pointer at cursor+0
+68:  move.w d0,(cursor+10).l    ; x destination immediate at +70
+92:  move.w d0,(cursor+12).l    ; y destination immediate at +94
```

The prototype also validates row/column loads, ROM/RAM address bounds and
alignment, and the explicit x/y destination addresses. It returns zero for
unrecognized code. It performs no ROM-wide scan and no cursor operation to
discover the address. The table below is test evidence, not resolver input.

| Image | SetCursor | Discovered cursor |
|---|---|---|
| Neo 3.01 | 5D11EC | 5712 |
| Neo 3.2 | 5D11EC | 5712 |
| Neo 3.4 | 4218D0 | 5726 |
| Neo 3.7 | 4218E8 | 5726 |
| Neo 3.8 SC | 421EB2 | 579C |
| Neo 3.15 | 42216C | 5C68 |
| AS3000 | 4CD826 | Rejected |

This accommodates an unseen revision/language retaining the recognized code
and field layout, even with different ROM and RAM addresses. It is not a vendor
guarantee about every private field or future code shape. An unknown shape must
disable the dependent custom console path or report unsupported firmware;
falling back to `5C68` would defeat the checks. Discovery does not fix 3.4's
SetCursorMode resetting the font, or supply its missing small-font service.

## Reproduce and size

```sh
python3 betawise/research/syscalls/display/rasterop-discovery/check-cursor-resolver.py --mame
```

Inputs are the original images pinned by `intermediate-roms.json` and
`research/abi-audit/rom-inventory.json`; existing OS3K/Linux m68k toolchains,
QEMU and workspace MAME builds are required. The script hash-checks inputs and
uses disposable embedded copies/flash/RAM. Generated files are temporary.

The actual OS3K `-Os` native object passes all seven QEMU image tests, including
opcode/address mutations, invalid pointers, and a synthetic cursor relocation
to `1234` with matching field destinations. Live MAME discovery passes on all
seven images. Neo tests call native SetCursor in hide mode, observe its return,
record three identical LCD RAM/flag samples and verify x/y against native font
metrics/origins, then restore the original cursor mode. No visual inference or
screen-content claim is involved.

With unused sections removed, discovery from an already resolved SetCursor
pointer is **150 ROM bytes**; the complete checked path from the live handler
is **300 ROM bytes**. Both have zero data/BSS. A cached pointer would cost an
additional four RAM bytes. The decoder is forced inline to avoid the SDK's
default A5-relative internal-call machinery in this standalone native probe.

## Smaller alternatives

`cursor-small.S` separates pointer following from defensive decoding:

| Variant | Bytes | Checks |
|---|---:|---|
| Four loads and return, live vector or handler argument | 18 | None; requires Neo dispatcher/SetCursor shape |
| Same plus SetCursor prologue and immediate-load opcode | 38 | `48E72318` at +0, `267C` at +4 |
| Original C path from handler argument | 300 | Dispatcher, pointers/bounds/alignment, field stores and code shape |

Thus 282 of the original 300 bytes are validation and associated compiler
bookkeeping relative to the equivalent unchecked handler-argument path.
Reading the immediate from a supplied SetCursor argument alone needs 10 bytes,
or 6 if its address is already in A0. The four live-vector loads are:

```asm
movea.l 0x28.w,a0     ; A-line handler
movea.l 14(a0),a0     ; syscall table
movea.l 4(a0),a0      ; SetCursor, slot 1
move.l  6(a0),d0      ; embedded cursor pointer
rts
```

Reproduce with `check-cursor-resolver.py --small`. Both assembly variants pass
the same live geometry test on all six Neo images; the 38-byte variant also
rejects AS3000. These small variants assume a valid dispatcher/table before
dereferencing it. The 38-byte check detects a changed SetCursor introduction,
but does not establish x/y field offsets or make arbitrary firmware safe.
The 18-byte live-vector form is now integrated in `os3k/syscall.c` through
the private `DEFINE_ROM_EMBEDDED_LONG(index, offset, name)` macro. This emits
a separately collected function section, so native-only applets do not retain
it. The terminal calls it only on its Neo bitmap-font path, uses the result
locally and adds no persistent pointer/cache. The result is an integer in D0,
avoiding a C pointer-return ABI assumption. The 38/300-byte forms remain research
alternatives. This does not establish full terminal support for older ROMs.

`check-cursor-resolver.py --sdk` compiles the production helper, asserts its
exact 18 bytes, and runs the live geometry test on all six pinned Neo images.
`python3 betawise/tests/mame/asneo/check.py` tests current terminal integration
with deterministic LCD/cursor assertions and disposable flash/RAM.

Integration validation passed the SDK helper on six ROMs and the complete
default Neo regression, including scrolling, cursor geometry, native editing,
history/completion, interrupts/modes and Logo text/graphics. Generated session
records were removed after verification; the procedures above reproduce them.
