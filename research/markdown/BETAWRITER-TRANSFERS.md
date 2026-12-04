# BetaWriter USB Send and System/updater integration

Later Markdown builds and regressions are recorded in
[Markdown acceptance](BETAWRITER-MARKDOWN.md). The hashes below identify the
earlier transfer-only build.

2026-11-30. Implementation following the native-editor
[replacement plan](WRITER-REPLACEMENT-PLAN.md). Source and build commands:
[BetaWriter](../../applets/BetaWriter/README.md).

The USB adapter is applet-owned state around public ROM
`TextEditorTransferInit` and `TextEditorTransferHandleMessage`. It contains no
controller driver, interrupt/vector changes, CoWriter state or A-line shim.
The ROM retains USB enumeration, HID conversion, transfer speed and queues.

## Implemented behavior

- Attach saves the current native editor and initializes a 124-byte transfer
  descriptor. All supported full 300xx codes, including busy variants, reach
  the native state machine. Ordinary host keys return the native passthrough
  reply; they do not edit the source document.
- Send obtains converted source through the ROM scanner. Caller output capacity,
  native chunk policy, continuation/draining and cancellation replies are retained.
  The USB screen distinguishes connected, sending and suspended states.
- Source switching accepts Ctrl+File and the original PC/Mac modifier forms.
  A consumed File-key release is suppressed too. Switching while sending is
  refused, preserving the active scan and its document identity.
- Suspend/resume and suspended-key wake requests retain native reply policy.
  Detach accepts a null request. Unsupported Get Utility/direct-app callbacks
  release/reject the handler with no output; Manager uses System instead.
- Header flag `0x40` enables the ROM's File-key-tag resolution for normal
  numbered Manager reads/writes. Raw file operations remain indexed. This
  distinction is tested with File 1 at index 9 and an unbound archive at index 1.
- Focus/transport boundaries capture IDs and raw workspace fingerprints. Before
  resuming normal idle/key/character/refresh handling, changed bindings/content
  invalidate cached editor descriptors before any save or gap operation.
  Validation then rejects unsupported restored bytes without modifying them.
- Native resource metadata and 12-byte settings requests expose maximum content
  size (`0102/1010`), cursor style (`0103/100F`) and password protection
  (`0103/8002`). Enumeration terminates with type zero. Exact lookup, range and
  length validation, supported writes and unknown-request rejection are tested.
  Lowering maximum size excludes gap bytes and never truncates current content.
  Values live in native applet RAM; replacement-install persistence is unqualified.
- The ROM's existing System/updater implements content and attribute transfer.
  No second file protocol/parser was added to the applet. Per-file reservations,
  passwords and tags travel through its attribute service. Default reservation
  setting `1011`, password administration and show-marks records are not yet
  advertised by BetaWriter.

The header resource offset is an absolute flash-relative linker symbol, not a
RAM pointer needing rebasing. Both private FF60 and production A000 builds have
flags `FF0000C0` and a valid on-image resource stream.

## Evidence boundary

These tests execute the real Neo 3.21 ROM in disposable MAME sessions. USB
callback fixtures invoke BetaWriter's compiled callback with native 20-byte
requests. System/updater fixtures submit independently constructed checksummed
protocol buffers to ROM dispatcher `410C82` and block receiver `412B20`, after
its initializer `412C82`. These private addresses are **test-only**, not applet
implementation dependencies. The 400xx applet Get Utility interface is not
used to emulate Manager.

CPU registers and 4 KiB of kernel-stack/scratch RAM are preserved around
injected calls, outside the file heap and applet data. Requests, replies,
converted chunks, serialized settings, native file records and raw LCD RAM
remain in each output directory. Explicit expected text and selection geometry,
the canonical local reader and exact bitmap comparator are the screen oracle.
Cursor geometry is checked before the normal hide API and three identical RAM
samples. Unknown glyphs, bitmap differences and deadlines fail acceptance.

This is callback and firmware-protocol qualification. It does **not** establish
USB packet-link/controller behavior, HID reports reaching a PC/Mac application,
actual desktop NEO Manager interoperability, or physical cable/speed/wakeup
behavior. No desktop Manager session or physical device was used. The plan's
packet-peer, actual Manager and physical USB release gates remain open.

## Builds and reproduction

Both final images are 11,872 bytes and request 3,512 bytes static RAM:

| Identity | SHA-256 |
| --- | --- |
| A000 | `1676f46f6f99a58be25fb3aa3c87ffa3fedd39a41b523d73d56bc792c1f0be48` |
| FF60 | `6d8c885159275d8d0852c05398d79a84b6ad9960dbc6fa32c688878dd01065ec` |

From the workspace root, build once before parallel test runs:

```sh
make -C betawise/applets/BetaWriter PRODUCTION=1
make -C betawise/applets/BetaWriter
python3 betawise/tests/mame/asneo/check-writer.py --no-build --case usb --output /tmp/betawriter-usb-new
python3 betawise/tests/mame/asneo/check-writer.py --no-build --case settings --output /tmp/betawriter-settings-new
python3 betawise/tests/mame/asneo/check-writer.py --no-build --case manager --output /tmp/betawriter-manager-new
```

Repeat with `--private` for FF60 beside original AlphaWord. Existing foundation,
files, memory, protected and viewport cases exercise the editor/controller
regressions. Final evidence root: `/tmp/betawriter-usb-manager-final/`.

| Suite | A000 checkpoints | FF60 checkpoints |
| --- | ---: | ---: |
| Editor foundation | 18 | 18 |
| File operations | 18 | — |
| Low-memory/recovery preservation | 7 | — |
| Passwords/unsupported documents | 10 | — |
| Native scrolling/wrapping | 8 | — |
| USB callback state machine | 18 | 18 |
| Native settings callbacks | 8 | 8 |
| System/updater protocol | 9 | 9 |

The production USB continuation case is in `usb-continuation`; an earlier
16-checkpoint USB run remains in `usb`. Count the expanded run once. The full
matrix totals 149 screen/source checkpoints, plus callback/protocol assertions.
The USB case verifies positive multi-chunk continuation as well as cancellation.
The Manager case exercises all eight numbered reads, fragmented replacement
upload, re-retrieval and subsequent editing; settings export and application;
attribute/password/reservation transfer; and rejection of an opaque raw restore
before editing, with another document and the archive still usable.

## Remaining qualification

Manager and keyboard transport release gates above remain mandatory. Unicode
or language-table conversion, large multi-block transfers, every font, selected
ranges, physical modifier interpretation, suspend wake authorization and send
speed settings need broader transport coverage. Real installation/update must
still preserve the A000 directory and attributes. The earlier in-place
adoption fixture is not an installer. See [foundation limitations](WRITER-FOUNDATION.md).
