# FileManager USB object transfer

`Usb.c` owns EP0 and the AS3000 PDIUSBD11 backend; `UsbNeo.c` owns the
Neo ISP1763 backend; `Mtp.c` handles object
transactions; `UsbFiles.c` reads native metadata; `UsbText.c` adapts the ROM
text scanner/inserter to UTF-8. These use ordinary applet RAM, the standard SDK
linker and CRT. No research RAM loader, private syscall stubs, flash writer or
synthesized disk image participates in USB file transfer.

## Using it

1. Open File Manager, then connect USB. Supported hardware automatically starts
   MTP read/write mode; no U/menu confirmation is required.
2. Press **P** for PTP, **M** for MTP, **R** for read-only, or **W** for
   write/delete access.
3. Press **X** to toggle advanced native `.raw` exports. They are off by default
   and remain read-only even in a write-enabled session. The screen shows the
   current setting. It lasts in applet RAM, not persistent flash settings.
4. Changing mode/access/raw visibility ends the old session. Reconnect if
   already attached so the host rediscovers descriptors and object handles.
5. Finish host operations, unplug, then press **Esc** for local file browsing.
   USB is paused while browsing; **U** resumes the default MTP mode.

Controller ownership starts synchronously on focus, before the ROM outer event
loop can enter its keyboard/Manager USB workflow. This does not switch into
FileManager from inside an already-running stock keyboard USB loop.
Unsupported hardware retains local browsing rather than showing a modal error
on every focus.

The AS3000 backend accepts reviewed **System 3.01**. Source package SHA256:
`732dca63399d883071ce41cc07ad352fa19c506b7b8c307ace16d5c53e6f8708`.
Before ROM-specific RAM/GPIO access it checks hardware level and FNV-1a
`42ECA08F` over `4C0000..4FFFFF`. This is a revision guard, not authentication.
The Neo backend accepts reviewed **System 3.15 with ISP1763**, guarded by
FNV-1a `CEF5154A` over `410000..46FFFF`, board selector and chip ID. It uses
the native IRQ5 callback with a RAM thunk that preserves the interrupted A5.
Other ROMs and older-controller Neo boards remain unsupported. See the
[Neo integration notes](../../research/usb/file-manager-neo.md).
Physical USB acceptance remains unfinished.

## Text objects

Applet-named folders contain file objects. AlphaWord/production BetaWriter
owner ID **A000**, and development BetaWriter **FF60**, receive converted text
views. Owner identification is by header ID, not a guessed filename.
Other applets keep their existing logical-byte objects.

Downloads use `TEXT_EDITOR_READ_ONLY | TEXT_EDITOR_DEFER_LAYOUT` with native
`TextEditorInit`, followed by `TextScanInit(TEXT_POSITION_START)` and plain
`TextScanRead`. This skips interactive editor layout initialization while
retaining read-only file resolution. It uses the
same ROM scanner used by the writers' text-transfer paths. Formatting controls,
internal gaps and opaque history records are omitted. Hidden regions are
excluded; visible protected regions remain visible, matching native Send.
Export does not initialize an editable editor or rewrite source bytes.

Host text is UTF-8 with LF newlines. The writer's Windows-1252 characters,
including accents and smart punctuation, are mapped explicitly. CR, LF and CRLF
source endings normalize to LF. Undefined native character slots, malformed
record framing, native forms and files that cannot be opened by the native
read-only scanner do not get a converted view; their raw view is available
when enabled. Password-bearing records stay excluded from both views.

A streaming content heuristic selects `.md` for headings, repeated emphasis
markers (`**`, `***`, `__`, `___`), fences, block quotes and bullet prefixes;
otherwise it selects `.txt`. It handles delimiters split across scan buffers.
It is not a full Markdown parser and can classify literal repeated punctuation
as Markdown. No source text is rewritten to add/remove Markdown syntax.
A recognized existing `.txt`/`.md` suffix is replaced rather than doubled.

