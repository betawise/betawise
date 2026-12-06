# Borrowed packed word lists

Implementation and acceptance, 2026-12-05. This supersedes the proposed storage
lifetimes in BETAWRITER-WORD-MENUS.md; the dense renderer remains unchanged.

## Storage and lifetime

`WordTools.c` retains a pointer to a single 896-byte span obtained through the
existing `BorrowForegroundStorage` SDK call. Its union contains either the
64-by-10-byte thesaurus category records or a `PackedWords` value. There is no
permanent category array, decoded result array, label cache or choice-pointer
array. No newer-ROM scratch query, screen-save borrowing, temporary file,
clipboard scratch or heap fallback is used.

The packed format has a four-byte count/bit-length header and 892 payload bytes.
NUL, a–z, space, hyphen, apostrophe and period occupy five bits each; the remaining
five-bit code introduces an eight-bit literal. Case, accents, byte values, word
order and word boundaries are preserved. All six inventoried editions fit:
Small USA peaks at 469 payload bytes, Large USA at 605 and Spanish-English at 82.
The largest full packed value is therefore 609 bytes, including its header.

Categories and words need not coexist. The selected ten-byte category record,
antonym record, selection ordinals, query, editable fields and session policy
remain ordinary applet state. Returning to categories reruns the saved query.
A four-byte reader cursor tracks the next word and bit position during sequential
layout scans. Backward/random reads restart as needed. This avoids repeatedly
decoding every prefix when measuring and painting a large menu.

Native requests finish before acquiring the shared span. Category output uses
a 640-byte automatic array; related words/suggestions use a 1,024-byte automatic
buffer. Both have checked canaries. Separate non-inlined loaders keep these
large automatic objects out of ordinary navigation frames and prevent their
lifetimes from overlapping. Related-word requests now pass the actual buffer
capacity instead of a hard-coded 4,096. No pointer into an automatic result or
provider-owned suggestion string is retained after the loader returns.

A failed/truncated native result or packed-buffer overflow exposes no partial
list. The codec clears its header on failure. Oversized lists produce
`WRITER_ERROR_WORD_LIST_SIZE` / “Word list exceeds supported size”; they do not
borrow user file capacity or silently discard entries. The `WORD_RESULT_BYTES=8`
build is only a reproducible capacity-failure fixture; normal builds use 1,024.
Existing dictionary file-memory guards and user-dictionary behavior are retained.

## Invalidation

Every refresh invalidates the pointer, kind and reader cursor before the generic
font-refresh branch can run. The word-tool refresh path redraws and rebuilds the
needed cache. This includes returning to a list after an action, editable field,
confirmation or notice screen. Query text, chosen replacement and ordinals are
not stored in the disposable span. Context display and dictionary-add operations
also invalidate it before invoking other firmware paths. Focus loss/cancellation
retire the cache and selected-record validity; beginning a new operation starts
fresh. Cached pointers never survive as claimed ownership across applet switches.

Acquisition leaves the ordinary dialog item count zero. The owned menu renderer
does not construct a native dialog over the borrowed bytes. Acceptance checks
that the item count remains zero and that inactive word tools retain no pointer.
The independent screen/packed-byte oracles do not derive expected data from the
captured cache.

## Compatibility and memory

The normal Neo image was exercised on both Neo 3.15 and Neo 3.01. The latter has
native editor fonts but lacks the later system/small-font pointer queries.
`FontMenuApply` now preserves its initialized native faces when an optional
query supplies no pointer. Word menus use their four-row native fallback there;
no newer font or allocation API is required. AS3000 uses the same packed codec
and borrowed lifetime with its native four-row renderer.

| Target | BSS after dense menus | BSS after packed storage | Reduction |
| --- | ---: | ---: | ---: |
| Neo A000 | 7,768 | 3,052 | 4,716 bytes |
| AS3000 A000 | 7,724 | 3,008 | 4,716 bytes |

Initialized data remains 252 bytes. Including the earlier removal of category
labels/pointers, Neo BSS has fallen from 12,500 to 3,052 bytes. These are installed
applet reservations; bounded callback stack storage is drawn from the existing
firmware stack reserve rather than adding another reservation from user files.
The 500-byte Ignore All set remains session state, not disposable cache data.

