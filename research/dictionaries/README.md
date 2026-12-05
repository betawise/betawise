# Dictionary and Thesaurus services

Original applets expose three different protocols. Thesaurus is a callable
synonym/antonym service as well as a UI; SpellCheck has its own service; the two
CoWriter dictionary applets supply borrowed data blobs. Their overlapping message
numbers do **not** make them interchangeable providers.

Source identities and SHA-256 hashes are in
[the vendor inventory](../abi-audit/vendor-image-inventory.json). Offsets below
are image-relative, from the original USA Thesaurus and SpellCheck binaries.
Native verification executes the original applet instructions under the Neo ROM
3.15 dispatcher, using disposable RAM and emulator configuration. This qualifies
the service path, not each applet's UI or historical AS3000 ROM compatibility.
The nine final runs passed 160 API cases. See
[the captured run summary](results-summary.json).

## Dispatch and replies

`AppletSendMessage(index, selector, param, reply)` adds bit 24 to the delivered
message. The low selectors below are what callers pass; `Message_e` aliases
include that synthetic bit. The dispatcher preserves the caller's A5 and selects
the provider's A5. Initialize the provider before using its stateful service.
The probes invoke native message `0x18` for initialization.

Thesaurus and SpellCheck write a **four-byte status word**. The CW providers
write **eight bytes** for their data query; allocating a normal four-byte status
variable would corrupt adjacent memory. A successful transport return is separate
from the provider status. See also [the dispatch audit](../syscalls/applet/dispatch-audit.md).

All layouts here are big endian with 32-bit pointers and native **two-byte
alignment**. Do not use a host compiler's default pointer size/alignment. Counts,
capacities, and lengths have different widths and units; negative capacities are
not qualified inputs. Output records and borrowed pointers remain provider data,
not portable serialized objects.

## Thesaurus: selectors 0–6

All six inventoried Small/Large USA and Spanish-to-English binaries use entry
`0x3D8`, dispatcher `0x45C`, and this same request packing. Selector 0 searches
member words, so the returned headword need not equal the query. English `happy`
returns the groups headed by `pleasant` and `cheerful`. Spanish `feliz` returns a
group containing `feliz` and `happy`.

| Selector | Operation | Parameter and four-byte reply |
|---|---|---|
| 0 | Find groups containing a word | 16-byte lookup request; status 1 if complete, 0 if truncated; zero matches is a complete result |
| 1 | Enumerate a group | 6-byte request; status 1 if valid, 0 out of range, leaving output unchanged |
| 2 | Number of groups | Param ignored; signed 16-bit count promoted to status; not a word count or latest search count |
| 3 | Copy group headword | 14-byte request; status 1 complete, 0 truncated; **no NUL appended** |
| 4 | Read word class | Param points directly to a 10-byte entry; signed byte at entry+8 promoted to status |
| 5 | Copy related words | 16-byte request; status 1 complete, 0 truncated; count is **words**, not bytes |
| 6 | Find linked antonym group | 8-byte request; status 1 found, 0 absent; absent link copies the original entry into output |

Selector 0 lookup request:

| Offset | Type | Meaning |
|---|---|---|
| +0 | pointer | Input bytes |
| +4 | signed byte | Input length, qualified range 0–50 |
| +5 | byte | Alignment padding |
| +6 | pointer | Output array of 10-byte entries |
| +10 | signed 16-bit | Capacity in entries |
| +12 | pointer | Output signed 16-bit entry count |

The implementation copies the input to a local buffer and terminates it itself.
Length 51 returns complete/zero matches. Capacity zero for a matching word returns
truncated/zero copied entries. These observations do not establish general
null-pointer safety or validation of malformed records.

Selector 1: signed 16-bit group index at +0, output-entry pointer at +2.
Indices are group ordinals. Neo Small has 5,747 groups; Neo Large has 5,779;
Spanish-to-English has 4,300. The older AS3000 Large image has 5,748 groups
(and its Small image has 5,747), so do not hard-code the Neo Large count for
all Large editions. Selector 2 remains unchanged after a lookup.

