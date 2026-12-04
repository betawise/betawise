# AlphaWord Find/Replace field implementation

Static investigation, 2026-11-30. This establishes implementation from original
instructions; it is not a new emulator/UI acceptance run. No screenshots or
model vision were used.

Original Neo AlphaWord image: `Ghidra/Alphasmart Neo/SmartApplets/alphawordplus.os3kapp`.
SHA-256: `a8ae516734a0e0b2e19d51ffb7dff3893074ca733fa40207cbff7ead1433f29e`.
Recreate the bounded disassembly locally; the output is disposable:

```sh
m68k-linux-gnu-objdump -D -b binary -m m68k --start-address=0xc3ca --stop-address=0xf500 "Ghidra/Alphasmart Neo/SmartApplets/alphawordplus.os3kapp" > /tmp/find-replace-fields.dis
```
All addresses below are file offsets in this image, not firmware entry addresses.

## Result

The Find/Replace query and replacement fields are AlphaWord-local single-line
buffer editors. They do not instantiate the file-backed ROM TextEditor, a text
viewer, TextBox, or the Neo FontDialog engine. AlphaWord owns their editing,
horizontal scrolling, and brackets/overflow indicators. It calls ordinary ROM
cursor/character, keyboard conversion, memory-copy and file-read services.

## Setup and state

The modal controller at C3CA builds two 14-byte descriptors on its stack, then
three four-byte checkbox records. The first field uses row 1, bracket column 14;
the second row 2, bracket column 14. Both maximum lengths are 100 bytes.
Their buffer pointers are search-state +104 and +312; byte lengths are copied
from +207 and +415. Focus states 5 and 6 invoke EE6A with the corresponding
record (C502–C50C); states 7–9 invoke checkbox handling at F480. AlphaWord's
outer controller handles movement between fields/options and commit/cancel.

| Descriptor offset | Meaning |
| --- | --- |
| +0 | Initialization/redraw-only flag (nonzero skips input and returns FF) |
| +1 | One-based row |
| +2 | Left bracket column |
| +3 | Not established for text fields |
| +4 | Writable character-buffer pointer (32-bit) |
| +8 | Current byte length |
| +9 | Maximum byte length |
| +10 | Absolute caret byte index |
| +11 | First visible byte index |
| +12 | Visible text capacity |
| +13 | Redraw-needed flag |

EE6A initializes scroll to zero and capacity to `min(39 - bracket_column,
max_length)`: these fields display 25 text cells. It initially places the caret
at `min(length, capacity)`, rather than always at the end of a long value.
These are the legacy 40-column coordinates; they are not NeoFontTerminal's
44-column grid.

## Event loop and editing

EE6A positions the cursor each iteration at
`(row, bracket_column + 1 + caret - first_visible)`, with visibility 0F,
then calls the applet keyboard helper at DE62. Its local helpers are:

| File offset | Operation |
| --- | --- |
| EFC6 | Delete, Backspace, Clear File |
| F110 | Home, End, Left, Right |
| F1EC | Character insertion and Ctrl/Cmd+V paste |
| F37C | Clear and redraw one field |

F110 implements scrolling explicitly: Right increments just the caret while it
fits, then increments both caret and first-visible index at the right edge;
Left performs the inverse at the left edge. Home sets both to zero. End sets
caret to length and scroll to `max(0, length-capacity)`.

EFC6 shifts bytes left for Delete/Backspace and updates length/caret/scroll.
Clear File sets length, caret and scroll to zero and writes a NUL terminator.
F1EC shifts the suffix right, inserts a converted byte, updates the NUL and
length, and advances caret/scroll. Ctrl/Cmd+V reads file ID 3 (the clipboard),
bounded by the remaining field capacity, into the insertion point. This path
uses direct buffer manipulation, not TextScanInsert or TextEditorHandleMessage.
The input loop returns navigation/action keys to the outer dialog controller;
it does not give the field the whole document editor's key behavior.

## Drawing

F37C calls ClearLine (A020), SetCursor (A004), and PutChar (A010).
It draws `[` when first-visible is zero, otherwise `<`, followed by the visible
buffer bytes. At the fixed right boundary it draws `>` if more text remains,
otherwise `]`. The active caret is positioned separately by EE6A. A dirty flag
requests this redraw after edits or viewport shifts; movement inside the
existing viewport only needs the next cursor-position update.

Thus a one-line viewport is an accurate behavioral description, but the
implementation is a separate small AlphaWord input widget, with no document
layout, wrapping, or file-backed editor context.
