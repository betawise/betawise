# AlphaWord Plus thesaurus storage

Static inspection, 2026-12-05, of the inventoried Neo AlphaWord Plus image:
`Ghidra/Alphasmart Neo/SmartApplets/alphawordplus.os3kapp`, SHA-256
`a8ae516734a0e0b2e19d51ffb7dff3893074ca733fa40207cbff7ead1433f29e`.
The inventory identifies the same image in the NEO Manager 3.9.3 package.
Offsets below are image-relative; A5 offsets refer to AlphaWord's own RAM,
not the provider's A5 or the shared firmware dialog tables.

## Findings

AlphaWord uses its own A5 RAM for both category records and related-word text.
It does not require BetaWriter's large, separately cached label/pointer arrays.

| Storage | Location | Evidence |
| --- | --- | --- |
| Packed category labels, then related-word list | A5 + 0x3FE, capacity 0x515 (1,301 bytes) | Category renderer 0x10254–0x1034A; related-word calls 0x10562–0x10582 and 0x10DCC–0x10DEC |
| First group array | A5 + 0xBC2, 20 ten-byte records | Controller 0xFE7E–0xFE86 supplies the base; lookup 0x100D8–0x10104 requests 20 records and writes count at base + 200 |
| Second group array | Same base + 202, 200 bytes before count at +402 | Controller initialization 0xFE88–0xFE94; category renderer 0x10AD4–0x10B04 indexes ten-byte records from +202 |
| Selected group records and flags | Same base +404 through +426 | Selected record copy 0x1049A–0x104BC; related-word calls use records at +404 and +416 |
| Provider identity | A5 + 0xD6E | Initialization 0x11AFE–0x11B16; request wrappers 0x11B24–0x11CD4 |

The two group arrays, their counts and selected records/flags occupy the
428-byte aligned span from A5 + 0xBC2 up to the provider identity at +0xD6E.
This is category/controller working state, not a full accounting of AlphaWord's
UI state or total RAM. The preceding general query/editor state is separate.

For category display, AlphaWord packs headword bytes and a word-class suffix
into the 1,301-byte area, then calls ordinary `DialogAddItem` with pointers and
lengths into it. It advances a used-byte count and decreases remaining capacity.
There is no corresponding 64-by-66-byte fixed-stride label cache in this path.
The dialog builder maintains the item table in firmware-owned RAM. Its syscall
stub is at image +0x12DEC (A0F4), reached from +0x10328.

For synonyms and antonyms, the same text area is reused. The calls pass capacity
1,301, destination A5 +0x3FE, a stack-local word-count output, and delimiter 10
(newline) to wrapper +0x11C4C. That wrapper sends selector 5 through the installed
provider. The caller locates individual lines and adds them to the ordinary
ROM dialog rather than retaining a private 128-pointer choice array.

These are static dataflow findings, not a new emulator or hardware acceptance
run. In particular, the observed 20-record lookup capacity should not become a
BetaWriter limit: the existing resource audit found up to 39 matching groups.
Likewise, the related-list audit found up to 965 bytes in the six inventoried
editions, which fits AlphaWord's 1,301-byte buffer but exceeds the 896-byte
`BorrowForegroundStorage` span. A direct substitution of that smaller span
would therefore need a different retrieval/storage strategy.

## Reproduce

From the workspace root:

```sh
sha256sum 'Ghidra/Alphasmart Neo/SmartApplets/alphawordplus.os3kapp'
m68k-linux-gnu-objdump -D -b binary -m m68k:68000 --start-address=0xfe3e --stop-address=0x10630 'Ghidra/Alphasmart Neo/SmartApplets/alphawordplus.os3kapp'
m68k-linux-gnu-objdump -D -b binary -m m68k:68000 --start-address=0x10a72 --stop-address=0x10e50 'Ghidra/Alphasmart Neo/SmartApplets/alphawordplus.os3kapp'
m68k-linux-gnu-objdump -D -b binary -m m68k:68000 --start-address=0x11afe --stop-address=0x11cd6 'Ghidra/Alphasmart Neo/SmartApplets/alphawordplus.os3kapp'
```

PC-relative vendor calls commonly use `moveal #displacement,a0` followed by
`jsr pc@(call_address,a0:l)`. Add the signed displacement to the displayed call
address to resolve the wrapper or public syscall stub. The provider request
packing is independently documented in [dictionary services](../dictionaries/README.md).