Selector 3: entry pointer +0, output character buffer +4, signed byte capacity
+8, padding +9, pointer to output byte length +10. Use a capacity at most 127;
allocate another byte and append your own NUL if needed. A three-byte capacity
copies three bytes, reports length three, returns zero, and leaves the next byte
unchanged.

Selector 5: entry pointer +0, output buffer +4, signed 16-bit byte capacity +8,
pointer to output signed 16-bit **word count** +10, delimiter byte +14, padding
+15. It emits the headword and related terms, with a delimiter after **every**
word, including the last. Delimiter zero gives NUL-separated strings. Truncation
occurs at whole-word boundaries. Capacity zero returns zero status/count and
leaves the buffer unchanged. The list can contain the original query itself.

Selector 6: source-entry pointer +0, destination-entry pointer +4. Check status:
a nonempty output is not evidence that an antonym was found. English examples
include `pleasant` → `disagreeable`, and `cheerful` → `dejected`. The Spanish
`feliz` group has no link and returns an unchanged copy with status zero.

### Entries and underlying groups

A copied entry contains uint32 group-stream byte offset at +0, uint32 headword ID
at +4 (a zero-extended 16-bit ID), and signed byte word class at +8. Byte +9 is
padding/uninitialized data: do not interpret or compare it. Pass entries back to
the same live provider. Class 2 occurs for the adjective examples above; a full
numeric part-of-speech mapping has not been qualified.

Internally a group is BE16 headword ID, class byte, BE16 antonym ID, byte number
of additional terms, then that many BE16 word IDs: stride `6 + 2*n`. Headword ID
zero terminates the stream; antonym ID zero means no link. Selector 5 emits the
headword as well as those additional IDs. These IDs are dictionary-local, not
character codes or pronunciation data.

`check-group-streams.py` independently walks the original bytes using the
stream offsets recorded by the native probes and verifies all six group counts.
Both Spanish-to-English streams have zero linked-antonym fields; the English
streams contain 3,821 linked groups, or 3,834 in Neo Large. These are counts of
links/groups, not distinct words or antonym pairs.

Static paths: selector 0 `0x94` → member lookup `0x3BDE`; selector 1 `0x1A0` →
stream walk `0x3884`; count `0x3920`; headword wrapper `0x1F2`; class `0x3DCC`;
related terms `0x363C`; antonyms `0x372E`. Antonym lookup reads the group field
at +3, rather than advancing to the next enumeration entry.

## CW_MainDictionary and CW_Topics

Applet IDs are `0x9000` and `0x9001`. Selector 1 writes `image+0x106` through the
parameter pointer, and writes `{ uint32_t status=0; void *data; }` to the reply.
The blobs start with `@AlphaROM@` and `@TopicROM@` respectively. This is a borrowed
blob pointer API, not a public word-search, synonym, or pronunciation API.

Both entry points are `0x94`. CoWriter's consumer at `0x13D78` finds each applet
by ID, sends selector 1, and consumes the **second reply field**, independently
corroborating the eight-byte result. The providers need four bytes of applet RAM.
Unsupported selector 2 clears the first status word and leaves param and the
second reply field unchanged; zero status alone cannot identify supported calls.
The proprietary blob format and phonetic content remain unqualified.

## SpellCheck: selectors 1–7, not 0–6

The USA entry is `0x33B2`, handler `0x35D2`, jump table `0x360E`. Its seven-way
table subtracts **one** from the selector before indexing. The earlier broad
message inventory's 0–6 range was incorrect.

Every request is five 32-bit fields: input length +0, input pointer +4, output
byte capacity +8, output byte length +12, output pointer +16. Reply is four bytes.

| Selector | Decoded behavior | Qualification |
|---|---|---|
| 1 | Check input; one output result byte | `cat` → `00`, `runn`/`qzxqzx` → `FF`; status 0, length 1. Invalid lengths outside 2–20 return `04`. |
| 2 | Generate suggestions | Status 0, output length 4: borrowed pointer to a NUL-terminated, newline-separated list, including a newline after the final suggestion. |
| 3 | Add input to the user dictionary | One byte: `09` added, `0C` additions prohibited; checks/validates input first. |
| 4 | Clear the user dictionary | Status `0D`, output length 0; administrative operation. |
| 5 | Allow user-dictionary additions | Status 0, output length 0. Does not enable the spell-check applet. |
| 6 | Prohibit user-dictionary additions | Status 0, output length 0. Does not disable spell checking. |
| 7 | Read addition permission | One byte 0/1, status 0, length 1. |

