# Neo 1 versus Neo 2 ROM changes

Read-only comparison, 2026-12-05. No Manager 2.7 CD/installer was found in the
workspace's installer collections. The archived CD is Manager 2.8. The older
`ASManager2.zip` has a readme titled **AlphaSmart Manager for Neo version 2.5
Release Notes**, with document version 2006.04.13; its bundled firmware is US
System 3.2. An installer product version is not a system-ROM version.

## Export additions

The static audit checks image hashes and each table's exact end against the
following 16-byte keyboard-map prefix, rather than treating words beyond a
table as extra syscall entries.

| US System | Table slots | Populated | Declared main-ROM payload | Reviewed additions |
|---|---:|---:|---:|---|
| 3.2 | 237 | 219 | 256 KiB | Baseline; A04C absent |
| 3.4 | 244 | 227 | 256 KiB | A04C exported; slots 237–243 wireless |
| 3.7 | 278 | 261 | 256 KiB | 244–246 wireless transfer; 247–269 font dialogs; 270 wireless ID; 271–276 markup; 277 dialog bitmap |
| 3.15 | 285 | 264 | 384 KiB | 278–281 empty; 282–283 speech; 284 wireless receive status |

This supports the observation that the later API tail is heavily oriented to
the educational/wireless application stack. It does **not** establish that the
whole ROM changes only by appending those APIs. Nor does inclusion in this
tail establish a hardware Neo-2-only requirement for a generic service.

## Existing, Neo-1-used code also changes

Concrete counterexamples occur in slot 188, `TextFormInit`, which predates Neo
2 and is already present on AS3000/old Neo firmware:

- **3.4 to 3.7:** after seeing `<`, the 3.4 parser enters tag mode directly.
  The 3.7 code at `42D700..42D70C` adds a call with the following text pointer
  to helper `42F314`, then checks its result before entering tag mode. That
  helper recognizes keywords including `INPUT`, `PRE`, `/PRE`, `BR`, `FORM`
  and `/FORM`. This is a real parser validation branch, not address relocation
  or a newly appended wireless function.
- **3.7 to 3.15:** the same routine changes a byte comparison from `A9` at
  `42D630` (`0C14 00A9`) to `9D` at `42EDB6` (`0C14 009D`). Additional calls
  also occur in its initialization path. The compare is a concrete input-parser
  change; its intended bug fix or user-visible consequence has not been tested.
- The original Neo AlphaWord Plus image actually calls this service. Its
  reviewed indexed-PC call at file offset `104E` resolves to the `A2F0` stub at
  `12EEA`, with neighboring stubs `A2EC A2F0 A2F4`. Its flags are `FF0000CE`,
  with no `0100` wireless-required bit. Thus this is not merely an API used by
  wireless-only vendor applets. This call and the image hash are verified by
  the audit; no particular AlphaWord workflow is claimed to have been tested.

The inspected 3.4→3.7 and 3.7→3.15 gaps therefore are not pure API-tail additions.
These samples cannot establish the nature of every uncollected intermediate
release, or the first version at which a particular change occurred. No
wireless-only cutoff has been established. A full function-by-function semantic
diff and hardware acceptance tests have not been performed.

## Font dialogs versus applet installation restrictions

The newer FontDialog engine is separate from the older AlphaWord font picker.
The vendor manual documents font selection on **both Neo 1 and Neo 2**, which
must not be used as proof that every newer FontDialog entry is qualified on
both devices. Conversely, the newer engine being used by wireless-flagged
vendor applets does not by itself make the engine hardware-exclusive to Neo 2.

On 3.7, FontDialogCreate at `432020` obtains a global pool slot, selects a
layout template and initializes text regions. Its reviewed create/storage/
template path contains no wireless-presence test. This is narrow static
evidence, not full engine qualification on physical Neo 1. Applet-header
wireless installation policy, radio-dependent operations, and generic display
services are separate questions.

Vendor sources:

- The supplied Manager 3.9.3 readme explicitly supports Neo 1 and Neo 2, and
  excludes AS3000. The supplied Manager 2.8 and 3.2 readmes also support both.
- [Vendor Neo 1/2 manual](https://uk.renaissance.com/wp-content/uploads/2010/12/neo-user-manual.pdf),
  printed pages 35–37, documents the older font-selection flow on both models.
- The existing [Manager flag investigation](../../applet/manager-platform-flags.md)
  records actual vendor header flags and the installation predicate's scope.

## There is a real space cost

The 3.4 and 3.7 system headers each declare `0x40000` bytes of main-ROM payload;
3.15 declares `0x60000`: **128 KiB more in the main-ROM reservation**. This is
not calculated from ZIP or padded download sizes. It is not a measurement of
the change in all available applet/file flash space, which also depends on
other allocations and layout.

The 3.7 font-dialog allocator scans **20 global slots of 1504 bytes**, a
**30,080-byte pool** at `590C..CE8B`. The 3.15 pool has the same count/stride at
`7E92..F411`. This pool has a fixed address and does not become per-applet heap
space just because no wireless applet uses it. The allocator/init multiply-by-
1504 signatures are absent in the inspected 3.2 and 3.4 images. See also the
[existing dialog storage audit](../../dialog/storage.md). These figures do not
establish an exact total-RAM delta between firmware versions; other state also
moves and grows. The motive for twenty slots is not established.

Thus some newer code/state can be unused on a radio-less Neo 1, and there is
measurable overhead. The inspected updates also alter shared services, so it
would be inaccurate to classify their entire extra footprint as useless on
Neo 1 or assert that the later ROM is a Neo-2-only firmware fork.

## Reproduction and policy

Required inputs: the intermediate fixtures from `intermediate-roms.json`, the
canonical 3.15 image from the ABI inventory, and the original Neo AlphaWord
image from the vendor inventory. All are hash checked. Run from workspace root:

```sh
python3 betawise/research/syscalls/display/rasterop-discovery/compare-rom-generations.py
```

Result: all table-boundary, slot-count, main-payload, parser-branch, parser-byte,
AlphaWord caller and pool anchors pass. No ROM execution, screenshots, saved
sessions or production code changes are involved in this follow-up. Raw
comparison disassemblies are disposable diagnostics, not retained evidence.

Requiring a current supported ROM before installing new applets is a reasonable
product policy even if the user's original writing workflow gains little from
some added APIs. Use the current tested ROM for the matching locale/model,
rather than equating every regional release number with US 3.15. Report an
update requirement before any unsupported graphics/API call; an empty A-line
slot is never a graceful fallback. No new minimum or production guard has been
implemented by this research.


The 2026-12-06 [native text/display characterization](text-version-behavior.md)
now tests the parser changes, encoded form delimiters, cursor-font preservation,
small-font/scratch queries and text-span highlighting on 3.4/3.7/3.15. It
separates actual compatibility requirements from unqualified code changes.