## Validation methods

`applets/BetaWriter/tests/packed_words.py` compiles the actual production C codec
for a host runner and compares it against the independent Python encoding. All
31,621 group lists in six hash-checked editions round-trip and match encoded
bytes. Reads run in forward and reverse order; arbitrary nonzero byte values,
empty lists, both spelling delimiters, malformed/truncated input, output bounds,
unsupported lengths/counts, packed overflow and canaries are checked. No decoded
vendor corpus is saved in the repository.

Native tests additionally compare the captured big-endian cache header and
payload against that independent encoding. Exact screen references use verified
ROM font assets and explicit expected selections. Neo uses public cursor hiding,
three equal controller-RAM/flag samples and restoration; the normal RAM/caret,
source, clipboard, journal and font assertions remain in place. AS3000 compares
exact controller DDRAM and independently replays journals.

Refresh fixtures call the real SDK borrowing helper, overwrite all 896 bytes,
then call the real applet refresh handler. They preserve guest registers and
scratch RAM and explicitly select the applet's A5 for C calls. Tests cover
categories, word pages, spelling edit/confirmation, and pending actions followed
by cancellation back to the list. File counts and clipboard contents are checked;
word-list browsing creates no scratch file and does not use the clipboard.

Stack write observers track SP through real callbacks and their native provider
calls, including interrupts. A separate patterned 512-byte guard starts at the
native reserved-stack boundary (0x7D800 on Neo, 0x3D800 on AS3000). The
reserve is 0x2800 (10,240 bytes, or 10 KiB) on both devices, extending to
0x80000 on Neo and 0x40000 on AS3000. It is shared by firmware, callbacks
and interrupts, rather than being a private 10 KiB applet stack. Every checkpoint
checks the guard, and the verifier requires at least 1 KiB of remaining reserved
stack. The AS3000 injected refresh callback starts lower in that same reserve,
so its aggregate margin is conservative. Test-only calls and RAM reads are not
production hooks. Observed high-water marks are evidence for these exercised
paths, not a proof about every firmware interrupt path or unknown provider.

Neo 3.01 has its own hash-pinned flash placement, registry/cursor addresses,
font oracle and readiness predicates. Its keys are held sixteen frames to give
the older keyboard scanner a complete press, below the repeat threshold. The
focused `packed-portable` suite exercises the largest Small-USA list, column and
page bounds, destructive refresh, spelling, correction and undo without requiring
newer-ROM menu features.

## Reproduction

From the workspace root, run emulator suites sequentially or with low concurrency:

```sh
python3 betawise/applets/BetaWriter/tests/packed_words.py
make -j4 -C betawise/applets/BetaWriter -o FORCE_WRITER_OPTIONS
python3 betawise/tests/mame/asneo/check-writer.py --case word-menu --dictionary large --no-build --host-timeout 1800 --output /tmp/writer-packed-large
python3 betawise/tests/mame/asneo/check-writer.py --case packed-portable --rom neo_3_01 --no-build --host-timeout 1800 --output /tmp/writer-packed-old
python3 betawise/tests/mame/asneo/check-writer.py --case spelling --no-build --host-timeout 1800 --output /tmp/writer-packed-spelling
python3 betawise/tests/mame/asneo/check-writer.py --case spelling --dictionary large --font sans --no-build --host-timeout 1800 --output /tmp/writer-packed-spelling-large
python3 betawise/tests/mame/asneo/check-writer.py --case thesaurus --no-build --host-timeout 1800 --output /tmp/writer-packed-thesaurus
python3 betawise/tests/mame/asneo/check-writer.py --case thesaurus-spanish --dictionary spanish --no-build --host-timeout 1800 --output /tmp/writer-packed-spanish
python3 betawise/tests/mame/asneo/check-writer.py --case fonts-wordtools --no-build --host-timeout 1800 --output /tmp/writer-packed-fonts
make -j4 -C betawise/applets/BetaWriter AS3000=1 -o FORCE_WRITER_OPTIONS
python3 betawise/tests/mame/asma3k/check-writer.py --case spelling --no-build --output /tmp/writer-packed-as-spelling
python3 betawise/tests/mame/asma3k/check-writer.py --case thesaurus --dictionary large --no-build --output /tmp/writer-packed-as-thesaurus
python3 betawise/tests/mame/asma3k/check-writer.py --case foundation --no-build --output /tmp/writer-packed-as-foundation
```

