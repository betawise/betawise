# File Manager

Prototype SmartApplet `0xA1F1`. Build with `make -C applets/FileManager` from
the Betawise root. The recursive applet build discovers this directory.

**Neo interface: requires System 3.7 or later; tested on US 3.15.** Its lists
use the built-in small-font service. AS3000 support targets System 3.01. Neo
USB transfer has a separate, stricter ROM/controller qualification; see
[USB support](USB.md). This notice adds no runtime version check or font fallback.

Choose an installed applet with Up/Down and Enter. Its existing file table
appears as a folder. Up/Down selects a file; R renames, M moves, D deletes,
and Escape returns to the applet chooser. Home/End jumps to the first/last
entry. Neo uses its built-in proportional small font, five visible list rows
and an inverted selection; no installed font applet is required. Names are
limited to 15 bytes.
The file view shows the ID, four-digit hexadecimal tag, and logical byte size.
Delete and move require confirmation. Mutations use the native password prompt
when file password protection is enabled.

## Storage model and evidence

Folders are applet-owned file tables selected with `FileSetFolder`, not nested
directories. Folder selection is independent of applet identity and execution.
The manager restores the previous file folder after each event. System context
zero and the global clipboard are deliberately excluded from the browser.

The tag is **16 bits**, stored at offset `0x46` of the `0x48`-byte file entry.
It is distinct from the 16-bit file ID at `0x44` and from the byte-sized group
argument of `FileCreate`. `FileAccessTag` reads/writes a word, and
`FileFindByTag` compares that word within the selected applet table, with an
active-user filter. No universal extension/type registry has been established.

Stock firmware uses tags as stable record/shortcut identifiers. In the local
AS3000 ROM disassembly, `0x4C235A` stores a zero-extended byte from the shortcut
mapping table as a tag; `0x4C1D3A` and `0x4C2260` look up that mapping through
`FileFindByTag`. The native password dialog reads the current file tag at
`0x4C8D64` and compares it with File-key codes immediately afterward (for
example `0x2D`, File 1). The tag services themselves are at `0x4E28BE` and
`0x4E2902`. These observations establish a shortcut role for these callers,
not a contract for every proprietary applet. The current Betawise applet C
sources contain no other tag API callers. Do not reinterpret or rewrite tags
as file extensions.

There is no public enumeration call. The prototype probes exact nonzero IDs
through `FileResolveId`, 128 per idle event, skipping clipboard and size-query
selectors. A flag-only timer wakes the foreground for successive slices;
scanning is paused during USB and modal operations and cancelled on focus
loss. It keeps up to 255 IDs (the inspected folder count is byte-sized).
It does not assume a particular high/low byte partition or read ROM-specific
RAM table addresses. Full enumeration costs up to 65,535 probes per refresh;
latency on physical hardware remains to be measured. Entries appear as found.

## Move contract

Moves currently support ordinary, unflagged files. They preserve logical bytes,
name, tag, password, and sequential position, and assign a new destination ID.
They reject any file testing positive for flags `0x01`, `0x04`, or `0x08`, whose
broader semantics remain unresolved; an API error also rejects the move.
They reject a destination tag collision rather than overwrite an existing file.

The destination is allocated first. Each 128-byte chunk is copied and read back
for comparison, then the destination length is checked. Only afterward is the
source deleted. Copy/verification failure deletes the partial destination and
retains the source, restoring its position. Cleanup failure is reported; source
delete failure leaves both copies and reports that outcome. Empty files use
the same path. This is not an atomic or power-loss-journaled transaction.

Saved/undo length, retained bytes past EOF, allocator reservations, opaque flags,
and live mirror bindings are not transplanted. Copying into another applet does
not convert its data format or ensure that the receiving applet understands it.
Special editor/linked files need an applet-specific move contract before support
can be enabled. Rename and delete remain native file API operations; deleting a
stock applet's expected record may change that applet's behavior.

## AlphaWord as a source editor

For writing Python in AlphaWord, prefer an explicit **Run from AlphaWord** or
**Import from AlphaWord** operation in MicroPython over moving the native record.
Running reads a snapshot while leaving the original editable in AlphaWord;
importing creates a Python-owned source copy with a destination-specific tag.
Neither operation should carry AlphaWord's shortcut tag into the Python folder.

The import path needs a bounded native-to-plain-text conversion that preserves
indentation, normalizes line endings, and handles native character encoding and
formatting tokens explicitly. It must not silently change code characters or
strip significant whitespace. The existing clipboard plain-text conversion is
evidence for conversion behavior, but its documented output-limit concern means
it is not yet a suitable general import implementation.

MicroPython currently executes a 511-character REPL input buffer using
`MP_PARSE_SINGLE_INPUT`; it does not load stored script files. Supporting this
workflow requires a script loader and `MP_PARSE_FILE_INPUT` execution, with
source naming for tracebacks and explicit memory limits. This is proposed work,
not functionality provided by the manager's raw move operation.