Both `.txt` and `.md` uploads to writer folders accept UTF-8, with an optional
leading BOM. They normalize newlines to native CR and insert decoded characters
through `TextScanInsert(TEXT_BYTES_PLAIN)`, which escapes reserved token bytes.
Invalid UTF-8, embedded controls/NUL and characters unavailable in the native
charset fail with InvalidDataset; the incomplete file is removed. Unsupported
characters are not silently replaced with question marks.

The receiving native name is the ASCII basename, up to 15 characters; its
`.txt`/`.md` suffix is a host view. New documents receive the unbound named-file
**FFh tag**, not a physical File-key shortcut. After insertion, the file is
rescanned and its canonical UTF-8 length/hash verified before commit. Download
naming follows actual content even if the uploaded extension was different.
The receiving writer's named-file/slot UI remains its own policy; this does
not replace an existing File-key workspace or invent a new shortcut binding.

## Raw views and mutations

With X enabled, writer documents additionally expose `.raw` aliases containing
exact native logical bytes, including gaps, formatting and history. These
aliases report read-only protection and reject deletion. `.raw` uploads are
rejected: no raw restore is implemented. A raw byte stream alone is not a full
backup of tags, passwords, reservations or editor metadata.

Both personalities support sessions, storage IDs/info, object counts,
handles/info and downloads. Write-enabled sessions add SendObjectInfo,
SendObject and DeleteObject; read-only sessions omit/reject those operations.
Data streams through bounded buffers; there is no whole-file conversion buffer.

Uploads need an existing non-System destination, free RAM and available native
file/session slots. Duplicate names are rejected case-insensitively; there is
no overwrite, rename, folder creation, applet installation or archive transport.
A native folder-selection failure cannot fall through into the previous folder.
FileManager's own empty folder is enabled through header flag 40h.

Session handles survive native ID renumbering. Converted and raw aliases of a
deleted file are both invalidated. Raw aliases are always immutable. Ordinary
converted text can be deleted despite native editor flag 04; unresolved special
bits 01/08 still block deletion. Other objects retain the earlier 0Dh guard.

The session has 256 file handles, including aliases and tombstones; native file
slots are a separate limit. Cancel, reset, session close and exit attempt to
remove incomplete uploads. Completed host deletion is immediate. This is not
power-loss-journaled RAM storage: shutdown may leave an incomplete file. The
small event queue is not a complete external-change notification system, and
no concurrent native editor may run during a session.

## Passwords and ownership

Native per-file passwords contain up to six bytes and have a separate global
protection setting. They are access control, not encryption. USB conservatively
excludes any nonempty stored password, even if global protection is off; there
is no USB unlock interface. Native file flags, region flags and passwords are
distinct. See the [file API](../../os3k/os3k_file.h),
[flag/password research](../../research/syscalls/file/README.md), and
[native text token audit](../../research/syscalls/text/token-semantics.md).
BetaWriter's [text source](../BetaWriter/TextSource.h) and
[editing](../BetaWriter/Editing.c) use the same native byte repertoire.

The exclusive foreground loop polls USB, ScanKeyboard and GetKey(false),
excluding native connection/special-key applet switching. AS3000 keeps its USB CPU
interrupt source masked; Neo uses its owned IRQ5 callback. Other interrupts
remain enabled. The callback, USB mask,
GPIO, folder, idle-sleep and automatic-off settings are restored on exit.
Physical On/Off is not blocked. Restoration does not resume an old host
configuration: unplug before returning to native USB operation.

## Host compatibility

AS3000 endpoints advertise eight-byte maximum packets; Neo uses 64 bytes.
PTP versus MTP is not a packet-size choice. The minimal MTP personality advertises the Microsoft
extension/compatible-ID descriptor but lacks richer object-property operations;
PTP omits that binding. Both use the same converted-object implementation.

