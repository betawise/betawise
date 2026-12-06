# Intermediate Neo ROMs and the RasterOp boundary

Inspected 2026-12-05. The first supporting release remains unproven:
**US System 3.2 has an empty A04C export; US System 3.4 exports RasterOp and
passes the four drawing/capture modes currently used.** Thus the export appeared
after 3.2 and by 3.4. System 3.3 is the remaining image needed to resolve that
boundary. Requiring 3.15 solely for RasterOp would be unnecessarily restrictive.

## Images actually inspected

| System | Build | Source package | A04C target | Result |
|---|---|---|---|---|
| 3.01 US | Previously pinned original | Existing ABI inventory | zero | Prior result; internal routine exists |
| 3.2 US | 2006-03-20 | Supplied `ASManager2.zip` | zero | Internal routine at `5CFFAC`, modes 1–6 |
| 3.4 US | 2007-09-06 | Archived Manager 2.8 CD | `42061A` | Four used modes pass through A04C |
| 3.7 US | 2008-10-16 | Supplied Manager 3.2.2 installer | `420636` | Four used modes pass through A04C |
| 3.8 SC | 2009-06-15 | Archived Finnish Manager 3.4.3 installer | `420966` | Four used modes pass through A04C |
| 3.15 US | Previously pinned original | Existing ABI inventory | `420C20` | Prior result |

Manager versions, firmware versions and locales are distinct. These are native
hex-formatted firmware versions, not floating-point numbers or decimal byte
conversions. `03 02 20` displays as 3.2; the old `03 00 31` displays as 3.01.
The SC image identifies its system applet as `System SC`; the source installer
is labelled FI. No universal ordering across regional branches is established.
The 3.4/3.7/3.8 bodies have five reviewed operation-minus-one range checks for
modes 1–7, but only modes 1, 2, 5 and 6 were executed in this new test.

## Sources and missing versions

- [Manager 2.8 CD, Renaissance Learning, September 2007](https://archive.org/details/alphasmart_managerv28forneoandneo2_sftmg28cd).
  Its ISO is 180928512 bytes, published SHA-1
  `3ef1cabf4fcb21d4da211a40cff83bd82355fbdf`; the downloaded image matches.
  The Windows MSI supplies System 3.4. The ISO also has a second Mac session;
  only Windows MSI/CAB payloads are used here. No installer is executed.
- [Neo software archive](https://archive.org/details/neo2software) supplies
  `Alphasmart Software + Drivers/ASManager3_4_3FIPC.zip`, containing System SC
  3.8. The manifest pins this downloaded ZIP and both extracted ROMs by SHA-256.
- Local supplied installers `Ghidra/ASManager2.zip` and
  `Ghidra/ASManager3_2_2USPC_12_22.zip` supply US 3.2 and 3.7. Their archive and
  ROM hashes are pinned too; their original download provenance is unknown.
- The vendor's [NEO 1 and NEO 2 manual](https://www.daneel.franken.de/alphasmart.neo/NEO1and2UserManual.pdf)
  shows System 3.3 on printed page 84, 3.5/3.7 in other screenshots. This is
  evidence of version labels, not binaries inspected here. The same manual is
  available from [the vendor's UK site](https://uk.renaissance.com/wp-content/uploads/2010/12/neo-user-manual.pdf).
- [Vendor UK 3.14 update instructions](https://uk.renaissance.com/wp-content/uploads/2012/10/updating_neo2_to_version_3-14.pdf)
  establish that regional release; its ROM has not been inspected here.
- A downloaded [Mac Manager 3.5 CD](https://archive.org/details/NEOManager)
  contains an opaque `SVCT` Installer.data payload. No ROM was recovered from
  it, so it adds no firmware result. A scan for ordinary complete zlib streams
  found none; no installer was run. It is not a required fixture.

Searches for Manager 2.7/System 3.3 did not yield a downloadable image. A Wayback
CDX request returned HTTP 503. No conclusion about 3.3's RasterOp slot follows
from that failure. Useful next inputs are a Manager 2.7-era CD/installer or a
read-only dump from an existing System 3.3 device.

## Reproduction

Required fixtures are the four original archives in `intermediate-roms.json`.
Place the two supplied ZIPs at their existing `Ghidra` paths, the Manager 2.8
ISO at `.research-work/neo-rom-versions/manager28.iso`, and the Finnish ZIP at
`.research-work/neo-rom-versions/manager3_4_3FI.zip`. Download the latter two from
the source items above. Dependencies: Python 3, 7z, msiextract, m68k binutils and
the existing `mame/neodiag` plus baseline small/system ROM inputs.

From the workspace root:

```sh
python3 betawise/research/syscalls/display/rasterop-discovery/extract-intermediate-roms.py
python3 betawise/research/syscalls/display/rasterop-discovery/scan-intermediate-roms.py
python3 betawise/research/syscalls/display/rasterop-discovery/check-intermediate-roms.py
```

Extraction verifies archive hashes, uses disposable directories and writes only
the two verified ROM fixtures per archive to the recorded paths. The static
scan verifies every archive/ROM hash, embedded version/build, unique A-line
dispatcher, syscall-table pointer, slot 19, unique RasterOp signature and all
five operation range checks. It does not execute downloaded installer code.
The shared canonical ABI inventory is intentionally unchanged: adding images
there would expand the acceptance obligations of unrelated syscall tests.

The live test boots each exporting image with its matching small ROM in
disposable flash/RAM. It calls the **actual `A04C` opcode**, not a direct routine
address or a custom implementation. Modes capture, invert, white and black
are checked against independent exact expected pixels and packed capture
bytes. Eight nonempty rectangles cover the full text/icon area, unaligned
origins, page boundaries, the controller split and the final column/row.
Capture buffers have checked canaries and high-bit padding assertions.
The test hides the cursor through the normal firmware API, observes its return,
requires three identical RAM/state samples and restores the saved cursor mode
before exit. LCD inspection uses `NeoLCD.lua` save items, not guest data reads.
Physical start-line scrolling alternates while RAM geometry stays explicit.

Result: **32 exact native A04C cases per image; 96 total pass** on 3.4, 3.7 and
3.8 SC. System 3.2's empty slot is verified statically and never called.
No saved session, installed device or source ROM is changed; generated logs,
flash and RAM are deleted with the disposable test directories. This is focused
RasterOp coverage, not certification of every applet/API on these images or of
physical LCD timing.

## Implication for a ROM requirement

System **3.4 US** is a tested candidate minimum for RasterOp specifically;
**3.3 is still unknown**. This does not establish the first supporting release,
monotonic availability in every regional ROM, or support for all newer SDK
services. A startup availability/version guard can display an update message
and exit before graphics, rather than ever taking the empty A04C jump. This
research does not add that guard, set a new minimum or integrate a fallback.

The follow-up [Neo 1/Neo 2 generation comparison](rom-generation-changes.md)
records the wireless-heavy API additions, concrete changes in existing
AlphaWord-used parser code, and measured main-ROM/font-dialog pool costs.
It also confirms that the workspace's downloaded CD is 2.8, not 2.7.
