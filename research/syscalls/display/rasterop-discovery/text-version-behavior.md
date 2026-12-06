# Text and graphics reasons for a minimum beyond System 3.4

Characterized 2026-12-06 on hash-pinned **US 3.4, US 3.7 and US 3.15**. These
are sampled versions, not a complete release history. “Present by 3.7/3.15”
must not be read as “first introduced in exactly that release.” Missing US
releases and regional branches remain unqualified.

**Known API floors:** 3.4 exports the tested RasterOp modes. The small-font
getter and custom-font cursor fix are present by sampled 3.7 and absent on 3.4.
The scrollbar is optional; it does not justify a higher minimum. **US 3.15 is
the full applet-test baseline, not a proven universal minimum.** The fixed
cursor-address dependency has been removed. The form-delimiter difference is
not itself a reason to require 3.15 for applets that reject encoded forms.
Full applet acceptance on earlier ROMs remains unqualified; no universal
reliability fix requiring 3.15 was found.

## Actual markup-validation behavior

The firmware form language is not general HTML. Its internal tag classifier
already exists in 3.4; the change by 3.7 is that TextFormInit consults it before
entering tag mode upon an unquoted `<`. Known words are `INPUT`, `PRE`, `/PRE`,
`BR`, `NOBR`, `/NOBR`, `FORM`, `/FORM`, `FORMDATA`, `/FORMDATA`. Native execution
confirms case-insensitive recognition and leading whitespace acceptance.
`INPUTTING>` and `INPUT/>` do not match; the unterminated `FORM` example does not
match either. `BODY>` is not a recognized word in this classifier.

The new gate prevents a stray, unrecognized `<` from consuming a following real
closing tag. Concrete calls to the actual A2F0/TextFormInit service:

| Input | 3.4 | 3.7 | 3.15 |
|---|---|---|---|
| `<FORM>1 < 2</FORM>` | `04000001`, invalid form | Success | Success |
| `<FORM>x<q</FORM>` | `04000001`, invalid form | Success | Success |
| `<FORM>1<2>3</FORM>` | Success | Success | Success |
| `<FORM>x<FOO>y</FOO>z</FORM>` | Success | Success | Success |
| `<FORM><BODY>Hello</BODY></FORM>` | Success | Success | Success |
| Text INPUT with `VALUE="1<2>3"` | Same generated value | Same | Same |

Success is corroborated by canonical appended FORMDATA and control counts,
not just a zero return. The empty form and ordinary text INPUT behave the same
on all three images; the INPUT generates `hello` padded to twenty characters.
The quoted `<` example also generates the same padded value everywhere.

This is a concrete syntax-acceptance improvement. It is **not** evidence of a
complete HTML validator, a memory-safety/security fix, or newly correct display
of every unknown tag. Searches for the literal strings containing `<FOO>` and
`<BODY>` did not find them on any of the three versions; the new gate must not
be described as a general “unknown tags become visible literal text” feature.

## Encoded form delimiters change incompatibly

| Operation | 3.4 / 3.7 | 3.15 |
|---|---|---|
| Recognized encoded form | `A8 ... A9` | `A8 ... 9D` |
| TextFormInit with the other terminator | Invalid form | Invalid form |
| Matching form opened through TextEditorInit | Active form; FORMDATA generated | Same with new terminator |
| Other-version wrapper opened through TextEditorInit | Opening A8 quoted, treated as literal text | Same; no automatic form migration |

The change is not merely a different byte comparison in a dead code path.
The scanner and editor agree with the form parser:

- For raw `a A8 <FORM></FORM> A9 b`, plain TextScanRead returns `ab` on 3.4/3.7.
  On 3.15 it returns only `a`: the unmatched form region consumes the remainder.
- Replacing A9 with 9D reverses those outcomes.
- With form expansion enabled, the matching representation returns
  `ab<FORM></FORM>`. The unmatched representation returns `a<FORM></FORM>`.
