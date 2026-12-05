# Persistent widget and scanner observer

Research prototype, 2026-11-28. Production undo and native-tool guards are unchanged.

## Implementation

`persistent.S` chains the installed architectural A-line exception vector (10,
address 0x28), observing only the public SDK opcodes:

* A2C0: TextEditorHandleMessage.
* A2D0: TextScanDelete.
* A2D4: TextScanInsert.

It remains installed throughout editing and tool dialogs. Each intercepted call
has an entry and an ordinary-return trampoline. Nested calls retain distinct
frames, allowing eventual logging to distinguish an enclosing widget edit from
scanner edits within it. Other syscalls chain unchanged. No vendor entry address,
private AlphaWord A5 offset, ROM signature, firmware lookup-table copy, or malloc
is present in the observer. It does not yet journal edits or rewrite arguments.

Current experimental storage is 324 bytes of code (including an optional native
nested-call test injection), 288 bytes of context/16 nesting frames and a **16 KiB
diagnostic event array**. The latter is fixed trace instrumentation, not an undo
buffer or a proposed production RAM allocation. Trace/depth overflow increments
an error counter and passes the call through without intercepting its return;
tests reject overflow. Production logging would need its own explicit failure
policy. Code is PC-relative and does not depend on A5; this experiment loads it
into reserved RAM, rather than qualifying a flash-resident installation.

## Test oracles and scope

`run.py --persistent` compares the existing 78-case native API fixture with an
unhooked run on AS3000 3.01 and Neo 3.15. It compares D0–D7, A0–A6, SP, SR and
complete captured editor/file/clipboard RAM. An opt-in zero-length delete inside
an observed valid insert explicitly exercises nested entry/return preservation.
Ordinary typing must enter the widget wrapper. A guest CPU store through a
FileBindState pointer must enter neither wrapper: the known negative control.

`ui.py` boots original AlphaWord, SpellCheck Small USA and Thesaurus Small USA on
Neo 3.15. CoWriter is absent. A renamed disposable test applet reserves observer
RAM; it is not found by AlphaWord's CoWriter lookup. The vector remains installed
from before document typing until after the final checkpoint. Every run uses
fresh disposable flash/config/NVRAM. Original vendor image hashes are checked.

This is a **RAM/API coverage experiment**, not LCD rendering acceptance or a claim
that every dialog pixel is correct. Physical matrix keys drive the original
controllers. Explicit expected document bytes determine success; unhooked runs
supply independent exact native descriptor and complete raw file comparisons,
including caret/selection/gap fields. The fixture uses the existing Neo test
addresses for applet/file discovery and idle-state scheduling. These fixture
addresses are not part of the observer or a proposed production implementation.
No screenshots, glyph guesses or model inference are used.

The host monitor samples document bytes at wrapper entries/returns and emulator
frame boundaries. Native modal transitions can temporarily invalidate gap fields;
these samples are recorded as unavailable, never decoded as text or padding.
Stable checkpoints require valid bounds and explicit expected text. An apparent
Find/Replace escape in an early harness was exposed gap-fill bytes while the gap
was invalidated; correcting that oracle removed the false positive. This monitor
is not instruction-by-instruction proof against arbitrary transient raw stores.

## Verified results

Both ROMs passed all 78 native API cases: **156 exact baseline/hooked state
comparisons**, with nested calls exercised and the original vector restored.
The four original AlphaWord workflows passed **13 exact descriptor/raw-file
checkpoint comparisons** against independent unhooked replays. No unbracketed
stable document changes were detected. Each tested replacement produced one
scanner delete and one scanner insert. The typing/clipboard replay used widget
calls without scanner syscall entries. Compact counts and explicit outputs are
in `persistent-results.json`; generated run trees were removed after validation.

## Scenarios

| Original command | Expected result | Observed interception |
| --- | --- | --- |
| Typing, backspace, select-all/delete | `cat dog` → `cat do` → empty | Widget |
| Copy/paste, cut and paste again | `happy` → `happy happy` → empty → `happy happy` | Widget |
| Find/Replace, accept one | `cat cat` → `dog cat` | Scanner delete and insert |
| Spell Check, Edit replacement | `runn` → `running` | Scanner delete and insert |
| Thesaurus, choose synonym and replace | `happy` → `ecstatic` | Scanner delete and insert |

The dictionary workflows use their original interfaces; none is a direct synthetic
scanner replacement masquerading as a tool test. Tool dialog widgets also pass
through the widget observer, so eventual production enrollment must filter by
editor/file. Each tested tool replacement is a pair of top-level scanner calls,
not a single enclosing document-widget edit. Pairing that pair into one undo
transaction remains necessary.

## Reproduction

From the workspace root:

```sh
python3 betawise/research/markdown/scanner-hook/suite.py --output /tmp/persistent-observer-suite
```

This builds the observer, runs the two-ROM API comparison, prepares a disposable
AlphaWord fixture, and runs hooked/unhooked physical-key replays for all four
scenarios. Outputs include raw API states, event traces, native descriptors/files,
logs and machine-readable assertions. Keep generated outputs while investigating
failures; the authored cases and this compact report suffice after validation.

## Remaining integration work

The tested edits have interception points without assuming a private firmware
entry. This does not cover arbitrary buffer stores, every native command, Replace
All, every spell-check mode, error/low-memory paths or other applications. An app
can retain a bound pointer and later write outside either scope. The native API
negative control deliberately demonstrates that limitation.

Undo integration still needs per-editor enrollment, native argument/source capture
with small scratch buffers, suppression of our own journal/format/replay calls,
deduplication of nested edits, replacement grouping, offset/pointer safety when
journal storage moves, and atomic lifecycle/chaining/removal. Interrupt-driven
reentrancy, physical hardware and additional firmware were not qualified. The
observer's dispatcher/return ABI is verified on the two ROMs, not guaranteed for
all future firmware. Production guards should remain until actual journal replay
and native-tool workflows pass together.
