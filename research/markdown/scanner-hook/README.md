# Firmware-independent scanner interception: observer proof

2026-11-27. **A pre/post interception point is demonstrated on AS3000 3.01 and
Neo 3.15. This does not yet record undo or enable native replacement tools.**

## Mechanism

These 68000 systems dispatch A-line syscalls through architectural exception
vector 10 at address `0x28`. The observer reads the installed handler dynamically,
recognizes the SDK's stable `TextScanDelete` / `TextScanInsert` opcodes A2D0/A2D4,
and chains all calls to that handler. It does not store a firmware handler/table
address, scan ROM signatures, or patch firmware instructions.

OS3K's observed calling convention drops the six-byte exception frame and enters
the service using the original ordinary return stack. Replacing that return
address permits a post-call callback, including failed calls. The prototype
preserves live status flags and registers before chaining and after service
return; non-target calls pass through. The original return address is restored
without changing the caller's argument stack.

`observer.S` is PC-relative within its test-owned RAM image. Its single active
record suppresses nested target observations; a zero-length nested delete
exercises that path on the fixture's valid writable file. Injection is deliberately
skipped for read-only/invalid-file error tests. A first probe that also injected
into the deliberately invalid-file case hung; that overreaching test injection
was corrected. The native outer error calls themselves remain observed and
compared with baseline.

The **observer** has no fixed vendor ROM/RAM offsets. The reused native API
fixture does have firmware-specific setup addresses, just like the existing SDK
ABI tests. It supplies disposable synthetic file records and is not an applet
installation implementation. Hook installation/restoration in this probe occurs
while MAME is paused between guest execution frames; atomic on-device lifecycle
installation is not claimed tested.

## Verified result

Four disposable MAME runs compare baseline and hooked execution on each ROM:

* 78 native text cases per ROM, **156 state comparisons** total.
* All observed D0–D7, A0–A6, SP and SR values match the unhooked run exactly.
* Complete captured editor/output RAM and file/clipboard buffers match exactly.
* Seven target calls have seven post-call returns per ROM, covering successful,
  read-only and invalid-file cases; four nested calls are suppressed per ROM.
* Active observer state returns to zero and the prior exception vector is restored.

These are RAM/register API tests, not screen-rendering acceptance tests. No LCD
screenshots or model inference are used. Native AlphaWord replacement helpers
were separately traced calling these public primitives; full Find/Replace,
spell-check and thesaurus workflows with undo are not qualified by this observer.
Neo 3.01 and physical hardware were not executed here, so this is not a universal
all-firmware compatibility claim.

## Coverage boundary and a generic editor service

The additional cases explicitly check native `TextEditorHandleMessage(MSG_CHAR)`
editing, `FileBindState` with four NULL output registrations, and a guest CPU byte
store through the returned pointer. Typing and the raw store change the expected
text without entering either scanner syscall. Baseline and hooked registers and
buffers still match. Scanner interception alone therefore cannot implement
complete undo for native editors.

A service could hook widget entry points as well as scanner calls without being
named CoWriter: those APIs supply the editor descriptor directly. This could
avoid AlphaWord's private A5 descriptor lookup. It still needs an explicit
per-editor enrollment policy, file-level mutation coverage, transaction grouping,
and lifecycle handling. Flash-resident handler code with mutable RAM chain/context
pointers is plausible; the current RAM observer does not qualify that installation.

AlphaWord's original applet image contains direct calls to its public FileBindState
stub at image offset 0x12e54, including call sites 0x406a, 0x7bd6, 0x7ccc, 0x8fee,
0x98a8 and 0xdd48. They pass NULL output registrations and consume or cache the
returned pointer. The zero persistent binding fields documented in `../file-bindings/`
do not establish that AlphaWord never obtains a pointer. A binding request carries
no read/write intent or release notification: invalidating history once on bind
cannot cover later stores through a retained pointer. Native internal calls can
also bypass an A-line observer.

BibleWise illustrates why automatic enrollment by editable descriptor is unsafe.
Its reader owns an editable native descriptor for font replacement, suppresses
user edits itself, and directly changes region/glyph bytes through FileBindState.
The current reader does not call the writer's absolute 0x42b5d0 layout helper;
that was an older reader experiment. It does use private native refresh selectors
and updates its owned caret/viewport descriptor fields. These distinctions do not
make either app wholly dependent on documented APIs.

## Reproduce

From the workspace root, with the original inventoried ROMs and MAME binaries:

```sh
python3 betawise/research/markdown/scanner-hook/run.py --output /tmp/scanner-hook-proof
```

The runner uses current SDK headers/stubs and the maintained native text fixture.
Original ROM hashes must match `research/abi-audit/rom-inventory.json`. Each run
retains raw JSONL state, generated Lua, binaries and logs. Historical generated output was removed after validation. The maintained
runner and native fixture regenerate it; no retained output archive is required.

## What remains for undo integration

A-line interception is global, rather than a registered OS extension. Before it
can replace the guards in the selected journal implementation:

1. Install atomically; switch to our applet context for C callbacks and restore
   the interrupted context. Limit logging to the intended editable file/descriptor.
2. Preserve/chains other installed observers, handle ownership changes, focus,
   reset and applet removal, and never leave a dangling vector or trampoline.
3. Suppress our own journal/replay calls while handling genuine nested calls.
4. Capture actual deleted/inserted source ranges, including hidden/protected
   filtering and encoded versus plain input. Metadata insertion must not stale
   the caller's scanner offsets or borrowed pointers.
5. Commit only successful changes, roll back journal preparation on failure,
   and pair delete+insert as one replacement transaction. Define replace-all
   grouping and behavior when the command exceeds the retained-history budget.
6. Test full native tool workflows, cancel/error/low-memory paths, native file
   switching and power/lifecycle cases, plus measure global dispatch overhead.

Thus the earlier absence of a supported replacement callback is not proof that
interception is impossible. The architectural exception vector provides a viable
mechanism without firmware entry addresses; safe journal integration is additional
work. The production applet deliberately keeps its guards until that work passes.

## Persistent widget + scanner follow-up

The [persistent observer prototype](PERSISTENT.md) also intercepts the public
widget message syscall throughout editing, with nested pre/post records and
original AlphaWord/dictionary key replays. See that report for coverage and limits.