- Ordinary ASCII `<FORM></FORM>` opened with TextEditorInit is literal text on
  all three images, with its opening `<` quoted; it is not activated merely by
  being ASCII markup.
- A valid wrapped empty form gains canonical empty FORMDATA and a 512-byte
  editor gap. A mismatched wrapper instead has its A8 quoted as `B0 A8 B0`,
  without generated FORMDATA. This is not a conversion to the other delimiter.

These are file-format/codec compatibility differences, not evidence that the
new format is universally more reliable. A version floor alone does not make
old raw form bytes safe to import without conversion. BetaWriter's current raw
text validation/decoding recognizes A8/9D; it deliberately rejects encoded forms
rather than providing a cross-version form importer. Its ordinary plaintext
and quoted-byte support should not be conflated with full form compatibility.
The SDK's native scan/form APIs need version-aware callers if older ROMs are
supported. The side-by-side probes do not certify every other control token.

## Custom-font/display changes that matter independently of markup

### Cursor mode preserves the selected font by 3.7

SetCursorMode on 3.4 unconditionally stores the ROM system-font pointer into
its active cursor font field at `5726`. On 3.7 it uses the existing pointer.
The native probe installs a valid cloned font descriptor, calls the normal
hide-cursor API while already hidden, and checks the pointer:

| 3.4 | 3.7 | 3.15 |
|---|---|---|
| Reset to system font | Clone preserved | Clone preserved |

The clone has identical glyph metrics/data, so no invalid-font trick is involved.
The code change also affects rendering dimensions when cursor work actually
occurs; this test establishes pointer behavior, not every visible cursor case.
A custom renderer must account for 3.4's reset. This is a meaningful reason to
prefer a later ROM for custom-font use.

### Small-font access is unavailable in 3.4

The native A2B8/CallSysInt selector matrix was executed with valid arguments:

| Selector | 3.4 | 3.7 | 3.15 |
|---|---|---|---|
| `1000`, firmware version | Unsupported | `00 03 07 20` | `00 03 15 20` |
| `3000`, shared scratch pointer | Unsupported | Unsupported | `00005DBE` |
| `4000`, small-font pointer | Unsupported | `0044961C` | `0044D592` |
| `5000`, shared scratch capacity | Unsupported | Unsupported | 8192 |
| `8000`, opaque capability value | Unsupported | Unsupported | 1 |

Unsupported calls leave an `A5A5A5A5` output sentinel unchanged. Every adjacent
output canary is checked. The firmware-version query is supplied a valid
hash-pinned system descriptor, as its native implementation requires. The small
font descriptors on 3.7/3.15 both start with `09 0A 14`, including height 9.
The 8000 value is not claimed to guarantee every extended API's availability.

Current consumers of selector 4000 include the SDK FontPicker, BibleWise's
sidebar, BetaWriter's font/word menus and BrainWise's menu font. In particular,
FontPickerOpen clears its pointer, queries 4000, and refuses to open without a
9-pixel font. Thus a working RasterOp export alone is insufficient for current
font-menu behavior on 3.4. This conclusion follows from the actual API result
and source path; a full 3.4 applet session was not run here.

The 8192-byte scratch API is a later optional facility. BrainWise's default
cache uses BorrowForegroundStorage, which repurposes ordinary-dialog tables;
it does not require the 3000/5000 scratch arena. The newer font-dialog pool,
ordinary-dialog tables and scratch arena are three separate memory resources.

### DrawTextSpan highlight becomes actual inverse text by 3.15

All three restore-mode calls redraw a reviewed system-font `A` normally. In
highlight mode, with the highlighted cell distinct from the supplied cursor:

| 3.4 | 3.7 | 3.15 |
|---|---|---|
| Solid black 6x16 cell | Solid black 6x16 cell | Inverted actual A glyph |

The old path selects font glyph 0 (all FF); its separate cursor-cell case uses
glyph 23. The newer path reads the original shadow character and calls the
inverse-glyph drawing path. This is directly relevant to the earlier proposal
to use DrawTextSpan for inverted text: its useful semantics depend on ROM.

