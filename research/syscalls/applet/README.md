# Applet lifecycle, dispatch, and image headers

## Scope

Messages, `AppletHeader_t`, and applet identity/lookup services, particularly slots 139–145.

Caller contracts remain in [`os3k_applet.h`](../../../os3k/os3k_applet.h). This page records
**evidence and confidence**, not a duplicate normative API reference. No new
reverse-engineering claims are inferred from the documentation reorganization.

## Findings and open questions

| Finding | Status and evidence |
|---|---|
| Applet identity context is separate from foreground/A5/file folder | Ghidra traces and controlled descriptor fixtures in historical AS3000 3.01/Neo 3.15 MAME probes. |
| Select accepts an index only when its status word is zero | ROM branches and return/unchanged-context probes; index zero is ambiguous as a return value. |
| Message parameter widths and header offsets | ROM dispatch sites, manufacturer headers, linker/startup layout, and compiled ABI assertions. |
| `MSG_SETFOCUS` parameter | Entry offset seen at a traced site; header now treats it as opaque rather than promising that interpretation universally. |
| USB messages and reply codes | Neo 3.15 keyboard/direct callback layouts and scoped replies are mapped in [native USB](../../usb/native-usb.md), including shipped AlphaWord/AlphaQuiz/KeyWords/MathFacts callers. Four native direct-dispatch cases pass; full enumeration/cable behavior and other ROMs remain unqualified. |
| Header trailing words | Betawise emits 0/1/2; their firmware policy meaning is not established. Preserve the initializer. |

Historical AS3000 3.01 table/status bases: D82 / 344E. Neo 3.15: E0A / 34DE.
The identity cache uses 3560 / 35F0 in the original fixtures. Native Neo MAME
boot lacked a usable system descriptor in some runs, so controlled RAM headers
were seeded. These checks are not full applet installation/launch tests.

Whether kill-focus prevents every outstanding timer/UART callback remains an
open lifecycle question. The inherited-A5 finding does not prove either that
callbacks continue after focus loss or that the firmware cancels them correctly.

## Tests and reproduction

The [legacy applet group](../coverage/README.md) now checks identity selection,
rejection/clear, prefix/ID/name lookup, synthetic message forwarding, and printer
dialog cancellation on both live ROMs. Shared resource and dispatch-mask checks
remain in the IrDA integration fixture. These do not certify full installation,
USB lifecycle, or callback cancellation after focus loss.

The maintained combined runner, executed from the workspace root, is:

```sh
python3 betawise/research/abi-audit/run.py /tmp/os3k-syscall-validation
```

Only the cases explicitly described here are covered; running that command is
not blanket certification of this entire subsystem. The shared
[ROM inventory](../../abi-audit/rom-inventory.json),
[slot table](../../abi-audit/slots.tsv), and
[ABI audit](../../abi-audit/README.md) define firmware/ABI scope.

## Additional investigation details

These observations retain their original firmware and test scope; tentative
interpretations are not additional API guarantees.

The entry point returns void. Use the status output for the reply requested
by the message. Write zero for ordinary events handled without a special
reply. The status word can contain a previous value on entry.
For Neo 3.15, see the [native USB callback contracts](../../usb/native-usb.md)
and `UsbRequest_t` in the header. Keyboard and direct replies are distinct;
these messages do not expose descriptors or arbitrary endpoint selection.

Applet gains focus. param is an opaque launch value, observed as the entry
offset. Reply zero for ordinary handling.

The original opaque USB declarations are now named keyboard callbacks on Neo
3.15, with the separate direct binary `400xx` family documented alongside them.
The older AS3000 and Neo 3.01 message contracts were not newly qualified.

0x88, three trailing words. Betawise emits 0, 1, 2. Their ROM semantics are unresolved.

## Slots 152–156 and 158–161: masks and resources

The 32-word mask array is at AS 344E / Neo 3.15 34DE. Getter/set-system-bit/
clear-all have no bounds checks. Context-lock add/remove accept targets 1–31
and use bit `1 << current identity`, sourced from AS 3552 / Neo35E2's low byte.
They do not register message subscriptions or switch A5. Native disable UI
uses bit zero and the string “This SmartApplet has been disabled.” Other bits
retain their context-lock interpretation; not every lifecycle consumer was tested.

Slot 158 resolves header offset 0C as a resource-stream pointer. The existing
header member settingsOffset is retained for source compatibility, with its
meaning clarified. The pointer return is in D0 only, now bridged in
os3k_abi_bridge.c. The six-byte resource header is type/id/length, all 16-bit,
followed by payload and even padding. Type zero terminates searching.

159 does not advance on length zero; 160 and successful 161 do advance by six.
The odd-length rounding is 16-bit and wraps at FFFF; supported callers must
stay at or below FFFE. Reader outputs are all mandatory; search outputs are
optional and preserved on failure. Writer does not initialize padding or append
a terminator. No allocation or boundary checking is supplied by these calls.

The [shared integration investigation](../irda/README.md) records Ghidra targets,
raw cases, compiled-C bridge checks, and limits.

## Native text message handlers

The [text investigation](../text/README.md) shows that slots 176/189 take full
applet messages, while 186/191 also use transport prefixes such as 60001 and
60020. Their payload layouts are only partially mapped; no speculative universal
USB/print request struct was added.

## Installation and registration

See [Manager finalization and warm registration](../../applet-installation/README.md)
for AS3000 3.01 install-transaction findings and the limits of AppletSendMessage
for registering a newly appended applet.

## Refresh and additional message inventory

The [message investigation](messages.md) traces Neo 3.15 `0x1B` producers and
`0xFC`/`0xFE` consumers, settings read/write callbacks, font-provider queries,
and previously mapped full-code text-transfer messages now named in `Message_e`.
It includes reproducible static instruction evidence and explicit scope limits.

The expanded [ROM/applet dispatch audit](dispatch-audit.md) covers all three
inventoried ROMs and all 56 original applet images, including ADB, PS/2, USB,
AlphaHub, print, IrDA and scoped provider requests. It corrects font query 6 to
a scalar height and records oversized CoWriter/dictionary reply buffers.

## Font metadata and selection follow-up

The [actual-table audit](font-access.md) checks all populated Neo 3.15 dispatch
roots and all CallSysInt selector branches. It found usable secondary header
results from the existing ID/name lookup syscalls, verified across three ROM
instruction bodies and original-firmware MAME cases, including the production SDK adapters.
`AppletGetFlags` and `AppletIsFont` now expose that metadata without public header
pointers. It found no global
font-selection restore syscall; screen save/restore only restores the console
font, not the editor/provider selection.

The SDK [shared proportional font picker](font-picker.md) provides uncached
family/size selection without changing the global text-editor font choice.

## Neo-only installation policy

[Manager platform flags](manager-platform-flags.md) traces header bit `0x10`
through AlphaSmart Manager's AS3000 rejection path, inventories vendor flags,
and records a narrow unmodified Neo AlphaWord-on-AS3000 execution check.
This host-side bit does not specify a minimum firmware version.
