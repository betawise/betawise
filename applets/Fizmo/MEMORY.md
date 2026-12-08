# Fizmo split story memory

Only the writable dynamic prefix of a story is copied into the interpreter
heap. Code, dictionaries and packed text remain in the immutable original
source. VM addresses, including program counters and addresses retained across
input yields, are integer offsets rather than pointers into a full working
image. The adaptation is in `patches/libfizmo/06-story-memory.patch`; both submodules stay pristine.

`vm_memory.c` resolves these offsets:

- Writable bytes come from a checked, stable dynamic-memory allocation.
- Read-only bytes in a movable native RAM file use the source's random-access
  callback. Eight 256-byte cache pages avoid firmware calls for every byte.
  The cache and its tags occupy 2,080 bytes of applet globals.
- A stable ROM mapping supplies read-only bytes directly, without filling the
  cache. The same applet reservation still includes the cache for RAM sources.
- Byte/word accesses check bounds, reject writes outside dynamic memory, and
  preserve byte access at odd addresses on the 68000. Bulk input/parse buffers
  and restore destinations must fit entirely in writable memory.

A RAM source is read by native file ID on every cache miss. Firmware can move
its physical storage during allocation or compaction; no raw backing pointer
is retained. A `NeoStorySource.mapped` pointer is only for stable ROM. A provider
and its immutable story must remain available for the entire session.

The original source also supplies restart, verification and Quetzal CMem
compression. Restart reloads only the writable prefix. Restore and undo replace
writable state and restore an offset program counter; neither copies static
story data. Auxiliary save and counted filename operands can read static data.

## Reservation versus use

The default heap is **64 KiB**, configurable with `HEAP_KIB`. It is a fixed
arena included in the applet RAM request, even when partly unused. The applet
also reserves an 8 KiB private coroutine stack and other globals, including the
read cache. Interpreter frames stay on this private stack when input yields to
firmware, so another applet can run safely.

`neo_memory.used` and `.peak` count active heap allocations including allocator
headers. The writable story copy is already included; do not add it again.
`vm_dynamic_bytes` reports the story's writable extent. `neo_stack_peak` counts
touched canary bytes. Acceptance independently observes the actual CPU SP on
writes, since an automatic frame can skip untouched canary bytes.

The immutable RAM file and save files are additional native-file RAM. A ROM
source consumes no native story-file RAM. These totals exclude shared firmware,
file-table overhead and other applets/documents.

## Reproduce the real Zork test

Provide unmodified Zork I release 88 / serial 840726, 84,876 bytes, SHA-256
`158f1f63b1302591bbce30e1ec23b17909d2a66e39403ed14593a75280b1e7f9`.
The story is not checked into this repository. The catalog copy used is
<https://www.eblong.com/infocom/gamefiles/zork1-r88-s840726.z3>.

From the workspace root:

```
python3 betawise/applets/Fizmo/tests/zork.py /path/to/zork1-r88-s840726.z3 --source ram
python3 betawise/applets/Fizmo/tests/zork.py /path/to/zork1-r88-s840726.z3 --source rom
make -C betawise/applets/Fizmo check-source check-locale check-history check-memory
ASAN_OPTIONS=detect_leaks=0 make -C betawise/applets/Fizmo check-locale check-history check-memory HOSTCC='cc -fsanitize=address,undefined -fno-omit-frame-pointer -g'
```

The runner installs a temporary fixture in disposable MAME Neo 3.15 flash/RAM.
RAM mode creates a tagged native story file using normal firmware APIs. ROM
mode selects the fixture's const flash array through `neo_use_rom_story`, and
asserts there is no tagged RAM story file. Neither test touches real hardware
or a user's saved session. The runner rebuilds the normal image without an
embedded story afterward. Successful runs are deleted unless `--output NEW_PATH`
is supplied; `--verify-only` checks retained captures with the matching `--source`.