## USB transfer

Opening FileManager on supported hardware automatically starts MTP read/write
mode. Connect USB; press **P** for PTP or **R/W** to change access policy.
Reconnect after changing a connected session. Unplug and press Esc for local
browsing; U resumes USB mode. Reviewed AS3000 System 3.01 and Neo System
3.15 with ISP1763 are supported. Both convert AlphaWord/BetaWriter documents
to UTF-8 `.txt` or `.md` views.
Press X for optional read-only `.raw` exports. See
[USB operation and tests](USB.md) for supported operations, ROM gating and
host-compatibility limits.

## Later phases

1. **Complete metadata and special-file handling.** Establish native enumeration,
   reserved-record rules, saved lengths, and receiving-applet import policies.
2. **Flash backup/restore.** Identify writable flash regions and erase geometry,
   firmware ownership, programming entry points, and interrupt/execution rules.
   Store a versioned archive containing applet ID (not transient table index),
   file ID, name, tag, metadata, raw bytes, lengths, and checksums. Commit a new
   complete archive before retiring an old one; reject incomplete/checksum-invalid
   archives. Test interruption during programming and erase. No flash writes are
   implemented in this version.
3. **Extend USB object transport.** AS3000 and Neo PTP/MTP backends run in the
   applet with explicit exclusive ownership. Qualify physical devices and desktop
   clients, extend conversion to other applet formats, and
   implement persistent upload recovery. Keep raw objects distinct from converted
   text.

