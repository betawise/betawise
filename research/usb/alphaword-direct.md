# AlphaWord direct USB protocol and Get Utility

Investigated 2026-11-30. **The previously unnamed AlphaWord-specific direct
transport is the legacy Get Utility text-transfer interface.** It provides
plain-text transfer to/from the active File-key workspace, capacity queries,
remote workspace selection and clearing, plus protocol/session probes. It is
separate from keyboard Send and the System/updater's file protocol used by
the audited Manager workflows.

For the replacement writer, this is an optional, bounded legacy compatibility
interface. It is not evidence that we need another USB driver or a second
general filesystem implementation. A000 is a useful integration point: the ROM
automatically selects it for recognized legacy commands. We would need to
implement its callbacks if we choose to support Get Utility.

## Identification and entry

All applet offsets here include the OS3KApp header; ROM addresses use the
retained Neo 3.15 image at base 410000. Images and checked anchors are in
[alphaword-direct-evidence.json](alphaword-direct-evidence.json).

AlphaWord entry routes USB direct messages to file offset **8844**:

- `40001` opens the session and initializes the shared transfer state at 8F66.
- `40002` passes received command bytes to **904C**.
- `40006` supplies further text when the ROM's output queue needs it.

The handler displays application string IDs **54/55** on connection:

> Connected to Get Utility. All AlphaSmart
> keys except on/off are inactive.

This is a string actually selected by the USB handler, not a nearby unrelated
resource or a similarity inferred from command behavior. The string-pointer
table is at 14374; its entries resolve to 154C4 and 154ED. It identifies the
vendor product. Manuals independently describe Get Utility for PC/Mac as a
bidirectional text-transfer program with file selection and append support.
The local earlier Neo guide documents Get Utility 3.2 or higher for Neo and
USB/IR transfer; see printed pages 17–20 of
`Ghidra/Alphasmart 3000/User_Guide/Neo User's Guide.pdf`.

