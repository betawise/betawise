# FileManager Neo USB backend

Implementation is in `applets/FileManager/UsbNeo.c`, integrated with the shared
MTP/PTP responder, native file adapter and writer conversion. The earlier
[focus ownership experiment](focus-ownership.md) established the native callback
path; it did not constitute an installed FileManager transfer test.

## Qualified configuration

Neo System 3.15, hardware level 2, ISP1763 backend (RAM board selector 041A must
not be 2). The main package SHA256 is
`32fe55bb50c1b58326bd303f14973b8402ddf8bf6662b210e4d5e9f931c7e6c0`.
The runtime FNV-1a guard is CEF5154A over 410000..46FFFF; silicon ID must be
00176320. Older-controller boards and other ROM revisions are rejected before
takeover. This qualification does not establish physical Neo USB acceptance.
Some earlier experiment labels said 3.21; this package is the reviewed 3.15
image used by the deterministic Neo acceptance harness.

The applet saves the callback at 48B6 under IPL7, accepts only NULL or the stock
41FF82 callback, and installs an 18-byte RAM thunk. The thunk saves A5, establishes
the owning applet's A5, calls its IRQ body, restores A5 and returns with RTS.
The ROM IRQ5 wrapper at 4203C4 supplies the interrupt frame/RTE. The IRQ body
only acknowledges and queues controller events; foreground code performs all
file and text operations. Long file transfers leave other interrupts enabled.
The callback and original USB mask bit are restored before applet RAM can be
released. Controller ownership is synchronous on focus; the applet does not
enter the ROM external-link event workflow while it owns USB.

The shared native metadata adapter selects the Neo folder table FD2 and applet
table E0A, with 512 KiB RAM and the 400000..7FFFFF flash window. The applet table
is not derived by blindly adding the file-global 90h delta. Writer conversion
continues to use the public native scanner/inserter syscalls.

## Silicon contract and emulator correction