MTP can use Windows' built-in driver ([Microsoft hardware vendor guidance](https://learn.microsoft.com/en-us/windows-hardware/drivers/portable/guidance-for-the-hardware-vendor)).
That does not guarantee software-free transfers on every desktop platform;
macOS commonly needs an MTP client ([OpenMTP](https://openmtp.ganeshrvel.com/)).
If native file-manager support across platforms is essential, evaluate a
**synthetic** USB mass-storage volume too: its FAT sectors would be generated
and imported through staging, rather than exposing System 3 RAM as a block
device. This remains a design option, not an implemented transport.

## Validation

The cross-build validates compilation, linkage, relocation fixups and image
generation. AS3000 MAME native cold boot, applet selection, AlphaWord file
listing and tag lookup, committed rename, and delete confirmation/cancellation have been exercised
after fixing the odd-address stack initializer. See the
[address-error investigation](../../research/file-manager/README.md) for the
reproduction and extended validation workflow. Moves, full allocator/password
policies, Neo local rename/move UI and physical hardware remain unqualified.
Neo USB uses a separate installed-app MAME suite with exact local screen
assertions; see [USB validation](USB.md).

The experimental B3 flash driver is private to this applet: `Flash.h`, `Flash.c`
and `FlashWorker.S`. Both File Manager and its research probe use the standard
SDK linker script and CRT. The self-contained worker is ordinary ROM code,
copied explicitly into a temporary, aligned stack buffer only during an
operation. There is no custom linker script, special RAM-code section or
in-image archive reservation; unused driver code is discarded when linking.

File Manager's UI does not yet call the driver or reserve/program archive flash.
The [archive design report and hardware probe](../../research/flash-b3/README.md)
compare full snapshots, append-only backup and TI-like file archives, including
erase geometry, wear and shutdown latency. The probe uses the same private
driver. Production `FlashOpen` refuses storage until a firmware-enforced archive
partition policy is implemented. Only the probe build authorizes the virtual
region supplied by its emulator fixture.

## Shared menu rendering and navigation

The Neo applet, file and move-destination lists and USB status screen use
[`SmallList`](../../os3k/os3k_small_list.h) from the common SDK static library.
It is linked only by consumers. FileManager owns separate `SmallListState`
instances for the applet browser, file browser and temporary move picker. The
common controller handles unmodified Up/Down/Home/End keys and keeps the
selection visible without moving the viewport until it reaches an edge.
Empty folders have no selection; the first discovered file initializes it.

Each draw requests visible rows through callbacks. File labels use a temporary
64-byte buffer; no labels, callbacks or contexts are retained by the menu core.
The common canvas draws clipped text, headers, footers and inverted selection
rows. The font picker uses the same canvas and navigation with a lazy family
neighbor model, keeping family grouping and size preference outside the core.

The renderer queries the built-in font on each draw. It neither allocates ROM
dialog objects nor pumps keyboard/system events. FileManager owns scanning,
folder changes, accept/cancel actions, file mutations and USB lifetime. AS3000
keeps its native character display and legacy destination chooser.

Validation: from the repository root, `python3 tests/ui/check-small-list.py`
checks indexed/lazy navigation, empty/singleton lists, key filtering, callbacks,
partial redraws, clipping and unsupported-display contracts.

The Neo ISP1763 USB backend and installed-app test runner are included here.
USB qualification is restricted to the reviewed firmware/controller profiles
documented in [USB operation and tests](USB.md).

The Neo USB runner
(`python3 applets/FileManager/tests/check-usb-neo.py`) also
checks complete native-font bitmaps against independently authored references
from the pinned ROM font: USB modes, populated/empty folders, metadata,
selection, Home/End scrolling and Up after scrolling beyond the viewport.

Shared-menu acceptance (2026-12-06): all three Neo USB cases passed, as did
BibleWise's 26-checkpoint family picker and BetaWriter's 65-checkpoint font
suite. The BibleWise cursor assertion now expects the native grid's 12-pixel
left origin; an isolated original-picker build reproduced that coordinate.
Screens use exact local ROM-font bitmaps, independent cursor assertions and
three identical controller RAM samples on disposable sessions.

The canonical `python3 tests/mame/asneo/check.py` passed all ten default extra
groups (105 assertions), including Logo text and graphics. Writer also passed
five no-provider checkpoints and nine retained-session font checkpoints. The
resume runner waits for the retained font's expected height rather than the
fresh-session setup font.

Reproduce picker acceptance with the pinned Neo 3.15 ROMs, KJV data, generated
font packages and local MAME build used by the existing runners. Output paths
must be unused disposable directories:

```sh
make -C os3k -j2
python3 tests/ui/check-small-list.py
python3 tests/mame/asneo/check-biblewise.py --case family-picker --output /tmp/menu-bible
python3 tests/mame/asneo/check-writer.py --case fonts --output /tmp/menu-writer
python3 tests/mame/asneo/check-writer.py --case fonts-no-providers --output /tmp/menu-empty
python3 applets/FileManager/tests/check-usb-neo.py
python3 tests/mame/asneo/check.py
```

For retained-session acceptance, use `check-writer.py --case fonts-resume`
with `--session /tmp/menu-writer --no-build`, using the same immutable writer
image as the initial font suite (`--image-dir` can pin its ELF/image pair).
The USB runner needs its local emulator socket; none of these procedures use
a physical device or user session. Raw captures and logs are disposable.

The initial consolidation increased production ELF text plus initialized data
by 1,080 bytes in BibleWise, 914 in BetaWriter and 952 in FileManager; total
declared RAM grew by 16, 16 and 8 bytes respectively (including initialized data).
This unifies maintenance and behavior; it does not yet reduce installed flash
use through dynamic sharing.

### Implementation simplification, 2026-12-06

The follow-up removes the navigation model descriptors and canvas wrapper.
Indexed navigation uses direct arithmetic; the font picker supplies only its
family-neighbor function. Font-size changes normalize the top family once,
instead of repeating that search during every draw. Arrow availability reuses
the parsed face, and the mutable stack label replaces a second family buffer.
The picker exposes decoded navigation rather than redundant Move/Edge helpers.

Menu identities now use bytes, with 255 reserved for no selection. Each state
is four bytes including word-alignment padding: a three-byte aggregate exposed
a real odd-address word-copy fault in Neo acceptance. The state type explicitly
requires two-byte alignment for embedded members and snapshots. The contract
test covers the highest valid index (254), empty/singleton lists and nested
pickers. The small-font and unsupported-display guards remain in place; drawing
callbacks use the core's row geometry and documented horizontal bounds.

Fresh production rebuilds with the local OS3K GCC 12.2.0 toolchain measured
the integration working tree, including the pending Neo USB backend for
FileManager. These are before/after simplification measurements, rather than
sizes of a standalone menu-only checkout:

| Applet | Image before | Image after | Flash saved | RAM before | RAM after |
| --- | ---: | ---: | ---: | ---: | ---: |
| BibleWise KJV | 1,306,582 | 1,306,200 | 382 | 304 | 284 |
| BetaWriter A000 | 65,528 | 65,170 | 358 | 3,172 | 3,152 |
| FileManager | 25,646 | 25,296 | 350 | 4,616 | 4,612 |

All values are bytes: image sizes are actual `.OS3KApp` lengths, and RAM is
the ELF's `__os3k_ram_size` reservation. This saves 1,090 flash bytes and 44 RAM
bytes relative to the first shared implementation, preserving the shared
architecture. It recovers part of that refactor's flash overhead rather than
making a claim of net savings against the original specialized menus.

The same deterministic procedures above passed after simplification: BibleWise
26 checkpoints; Writer 65 font, five no-provider and nine retained-session
checkpoints; all three Neo FileManager USB cases; and the canonical default suite's
ten groups/105 assertions. The slowest of 21 measured picker inputs was 270.88 ms
(300 ms ceiling). Original bitmap references were reused. The core-profile
MicroPython and Logo images were verified byte-identical after the final
alignment correction. Raw sessions, captures and build logs are disposable.