Each mode checks 20 text checkpoints: introductory paging, opening the mailbox,
taking the leaflet, inventory, save, dropping the leaflet, restore, switching to
AlphaWord with `inv` partially entered, returning and completing `inventory`,
then dropping/restoring the leaflet again after switching. Fresh response
suffixes prevent stale inventory text from satisfying assertions.

The shared local LCD reader uses exact glyphs, normal firmware cursor hiding
and restoration, and three identical controller/RAM samples. Unknown glyphs or
timeouts fail. Firmware menus are not decoded with the terminal font: an
AlphaWord entry tap and independent Fizmo focus counters prove the switch.
Full LCD bitmaps must match before/after switching. The final native cursor
must be exactly (6, 56), and the original source must match the input byte for
byte. RAM mode additionally requires its source address to move.

Named samples report heap, writable story size, applet reservation, canary and
CPU-SP high-water marks, and native file reservations/capacities. File capacity
before compaction may include reclaimable headroom; it is not live story use.
A stack-bound violation or rejected allocation fails acceptance.

## Qualified results: Terminal Medium 44×8

Both RAM and ROM sources passed all 20 checkpoints, including two restores and
applet switching. Each retained the leaflet after restore, preserved the partial
command and complete screen across switching, and left the original story
unchanged. Both used exactly **11,859 writable story bytes**. The remaining
**73,017 read-only bytes have no working copy**.

| Stage | Active heap bytes, either source | Peak heap bytes |
| --- | ---: | ---: |
| initial room | 19,256 | 20,294 |
| saved | 20,664 | 22,610 |
| restored | 24,202 | 40,980 |
| after switch | 24,352 | 40,980 |
| restored after switch | 26,272 | 45,620 |
| final inventory | 26,404 | 45,620 |

No allocation rejections or stack-bound violations occurred. Maximum touched
stack depth was 6,372 bytes; independently observed CPU SP depth was 6,370,
inside the 8,192-byte private stack. These are measurements of the exercised
sequence, not maximum demand for every command or story.

| Memory measure | Previous full-copy port | Split-memory port |
| --- | ---: | ---: |
| Fixed heap reservation | 131,072 | 65,536 |
| Measured peak heap | 118,636 | 45,620 |
| Total applet RAM reservation | 153,884 | 90,352 |
| Applet + RAM story + save after compaction | 241,948 | 178,416 |

The applet reservation is **88.23 KiB**. RAM mode's source allocation is 84,992
bytes; its 2,750-byte save occupies 3,072 bytes. Combined with the applet this is
**174.23 KiB**. ROM mode has only the 3,072-byte save allocation, for **93,424
bytes (91.23 KiB)** including the applet. Heap and stack peaks are already inside
these reservations.

In RAM mode the source moved from `0x1629C` to `0x5109C` during native switching
and compaction. Subsequent gameplay and restore passed. ROM mode's source
remained in flash throughout. Story-resource applet packaging and File Manager
archiving are still future work; the source interface supports either route
without a full-image RAM copy.

The normal applet image is 90,946 bytes and contains no `fixture_story`.

Compact results and the previous baseline are in `tests/zork-results.json`.
Raw captures and logs are disposable. Physical hardware, other font sizes and
broader story/command coverage remain unqualified.

## Other regressions

The synthetic Z3 fixture checks input, save/restore, native cursor geometry and
six independent exact status bitmap references, including a 131,070-byte source
using the same 64 KiB heap. Host memory tests exercise RAM and mapped ROM,
unaligned words, reads crossing the writable boundary, cache hits/evictions,
partial pages, deallocated old RAM extents, write protection and truncated reads.
Memory, locale and history tests pass ASan/UBSan; leak checking excludes the
upstream process-lifetime locale allocations.

Earlier real-play tests also exposed upstream bounded-history bugs. Prepared
sources decode metadata's +13 offset when advancing the ring's back state,
retain valid background changes, and subtract the already copied length before
wrapping a write. Restore streams history in 64-cell chunks instead of reserving
a 4 KiB automatic buffer. Those fixes and the read-only locale regression remain
covered by `check-history` and `check-locale`.