Tests compare all RAM bytes of both LCD controllers, changing only the expected
6x16 glyph region. The expected A bitmap is an independently reviewed literal,
checked against each hash-pinned ROM. Geometry is taken from the native cursor
coordinates and bounds-checked before drawing; no pixels are erased to infer
covered characters and no screenshot/model inference is used. The shadow is
set through PutCharToShadow. Native ClearScreen, SetCursor and DrawTextSpan are
executed normally. Current production applet source has no DrawTextSpan caller;
this is a capability/compatibility reason, not an existing applet dependency.

## Other substantive contract changes

- **Editor flags:** 3.4 ignores flags 04/08/10. 3.7 recognizes 04/08 but the
  08 store overwrites 04 when both are requested. 3.15 retains both, and adds
  10. Exact flags 0/4/8/12/16/28 are checked after deferred initialization.
  Refresh preserves the observed 0/8/12 flag word in the tested sequences on
  3.4/3.7/3.15 respectively; the probes do not establish a new refresh bug fix.
  The follow-up below identifies these bits' scrollbar and speech consumers.
  Current editable callers use zero; FileManager's read stream uses read-only
  bit 01. These callers do not request the higher bits.
- **File flag masks:** querying mask 10 returns -14 on 3.4/3.7 but succeeds on
  3.15. Mask 04 succeeds everywhere. Static acceptance-mask instructions change
  from 0D to 1D. The meaning of file bit 10 is not assigned here; there is no
  identified current applet requirement for it.
- **Disabled UART status:** after the normal SerialReset call, SerialGetStatus
  writes RX/TX bytes `00/00` on 3.4/3.7 and `FF/FF` on 3.15. Output widths and
  canaries are checked. This matters to users of that API; it is not a tested
  cable/infrared transport improvement or a current graphics-app requirement.
- Static inspection also shows a later SerialConfigure infrared-mode branch,
  additional speech hooks and Calculator-aware key translation. Those paths
  have not been behaviorally qualified by this investigation. Their presence
  must not be sold as a proven normal-typing, USB or data-loss fix.

## Follow-up: meanings of editor initialization bits

The initializer in 3.15 copies bits 04/08/10 into its internal long at +0A,
whose low byte is editor+0D. Tracing the consumers identifies their purposes:

| Input bit | Observed behavior | First sampled support |
|---|---|---|
| 01 | Read-only descriptor; resolve rather than select file | Already documented |
| 02 | Defer layout/text initialization | Already documented |
| 04 | Reserve six pixels on the right and draw a vertical scrollbar | 3.7 |
| 08 | Reserve the same six pixels, clear that strip, do not draw a bar | 3.7 |
| 10 | Enable native editor speech feedback, subject to global speech settings | 3.15 |

These are descriptive research meanings, not recovered original SDK names.
In 3.15, message dispatch at 428846 and rendering/layout paths at 42A156 and
42B63A reduce the usable width by six when either 04 or 08 is set. The renderer
at 42A936 calls 42AC54 for 04 (draw scrollbar), then 42AF5E for 08 (clear strip).
42AC54 clears the strip, draws a vertical axis/thumb and arrow bitmaps when
scrolling is required. A document fitting in the viewport leaves it blank.
42AF5E calls RasterOp WHITENESS over six pixels at left+usable_width.

Public-API live tests independently confirm that forty-four 6-pixel A glyphs
fit on one line with flags zero, but wrap 43+1 with 04, 08 or 0C on 3.7/3.15.
The second-line glyph is checked against the reviewed A bitmap. 3.4 ignores
the bits and fits all 44. A forty-line document produces scrollbar pixels
with 04 on 3.7/3.15; 08 and 0C leave the strip blank. The remaining 258-pixel
text region is identical between modes. Thus retaining both 04 and 08 in
3.15 is not automatically a useful fix: it draws and then clears the bar.
These are alternative display policies, not two visibly additive features.