AS3000's one-MiB flash cannot accommodate both Large dictionaries plus the applet;
the harness installs the selected Large provider with the other Small provider.
Large-edition expected lists come from the independent resource decoder.

Capacity rejection, using distinct build/output directories:

```sh
make -j4 -C betawise/applets/BetaWriter BUILD_DIR=build/word-limit WORD_RESULT_BYTES=8
python3 betawise/tests/mame/asneo/check-writer.py --case word-limit --no-build --image-dir betawise/applets/BetaWriter/build/word-limit --output /tmp/writer-packed-limit
make -j4 -C betawise/applets/BetaWriter AS3000=1 BUILD_DIR=build/as-word-limit WORD_RESULT_BYTES=8
python3 betawise/tests/mame/asma3k/check-writer.py --case word-limit --no-build --image betawise/applets/BetaWriter/build/as-word-limit/BetaWriter.OS3KApp --output /tmp/writer-packed-as-limit
```

All sessions use disposable flash/RAM. Generated captures, packed bytes and logs
are disposable after the run is summarized; no model or vision oracle is used.
The optional host timeout bounds wall-clock execution on a busy shared host;
guest-time deadlines, exact assertions and the 300 ms navigation ceiling are
unchanged. Over-parallelized initial runs hit the original host timeout and were
rerun with bounded additional host time; those incomplete runs are not passes.

## Result summary (2026-12-05)

Passed native Neo 3.15 A000: largest-Large list/menu and destructive refresh 40
checkpoints, Small and Large spelling 66 each, thesaurus/actions 34, Spanish
translation 8, owned-font plus shared search storage 11, and capacity rejection
7. The largest native list had 109 words; the complete encoded cache matched the
independent byte oracle. Its maximum navigation callback was 72.294 ms against
the unchanged 300 ms ceiling. The complete Small/ Large spelling cases include
long source scanning, selection scope, low-memory rejection/retry, protected
policy, native dictionary changes, correction and journal undo/redo.

Passed native Neo 3.01, using the same normal image: focused portability 20
checkpoints, including destructive category/list/suggestion refresh, paging,
correction and undo. Exact ROM-font bitmaps and independent native source/caret
assertions passed. Maximum observed navigation callback was 64.951 ms.

Passed AS3000 A000: spelling 16, Large thesaurus with destructive refresh 16,
shared foundation/history/file operations 25, and reduced-capacity rejection 14.
All AS3000 checks used exact DDRAM and independent journal/source assertions.

The production C codec also passed all 31,621 group lists against independent
packed bytes and decoded words, with forward/backward cursor reads and the
malformed/overflow/canary cases. The maximum packed payload remained 605 bytes.
No temporary-file fallback exists. No scratch filename appeared, and explicit
clipboard/file-count assertions passed in the cache and capacity-failure suites.

Observed stack margins above the native reserved boundary:

| Exercised target/path | Lowest observed SP | Remaining reserve | Largest callback descent |
| --- | ---: | ---: | ---: |
| Neo 3.15, complete spelling | 0x7F760 | 8,032 bytes | 2,078 bytes |
| Neo 3.01, portable word tools | 0x7F824 | 8,228 bytes | 1,886 bytes |
| AS3000, spelling plus injected refresh | 0x3F54C | 7,500 bytes | 2,078 bytes |
| AS3000, Large thesaurus plus refresh | 0x3F644 | 7,748 bytes | 1,830 bytes |

Every 512-byte stack guard remained intact. The supported-ROM runs qualify the
bounded 1 KiB temporary buffer on the exercised firmware/provider paths, not
unknown firmware versions or arbitrary future larger providers. Those providers
are rejected explicitly if they exceed the configured bounds. Both normal
images and both reduced-capacity test variants build with the native toolchain;
C compilation has no new warnings (the existing libgcc GNU-stack link warning
remains). No production firmware hooks, ROM patches, SDK storage changes or
unrelated applet changes were introduced.