The earlier labels “interactive” and “spell enable/disable” for selectors 3 and
5–7 were incorrect. Static caller/handler inspection and the installed-provider
BetaWriter contract tests establish addition semantics: adding `qzxqzx` returns
09 and a subsequent check returns 00; prohibiting additions makes a different
addition return 0C. The system applet disable/context-lock mask independently
gates access to spell checking. Preserve that policy rather than inferring it
from selector 7. Old SDK names remain deprecated aliases for source compatibility.

Suggestion input uses the same word as the preceding check. The caller copies
the borrowed list before another provider operation or allocation can invalidate
it. Native Small and Large USA providers both return the native suggestion list
for `runn`, starting `run`, `ruin`, `rune`. The full list and surrounding source,
clipboard and journal checks are reproducible with `check-writer.py --case
word-services` and `--dictionary large`. No vendor word corpus is redistributed.

Hand-loaded API-only fixtures used for the early probes are insufficient for
the stateful suggestion/file path. They timed out, even with interrupts enabled.
The current tests install providers normally into disposable flash and let the
firmware initialize their file tables. Their stateful calls run in the normal
native dispatch context, preserving caller A5/registers and scratch storage.
The BetaWriter UI tests exercise the same service through ordinary keys.

Unsupported selector 0 returns status 1/length 0. Static capacity checks return
status 2/length 0 if insufficient (one byte for 1/3/7, four bytes for 2).
Neither a SpellCheck suggestion pointer nor a Thesaurus group entry is a CW
blob pointer. No tested service supplies pronunciation or rhyme matches.

## Reproduce and inspect evidence

Run from the workspace root, with locally inventoried vendor images and built
`mame/neodiag` available:

```sh
python3 betawise/research/dictionaries/check-group-streams.py
python3 betawise/research/dictionaries/run-probe.py /tmp/thesaurus-probe
python3 betawise/research/dictionaries/run-probe.py /tmp/spanish-probe --image 'Ghidra/Alphasmart 3000/SmartApplets/ThesaurusSpanishtoEng.OS3KApp' --word feliz
```

Use a **new output directory** for each run. The runner verifies image hashes,
uses disposable flash/config/NVRAM and RAM-injected applets, then preserves
`manifest.json`, `results.json`, the generated Lua, and `mame.log`. Bounded
instruction-return predicates replace timing sleeps. Assertions cover caller A5,
stack, RAM and reply guards, output boundaries, explicit expected headwords and
operation-specific edge results. There is no screen/model test oracle.

Local raw evidence is under `.research-work/dictionary-thesaurus/`, including
Ghidra logs and native runs. Failed exploratory runs are retained: `small-probe`
used an unsuitable boot predicate; `small-probe-native` lacked a dispatcher return
frame; `spell-small-api` timed out in selector 2. `small-opposites` reused an
antonym buffer and is superseded by runs with separate output records. These are
not positive qualification results. Original vendor binaries and generated
corpus data are not redistributed in this directory.

See [rhyming dictionary feasibility](rhyming-dictionary.md) for the separate
pronunciation-index experiment and its limits.

## Independent historical resource decoding (2026-12-02)

The six inventoried thesaurus images can be identified and decoded **without
executing provider or ROM instructions**. `thesaurus-resources.py` is a bounded
host decoder derived from the byte-reading/initialization paths, independently
of the live message API. It decodes locally in memory and prints only markers,
counts, family comparisons, and small lookup samples; it does not export vendor
word corpora.

```sh
python3 betawise/research/dictionaries/thesaurus-resources.py
python3 betawise/research/dictionaries/thesaurus-resources.py --native
```

Identification is deliberately limited to hash-verified inventory images:

| Layer | Observable marker |
|---|---|
| Full applet container | BE32 `C0FFEEAD`, declared image length, applet ID `A017` at +14, header version 1 at +16 |
| Older AlphaSmart applet | Version bytes `01 00` at +3C; resource begins at image +53BE |
| Newer Neo applet | Version bytes `01 01` at +3C; resource begins at image +5416 |
| Thesaurus serialized data | First byte **04**, shared by both generations; distinct from applet/header version |
| Neo stripped `.os3kapp.bin` files | Exactly full image `[0x94:-4]` for Small/Large; omitted header and four-byte trailer, not another dictionary format |
| CW_MainDictionary / CW_Topics | Separate provider IDs `9000` / `9001`; blobs at image +106 begin `@AlphaROM@` / `@TopicROM@` |

All offsets in this section are hexadecimal, full-image-relative unless a slice
is shown. The historical full images identify AlphaSmart in their copyright
text; newer ones identify Renaissance Learning. This is image provenance, not a
claim about the origin or licensing of their linguistic data.

### Decoded version-4 layout

Bits are read MSB first. After byte 04, a table repeats a byte character, a
compact integer code length, and that many Huffman code bits. Character zero
terminates the table. The decoder checks unique, prefix-free codes and fails on
unknown/incomplete codes or bounds violations.

A compact integer starts with four bits `n`: if n=0, one further bit supplies
0 or 1; otherwise the value is `(1 << n) | next_n_bits`. After the code table,
a compact integer supplies the initial encoded word width. Each successive
width has a compact word count followed by that many fixed-width Huffman bit
strings; width increases by one per bin. Count FFFF terminates the bins.
Word IDs begin at 1 and follow bin order; zero is reserved. These are encoded
**bit lengths**, not uncompressed character lengths, and IDs are not lexical
sort positions. The end is rounded to the next 16-bit boundary relative to the
resource start; the independently discovered following bytes are the group
stream documented above. Every group member and linked word ID is checked
against the decoded word table.

| Edition | Word entries | Huffman symbols | Groups |
|---|---:|---:|---:|
| Older / newer Small USA | 25,284 / 25,284 | 56 / 56 | 5,747 / 5,747 |
| Older / newer Large USA | 35,709 / 35,851 | 59 / 59 | 5,748 / 5,779 |
| Older / newer Spanish-to-English | 8,961 / 8,961 | 51 / 51 | 4,300 / 4,300 |

Counts are encoded word entries and groups, not definitions or unique concepts.
The group start and count discovered by the host decoder agree with the earlier
native enumeration records for all six images.

### Small observable results and resource relationships

- All four English editions: `happy` finds groups headed `pleasant` and
  `cheerful`, with linked results `disagreeable` and `dejected`. A Small USA
  sample begins `pleasant, happy, ecstatic, joyful`; Large USA instead begins
  `pleasant, happy, ecstatic, likeable`.
- Both Spanish editions: `feliz` finds the group `feliz, happy`, with no antonym.
- The nonexistent input `qzxqzx` matches no groups in any of the six images.

Small USA and Spanish-to-English resources are **byte-identical** between older
and newer applets, despite the 58-hex-byte shift. Even their complete tails from
resource start to image end compare equal. Large USA uses the same version-4
format but different data: the newer edition has 165 added and 23 removed
**distinct byte strings**, net 142 entries, and 31 more groups. Provider-local
IDs and copied entry records must not be transferred across editions/families.

CW resources are a separate family. Their markers and borrowed-blob protocol
neither identify version-4 thesaurus data nor establish a shared internal
format. Lexical overlap alone would not establish common serialization or
interchangeability; this decoder does not decode CW blobs or infer their data
provenance.

With `--native`, fresh disposable Neo 3.15 runs execute each of the six original
provider images through the native dispatcher. The host independently compares
lookup counts, group-stream offsets, word IDs, class bytes, copied headwords,
and complete NUL-delimited related-word lists for the small queries. The
existing provider probe also asserts the expected antonym and missing-word
paths. All six comparisons passed, as did the family and stripped-image checks.
Only the code and this brief result are retained; temporary native captures,
logs, flash and NVRAM are automatically removed. These tests qualify the listed
format/images and queries, not every historical resource or provider UI.