Primary source: [ST ISP1763A Rev04 datasheet](https://www.st.com/resource/en/datasheet/isp1763a.pdf),
sections 9 and 11, particularly the device register and OTG register tables.

The connection switch is OTG DP_PULLUP, through E4/E6 set/clear, with peripheral
selection and OTG disabled. MODE bit 0 is reserved: the old experiment/model's
MODE=9 connection convention is not a silicon implementation. MODE=88 enables
the clock and global device interrupts. FORCEFS selects full-speed operation;
FileManager advertises 64-byte packets on Neo, retaining eight on AS3000.

EP0 uses SETUP/RX/TX events and the controller STATUS/DSEN handshake controls.
Its buffer-status register is reserved and is not used to infer occupancy.
Data endpoints are explicitly enabled as bulk or interrupt. SET_ADDRESS is
written before status ACK, which commits the wire address. Odd FIFO packets
retain their programmed byte count despite word-wide MMIO writes.

`neo-file-manager-controller.patch` records the required local MAME correction
against `src/mame/skeleton/neo_isp1763.h`; it excludes unrelated driver changes.
The independent `NeoController.cpp` contract test checks reserved MODE behavior,
pull-up connection, reset enables, status/address timing, odd FIFO lengths,
interrupt delivery, stall clearing and disconnect. These checks are necessary
because a responder and an inaccurate emulator can otherwise agree with each
other and still violate the hardware contract.

## Reproduction

Build the local MAME `neodiag` target with that patch and the existing Neo USB
packet transport. Run from the Betawise root:

```sh
make -C applets/FileManager -j2
python3 applets/FileManager/tests/check-usb.py
FILE_MANAGER_PACKET_SIZE=64 python3 applets/FileManager/tests/check-usb.py
c++ -std=c++17 -Wall -Wextra -Werror -I ../mame/src/mame/skeleton \
  applets/FileManager/tests/NeoController.cpp -o /tmp/file-manager-neo-controller
/tmp/file-manager-neo-controller
python3 applets/FileManager/tests/check-usb-neo.py
python3 applets/FileManager/tests/check-usb-applet.py
```

The native Neo runner uses reviewed firmware, an installed FileManager, a
separate inert A000/FF60 text-owner fixture and five additional list fixtures.
No installed terminal font participates; the UI uses the built-in small font.
FileManager always runs under its own A1F1 identity, including the AlphaWord
conversion case; the owner fixture supplies a native folder, not a writer
UI. Flash, RAM and configuration are disposable. The localhost DUSB socket requires socket
permission but no physical USB, root or VHCI. `--mame`, `--roms`, `--case` and
`--output` provide explicit overrides; output is deleted by default.

UI assertions use `NeoLCD.lua` and the canonical offline `screen_bitmap.py`,
with a pinned nine-pixel font profile and independent full-screen references.
Cursor geometry is checked before the normal cursor-hide syscall; its return,
three identical controller samples and original mode restoration are observed.
Guest registers and borrowed scratch RAM are preserved. Firmware boot menus
are driven through the native keyboard path, without decoding them as terminal
font text. No screenshot/model oracle participates.

The diagnostic calls use reviewed idempotent instructions and MAME's `CURPC`,
not its prefetch `PC`, when preserving the foreground context. The native idle
STOP is recognized with its intact return word and resumes from the STOP
opcode. Restoring the prefetch pointer can enter an instruction extension word
and produce a firmware exception; that was a harness fault, not a USB reset.
The runner rejects firmware exceptions explicitly.

The interrupt check parks an interruptible foreground with a foreign A5, then
injects a real bus reset through DUSB. The native IRQ5 wrapper must update our
queue and restore the interrupted A5. After ordinary Esc return, U reacquires
ownership. A controlled call into the compiled KillFocus handler releases it
while VBUS is present; another controlled call verifies refusal to replace a
foreign callback without changing the controller or CPU source mask. Borrowed
RAM and guest registers are restored before ending the disposable session.

## Result, 2026-12-06

PASS: standard applet build; synthetic responder/converter suites at 8 and 64
bytes; independent ISP1763 contract test; installed Neo FF60 MTP read/write,
A000 PTP read/write and FF60 PTP read-only. All three installed AS3000 cases
also pass after the shared packet and terminal-rendering changes.

Native cases verify binary lengths 52/64/513 (including a full 64-byte data
container and its ZLP), one-packet 16-byte interrupt events without an extra
ZLP, EP0 stall/new-setup recovery, UTF-8/Markdown native conversion, raw byte
preservation, hidden/style/gap/history filtering, cancellation and empty/invalid
upload cleanup. Exact USB and local-browser text, cursor handling, real IRQ5
priority/A5 preservation, connected Esc, ownership reacquisition, KillFocus
release and foreign-owner refusal also pass without firmware exceptions.

These results qualify the emulator configuration, not physical USB electrical
behavior, desktop mounting/libmtp/libgphoto2 interoperability, other Neo ROMs,
or the complete AlphaWord/BetaWriter UI.

## Native small-font lists

FileManager now links the optional common `os3k_small_list` renderer, rather
than the terminal renderer. It supplies visible labels on demand, keeps file
IDs and selection in applet state, and owns the event loop. The helper retains
no state and obtains the native font pointer per draw; its label buffer is
temporary, and optional widget callbacks paint directly without retained widget records. This avoids
using singleton ROM dialog item storage for these lists. The ROM's already
reserved global storage is not reclaimed by avoiding its APIs.

The five-row viewport leaves a small-font title and instructions visible.
The destination picker uses the same callback path without an array of names.
Incremental file enumeration now schedules a flag-only one-shot timer, since
ordinary idle messages alone did not guarantee further scan slices. No timer
ISR executes applet code. Timers are cancelled during modal/USB operations and
on focus loss.

Validation of the native-list follow-up: the shared callback/widget contract
check and all three installed Neo cases pass. Whole-screen comparisons cover
USB status, selected rows, Home/End scrolling beyond the five-row viewport,
native filename/size/ID/tag rows, and empty folders. All three AS3000 USB cases
also pass. The terminal renderer is absent from the linked FileManager
image. The list renderer now also has no persistent font pointer or open/close lifecycle.