The historical prototype failed with libmtp 1.1.20's eight-byte endpoint
handling; gphoto2 showed partial compatibility. These changes do not establish
normal desktop mounting or software-free operation across Windows/macOS/Linux.
The experimental 081E:BDFD/BDFE identities remain test identities, not newly
assigned USB IDs. See [historical results](../../research/usb/mtp-prototype/README.md),
[USB Still Image specification](https://www.pjrc.com/tmp/usb_still_img10.pdf),
[libgphoto2](https://github.com/gphoto/libgphoto2/tree/master/camlibs/ptp2), and
[libmtp](https://github.com/libmtp/libmtp).

## Reproduction and results

From the Betawise root:

```sh
make -C applets/FileManager -j2
python3 tests/ui/check-small-list.py
python3 applets/FileManager/tests/check-usb.py
FILE_MANAGER_PACKET_SIZE=64 python3 applets/FileManager/tests/check-usb.py
python3 applets/FileManager/tests/check-usb-applet.py
python3 applets/FileManager/tests/check-usb-neo.py
```

The synthetic test compiles the actual responder, native reader and converter
against an independent native-file/scanner peer. It covers both personalities
and access policies; both writer identities; Markdown/UTF-8 boundaries;
formatting/hidden/history removal; zero-length uploads; raw visibility,
protection and alias invalidation; invalid text/framing; duplicate names; and
cancel/delete/renumber behavior. It uses no firmware, network or USB device.

Build both emulator drivers from the workspace `mame` checkout:

```sh
make -C ../mame -j2 SUBTARGET=mame \
  SOURCES=src/mame/skeleton/alphasneo.cpp,src/mame/skeleton/alphasma3k.cpp
```

The native test requires workspace `mame/mame` and reviewed AS3000 ROMs in
mame/roms (override ROM location with `--roms`). Disposable flash contains FileManager plus
a separate text-owner fixture with A000 or FF60 identity. It exercises actual
ROM file allocation, scanner/inserter, UTF-8 text round trips, named-file tags,
empty/invalid/cancelled uploads, raw aliases and deletion rejection. An explicit
owned encoded fixture includes a 512-byte gap, style/hidden markers and an
opaque history record; text export strips these while raw bytes stay identical.
It also checks automatic MTP entry, PTP/access/X switching, descriptors, generic
binary transfer, Esc return and USB IRQ-mask restoration. This is not a replay
of the complete AlphaWord/BetaWriter UI or a physical USB/desktop-client test.

Exact AS3000 controller DDRAM predicates and CPU/RAM assertions are the oracle;
no screenshots/model inference or saved user session is used. Localhost socket
permission is required, not VHCI/root. Generated RAM/flash/logs are disposable
and deleted by default.

The Neo runner installs FileManager with inert folder fixtures and no font
applet. Its lists and USB status screen use the built-in nine-pixel small
font. It covers 64-byte descriptors, odd/full/short bulk boundaries and ZLPs, interrupt events, EP0 stall recovery, native binary/text
round trips, invalid/empty/cancelled uploads, and raw isolation. CPU assertions
cover real IRQ5 dispatch with foreign foreground A5, Esc while attached,
reacquisition, the compiled KillFocus handler and foreign-callback rejection.
Screens use exact whole-screen bitmap comparison with three identical
controller samples,
normal cursor hide/restore calls and preserved guest registers/scratch RAM.
See [reproduction and controller notes](../../research/usb/file-manager-neo.md).

2026-12-06: build, eight- and 64-byte synthetic suites, the independent Neo
controller contract test, all three AS3000 native cases and Neo FF60 MTP
read/write, A000 PTP read/write and FF60 PTP read-only passed. Physical devices
and desktop-client acceptance remain outside these results.

Native-list follow-up: all Neo cases also verify seven-row list scrolling,
Home/End selection and populated/empty file folders using the pinned ROM's
proportional font. References are generated from explicit expected labels and
independent geometry, never from captures. The SDK helper contract test covers
on-demand labels and optional immediate widget drawing without retained tables.
