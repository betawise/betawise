# Standalone editing options

Research: 2026-11-21. No prototype behavior changed for this investigation.

## Native drawing constraints

Original Neo 3.15 ROM character renderer `421A82` reads a glyph width from
the font width table (or its fixed width) and passes that width to bitmap
drawing at `4205DE`. The ordinary bitmap path reaches `4206F4`: for example,
`420780..42078E` preserves pixels outside the destination mask, clears pixels
inside it, then inserts the masked source. This is opaque replacement within
the glyph rectangle, not transparent OR. Selection takes a separate inverted
source raster path.

There is no independent drawing width and zero advance in the native font
descriptor. A width-zero glyph therefore cannot supply a visible first pass
for an overlapping bold character. This conclusion is from original-code
inspection, not a new emulator pixel regression. A custom renderer could use
OR explicitly, synthesize bold and underline, and select more than four fonts.

## Candidate cores

These candidates apply to replacing the native widget itself. The updated
recommendation below first keeps the native widget and replaces only application
ownership/controllers.

* **stb_textedit** is the best small C candidate. The caller owns storage,
  rendering, widths and wrapping; the core handles navigation, selection,
  insertion/deletion and bounded undo/redo. It performs no runtime allocations.
  Formatting commands, style history and Markdown serialization would be ours.
  Its author cautions about large texts and limited undo; Neo file sizes and
  software floating-point layout costs need measurement before adoption.
  Source: <https://raw.githubusercontent.com/nothings/stb/master/stb_textedit.h>.
* **Hermes PAIGE** is a much fuller rich-text engine with LGPL-2.1 licensing,
  but should not be described as a ready bare-metal C library. Its current
  CMake build requests C++17, includes C++ import/export code, and selects
  desktop platform and memory implementations. Neo drawing and allocation
  adaptation are unproven. Sources:
  <https://github.com/nmatavka/Hermes-Paige>,
  <https://github.com/nmatavka/Hermes-Paige/blob/main/CMakeLists.txt>.
* **Nuklear** is ANSI C with a caller-provided rendering backend and fixed-memory
  options, but is a GUI toolkit and its stock text editor is plain text. It
  adds more surrounding machinery than directly using an editing core.
  Source: <https://github.com/Immediate-Mode-UI/Nuklear>.

## Architecture choices

The present inline prototype accesses private AlphaWord editor state. Native
Copy and deletion skipping hidden source are established; an end-to-end USB
Send result is **not established by this investigation**. Export correctness
must be demonstrated rather than inferred from those other scanner users.

Three paths remain: preserve literal Markdown in AlphaWord with a separate
preview; own a native TextEditor instance in an applet with explicit document
and export ownership; or use a custom renderer and a core such as stb_textedit.
Owning a native editor avoids borrowing AlphaWord's private structure, but
retains native rendering constraints. Custom editing permits arbitrary faces
and sizes but requires style-aware layout and source/display position mapping.

Betawise could share bitmap glyph measurement/drawing, styled runs, wrapping
and viewport support between the Bible reader and Markdown viewer/editor.
Document syntax, editing transactions and file serialization should remain
separate consumers of those primitives.

## Updated architecture recommendation (2026-11-27)

For integrated undo, rich editing and controlled export, prefer a standalone
writer applet using the native `TextEditor`/scanner APIs. Keep AlphaWord installed
as a fallback during development. This is an application replacement, not an
initial rewrite of the ROM editor, layout engine or keyboard navigation.

The companion is already 27,244 bytes of applet ROM, about 1,244 static RAM bytes
and roughly 1,100 production C lines. Most of that is the formatter, source/token
handling, typing transformations and journal; much remains useful in an owned
editor. A standalone shell does not make that code disappear. Adding file/UI and
tool controllers may initially make the applet larger. There is no measured
finished standalone size. The inspected AlphaWord applet is 106,684 bytes and
still delegates its low-level editor to the OS; full feature parity is a separate
and much larger goal than a useful first writer.

AlphaWord's Find/Replace, spell-check and thesaurus controllers call scanner
mutation APIs themselves. Owning those controllers would let us bracket their
mutations with our journal directly. The native widget still has no detailed
change notification; we must own entry points and transaction boundaries. Native
editing, rendering, navigation and clipboard/transfer primitives can be reused;
complete AlphaWord file/workspace UI, search options, dictionary interactions,
recovery policy and host handoff do not appear automatically.

The architectural A-line observer does **not** move the native lookup routine or
syscall table to RAM. The live vector entry is RAM; the original dispatcher/table
remain in firmware. Recognized calls can be intercepted while all others chain
to that original dispatcher. Multiple wrappers can chain dynamically without
flash writes or a RAM copy of the full table, but safe unlinking, applet lifetime
and critical mutable chain state still need a cooperative protocol. This does
not remove the companion's separate private AlphaWord A5 and native incremental-
layout dependencies.

The owned-widget path avoids the AlphaWord-private context and global hook
dependencies. It retains native font/style limits, control-token mapping and
public-API layout/performance constraints. In particular, current fast viewport
restoration uses a qualified private native helper; equivalent public-API-only
performance must be measured, not assumed to transfer automatically. A true
semantic rich-text document and arbitrary font sizes would be additional work.

First decision gate: a small owned-editor slice with journal undo/redo, current
Markdown/typing assistance, correct selection/cursor restoration and large-file
performance using public APIs. Then add file/export and tool controllers in
explicit stages. Avoid committing to complete AlphaWord parity or a custom
renderer until requirements force it. Keep the companion as a bounded comparison,
not an expanding transparent patch of every AlphaWord mutation path.

A lower-effort companion compromise is a deliberate **history barrier** before
allowing native replacement tools: remove/commit companion history, invalidate
caches, let the tool operate, then initialize fresh history. This is a proposal
requiring tests, not implemented behavior. It would preserve native tool UI but
would not undo those operations; cancellation could also lose earlier history
without a reliable completion notification. It is reasonable only if that weaker
undo contract is acceptable. It does not meet the goal of coherent undo across
typing, Find/Replace and dictionary replacements.
