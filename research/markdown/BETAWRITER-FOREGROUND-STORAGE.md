# BetaWriter foreground scratch and file chooser

## Ownership

The document chooser renders its own title and three visible rows with the
shared system-font row renderer. It no longer builds an ordinary ROM dialog.
Navigation retains only the count and selected ordinal; selecting a file scans
the native file table again to resolve its current ID. No catalog of names or
IDs is retained, on the stack or in A5 RAM. This also handles native file-ID
renumbering on deletion without maintaining a parallel index.

`DocumentsScanCatalog` counts eligible named files and optionally copies one
entry. Each visible row reads one name directly into an 18-byte borrowed line
(two marker columns plus the native 16-byte name). There is no page cache,
allocation, saved dialog-builder state, or delayed pointer into applet memory.
The scan remains bounded by the native 127-record file table. It retains the
existing slot/unbound-tag filtering and excludes default workspace names.

Search's KMP failure/folded arrays and source-offset/preceding-character rings
occupy 700 bytes. `SearchFindNext` borrows that workspace and rebuilds it for
every synchronous scan, including each Replace All step. It stops using the
workspace before native selection/reflow or any result/action dialog. No
borrowed pointer is retained between callbacks. The query, replacement and
preferences remain persistent applet state for Find Again and focus changes.

Both uses call the SDK's `BorrowForegroundStorage`, whose 896-byte shared span
is verified on AS3000 3.01 and Neo 3.01/3.15. Acquisition resets the ordinary
ROM dialog builder and leaves its item count zero. Its contents are disposable:
other firmware UI, applet switches, and another acquisition invalidate them.
The chooser and matcher use the span at different times and rebuild on every
use; neither needs invalidation flags or restoration of overwritten bytes.
Find/Replace's action menu can continue using the ordinary native builder
because no search workspace remains live when that menu is drawn.

## Memory

Neo A000 ELF section sizes with the current native toolchain:

| Version | Text | Data | BSS |
| --- | ---: | ---: | ---: |
| Before this change | 61154 | 252 | 15488 |
| Owned chooser and borrowed matcher | 61338 | 252 | 12500 |

Permanent BSS falls by 2,988 bytes: the old 2,286-byte catalog, its alignment,
and 700 bytes of matcher scratch. There is no permanent fallback scratch buffer
or whole-catalog stack allocation. The SDK helper allocates no applet memory.

## Reproduction

From the workspace root, with the standard local emulator fixtures available:

```sh
make -C betawise/applets/BetaWriter -o FORCE_WRITER_OPTIONS
python3 betawise/tests/mame/asneo/check-writer.py --case catalog --no-build --output /tmp/writer-catalog
python3 betawise/tests/mame/asneo/check-writer.py --case catalog-limit --no-build --output /tmp/writer-catalog-limit
python3 betawise/tests/mame/asneo/check-writer.py --case files --no-build --output /tmp/writer-files
python3 betawise/tests/mame/asneo/check-writer.py --case search --no-build --output /tmp/writer-search
python3 betawise/tests/mame/asneo/check-writer.py --case search --font sans --no-build --output /tmp/writer-search-sans
python3 betawise/tests/mame/asma3k/check-writer.py --case foundation --output /tmp/writer-as3000
python3 betawise/tests/mame/asma3k/check-writer.py --case catalog --no-build --output /tmp/writer-as3000-catalog
```

The Neo chooser cases assert exact system-font bitmaps, native file state,
count/choice, selection boundaries, idle stability, low-memory cancellation,
name-before-open preservation, all 127 files, paging past 64 entries, and
rescanning after native deletion renumbers file IDs. Per-key callback time is
bounded at 300 ms in the maximum-catalog case. The pressure fixture marks its
own allocation with an internal tag so it cannot appear as a user document.

Search covers wrapping, case/word options, selections, styled/plain and empty
replacement, Replace All, failure, field limits and clipboard preservation.
Additional checks exercise the entire 100-entry matcher ring with repeated
characters, Find Again, and native action-dialog table reuse before Find Again.
Neo validation uses local exact font/bitmap comparisons with the normal
hide/three-identical-captures/restore cursor protocol and independent cursor/RAM
assertions. AS3000 uses exact controller DDRAM and independent file/journal
checks. All sessions use disposable flash/RAM; generated evidence is not a
source fixture and need not be retained. These are emulator acceptance tests,
not physical-device qualification.

## Result summary (2026-12-05)

Passed on Neo 3.15 A000: chooser 12 checkpoints, full 127-file chooser 15,
file operations 18, and search 24 each with Terminal and proportional Sans
Small. The extended searches passed exact wrapped-row bitmaps, independent
caret geometry, full-length repeated queries, and Find Again after native
action-dialog table reuse. The final single-entry scan API was requalified
with the maximum-catalog suite. AS3000 3.01 A000 passed shared foundation,
search/replacement and history (25 checkpoints) and the owned chooser (19).
Both targets build with the native toolchain. No SDK or unrelated applet
changes are part of this change.