Bit 10 gates editor speech handling at 428E60 (selection-reading command) and
428F32 (ordinary typed-character feedback). Both also require speech enabled
at 042C. Settings bits in 0431 select character, word-boundary and
sentence-boundary feedback paths. The character path saves a text record at
435A5C, then calls the independently audited SpeechEnqueue at 434B14. The
boundary and selection paths call the internal text-reading routine 427C76.

The 3.15 live test holds native queue processing and types `a` through the
public TextEditorHandleMessage. It asserts one queue item containing `a`
with bit 10, global speech and character feedback enabled. Three controls
(bit 10 clear, global speech disabled, character feedback disabled) enqueue
nothing. No speech peripheral or audible output is claimed. Word/sentence
and selection behavior is identified by traced consumers, not an end-to-end
audible test. Bit 10 is ignored by the sampled 3.4 and 3.7 initializers.

The public `TextEditorFlags_e` now names these bits as `TEXT_EDITOR_SCROLLBAR`,
`TEXT_EDITOR_RESERVE_SCROLLBAR_MARGIN` and `TEXT_EDITOR_SPEECH_FEEDBACK`, with
the sampled-version and combination limits documented. BetaWriter (Neo) and
BibleWise now request the scrollbar. FileManager export combines read-only and
deferred layout, with its AS3000/Neo USB regressions passing.

## Current SDK coupling is a separate, strong release-baseline reason

`os3k_display.c` previously hardcoded the private cursor structure at **5C68**.
It now follows SetCursor to derive the address with an 18-byte helper. It still
writes the private font/x/y fields and uses those coordinates for terminal
rendering. The corresponding structure is at **5726** on both 3.4 and 3.7.
The helper removes the known wrong-address writes on older images. Which
applets retain/reach the custom-terminal sections must still be checked
individually rather than assuming every link includes them.

Custom terminals do not inherently require 3.15. Address lookup and native
SetCursor geometry are now tested on six Neo images, but full older-ROM applet
support still needs terminal acceptance tests and the other API/codec issues
above addressed. The 3.4 font-reset behavior is not fixed by address lookup.
A higher minimum also lets the raw text codec and menu APIs target one tested
behavior instead of partially supporting multiple native conventions.

## Reproduction and verification limits

From the workspace root, with the original intermediate fixtures and canonical
3.15 inputs already described in `intermediate-roms.md`:

```sh
python3 betawise/research/syscalls/display/rasterop-discovery/characterize-text.py
```

Dependencies are Python 3, m68k binutils and existing `mame/neodiag`. The runner
hash-checks every ROM, verifies native file-checker buffer/record bases and the
reviewed font bitmap, then uses disposable flash/RAM. It seeds two separate
64-KiB main/clipboard records at each ROM's own native buffer base and invokes
real firmware functions without code patches or substituted callees. Recognizer
helpers are called by address only in the characterization, not added to SDK
bindings. Firmware APIs use their actual A-line opcodes. The system-version
query gets a valid descriptor in disposable RAM; its previous pointer is restored.

`text-expectations.py` expresses reviewed expected results from explicit input
strings, native format rules and version-specific contract tables, not from
captured result files. The Lua fixture compares the glyph and unchanged LCD
surroundings using an independent bitmap. Unknown outputs, canary changes,
stack mismatches and call/overall deadlines fail. Each completed call requires
three identical LCD RAM/state samples. Cursor mode is obtained/hidden/restored
through the normal firmware APIs and its return is observed. All guest state is
disposable; no user's session is resumed or modified. Optional `--output DIR`
retains compact observations for diagnosis; the default removes generated state.

**Result: 68 outcomes each on 3.4/3.7 and 72 on 3.15, 208 total, all pass**,
alongside buffer,
stack, exact-pixel and unchanged-surrounding-RAM assertions. Physical hardware,
all malformed forms, every token, real speech/UART transport and full applet
acceptance on the older images are outside this test's scope.

The static generation audit and Python syntax/whitespace checks also pass.
No production minimum or public ABI binding was changed. The public header
names the optional editor bits; applets now opt into scrollbars and deferred
read-only export as described above.