The original [Get Utility for Windows instructions](https://www.manualslib.com/manual/207854/Alphasmart-As-3000.html)
describe copying host clipboard text to a chosen AlphaSmart file, retrieving
text and appending. The [manufacturer-hosted Neo manual](https://uk.renaissance.com/wp-content/uploads/2010/12/neo-user-manual.pdf)
also distinguishes Get Utility's bidirectional IR capability from AlphaBeam's
device-to-computer transfer.

An explicit `?Swtch` request is **not required** for this legacy path. ROM
default direct dispatcher **441064** handles:

1. `?Swtch` plus an applet ID as the explicit selection mechanism.
2. An initial one-byte `01` probe itself, replying `02 30`.
3. Other recognized initial command bytes 01–0A or 18 by automatically opening
   applet **A000** and forwarding the triggering receive request. The one-byte
   01 special case takes precedence over AlphaWord's own command 01.
4. Initial 1E by selecting AlphaQuiz A001, with an installed-applet availability
   fallback if absent. This is a router-level special case, not the same
   operation as 1E once AlphaWord is selected.

The A000 selection is visible at **44115E**; **43F97A** performs the target
lookup, context switch/open and triggering-message forwarding. Thus searching
a host executable only for `AsUSBCommSwitchToApplet(A000)` would miss a client
using automatic legacy selection.

## Command inventory

The sparse table at **916A**, with command bytes at **9186**, has fourteen
entries. These names describe inspected behavior, not recovered vendor symbols.
Bytes and multibyte integer results below are hexadecimal/big endian.

| Command | Handler | Behavior and normal response |
|---|---|---|
| 01 | 9194 | Converted text length, including the separately counted form contribution: `41` followed by a four-byte count. Initial one-byte probe is instead handled by the ROM as described above. |
| 02 | 91D8 | Current-file unused capacity through FileGetUnusedCapacity: `42` plus four bytes. Do not equate it to whole-device free RAM. |
| 03 | 9222 | Current workspace number, one-based: `43 n`. |
| 04 | 923A | Clear current file through helper 97EA: `44`. Includes native file naming/length/flags handling, not just a visual clear. |
| 05 n | 9264 | Select workspace n through AlphaWord's own switch controller: `45`. Wrong request length returns `85`. |
| 06 length32 | 92AA | Declare incoming byte count, check capacity and initialize receive counters: `46`; rejected size/request returns `86`. |
| 07 | 93D6 | Retrieve converted text from the current document. Short text is returned immediately; long text enters a state serviced by later 40006 polls. Data is text, not a raw native-file backup. |
| 08 data | 95B0 | Consume upload payload, map its bytes and append them through helper 96C8; advance receive counters. Replacing versus appending is controlled by whether the client clears first. |
| 09 | 9646 | Reset transferred-count state and reply `49`. No extra user-visible operation is assigned here. |
| 0A | 9650 | Return native direct-mode reply 0F, asking the ROM to transition back to keyboard mode. |
| 18 | 965A | Protocol/version-style probe: `58 02`. This byte is not the AlphaWord application version. |
| 1D | 9666 | Clear screen, reply `5D 01`. |
| 1E | 9676 | Acknowledge with `5E 01` and request normal connection-display refresh. Do not infer a complete disconnect from this branch. |
| 1F | 9684 | Hardware-revision query: `5F` plus low byte from GetHardwareRevision. |

There is also a **1C** one-byte continuation request recognized before the
command table while text retrieval is active. USB can continue via 40006
without a separate incoming 1C. Unsupported commands normally return the
command with bit 7 set. Request sizes, output capacities and streaming state
are part of the contract; this table is not a complete host implementation.

Helpers **96C8/97EA** establish that this is a text/document interface:

- Upload writes append to the selected document through FileWriteBuffer.
- CR followed by LF suppresses the duplicate LF.
- Selected reserved native byte values are escaped rather than becoming raw
  formatting controls.
- Input/output use application byte-conversion tables at 1488C/1498C.
- Retrieval uses native plain TextScanRead with form expansion and filtering.

No file-name enumeration, arbitrary named-file addressing, applet installation
or general settings protocol was identified in this fourteen-command table.
The service operates on the active workspace and its text, with limited remote
workspace control. Do not confuse command numbers with the updater's eight-byte
checksummed headers: identical byte values have different meanings there.

## PC and Mac consumers

| Software | Finding | Confidence boundary |
|---|---|---|
| Get Utility for Windows | The firmware explicitly names Get Utility in this USB handler; vendor instructions describe matching transfer, file-selection and append operations. | Product identification is established. A Windows Get Utility executable was not obtained, so exact release-specific packet sequences are not binary-verified. |
| Get Utility for Macintosh | Vendor instructions document the same PC/Mac product and bidirectional text/file-selection use. | Identified product and feature scope; no Mac executable or USB capture was available to verify its exact wire variant. |
| NEOManager.exe from NEO Manager 3.9.3 US | Every one of the eleven resolved calls to AsUSBCommSwitchToApplet passes zero, selecting System/updater. Existing retrieved/send-file call traces use updater operations. | Confirms the audited normal Manager path; it is not exhaustive exclusion of every computed or alternate transport path. |
| Bundled AlphaSmartManager2.exe | The eleven resolved switch calls likewise pass zero. | Same static call-census limit; no new interactive host run. |
| AlphaBeam for PC/Mac | Documented IR receive-to-computer program. AlphaWord has a distinct 700xx IR handler with different command bytes. | Do not call it a consumer of USB 400xx solely because it also transfers text. Its individual executable was not audited. |
| Modern neotools / inspected neo-re client | Reviewed sources select the System/updater protocol for normal file access. | Source-version-specific; not all third-party tools were inventoried. |

The old manufacturer Windows Get Utility download URL returned HTTP 404 during
this investigation. The absence of that installer does not weaken the explicit
device-side product identification, but prevents claiming a binary-to-binary
host/device match for a specific Get Utility release. There is no evidence here
that a modern Mac Manager requires the legacy interface.

## Replacement implication

Rename the former unspecified direct-protocol parity item to **legacy Get
Utility compatibility**. It can be deferred independently of ordinary keyboard
Send and System/updater file transfer. Preserve the underlying A000 file
conventions for the latter. If Get Utility support becomes useful, implement
the bounded protocol against our owned document controller and export reader,
with explicit import/history reset policy; do not reproduce its raw writes
around our journal or introduce A-line shims for it.

The IR path is a separate compatibility decision. Get Utility and AlphaBeam
also exist in that ecosystem, but supporting the USB byte protocol does not
automatically implement their different IR commands or peer behavior.

## Reproduction and limits

From the workspace root:

```sh
python3 betawise/research/usb/audit-alphaword-direct.py
```

This checks image hashes, all fourteen command destinations, the actually used
Get Utility strings, the automatic A000 selection anchor, and the two PC host
import/thunk call censuses. JSON is printed; no native/host software executes.
Checked output is retained beside this report. It is an identity/static check,
not an end-to-end USB test or a claim of working Get Utility interoperability.

Fresh read-only ROM routing disassembly/decompilation is in
`/tmp/alphaword-direct/rom-routing.txt`, with objdump listings for the two host
executables in the same directory. The original full applet graph is indexed
by [the dispatch audit](../syscalls/applet/dispatch-audit.md); selected complete
handler extracts are in `/tmp/alphaword-parity/function-0000904c.txt`,
`function-00008f66.txt`, `function-000096c8.txt` and `function-000097ea.txt`.
The scripted sparse-table decode and instructions resolve arms that Ghidra's
decompiled C omits. No screenshots, model inference, hardware, guest file
mutation or saved user session was used.
