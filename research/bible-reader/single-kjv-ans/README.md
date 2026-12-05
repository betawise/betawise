# Fresh single-translation KJV: current Huffman versus compact rANS

Retention update (2026-11-30): generated builds, caches and raw test diagnostics were retired after validation. Reports, compact results/provenance and reproduction sources remain; see the [cleanup and unchanged-production decision](../cleanup-20261130.md). Generated paths below identify the original runs or outputs a rerun creates.
Only one study-level `results.json` is retained; repeat records and full build/validation diagnostics are generated under ignored `build/`.

Measured 2026-11-30. This is a fresh standalone KJV build and fresh Neo/MAME timing run. It does not reuse the older single-Bible ANS timings or the two-translation predictor measurements. Production applet/UI code was not changed.

Results, validation counts and compiler/source provenance: [results.json](results.json); [all 38 codec/compiler combinations](tables.md). Generated containers, source snapshots, ELF files and raw run records were retired from ignored `build/` after validation. Compact compiler/source provenance, measurements and verification summaries remain alongside this report.

Current Huffman remains the smallest complete standalone KJV backend. Compact rANS offers a speed/ROM tradeoff; it does not reduce total ROM in this experiment. The earlier native multiply speed advantage is present at `-Os`, but smaller against current Huffman at matched `-O2`.

| Codec | Data ROM, Full index included | Change vs Huffman | Decoder code, `-Os` | Psalm 119, `-Os` | Psalm 119, `-O2` |
|---|---:|---:|---:|---:|---:|
| huffman | 1,273,960 B | +0 B | 1,953 B | 657.5 ms | 533.0 ms |
| rans20-block32 | 1,276,413 B | +2,453 B | 2,357 B | 682.5 ms | 613.7 ms |
| rans20-block16 | 1,278,457 B | +4,497 B | 2,357 B | 621.8 ms | 576.6 ms |
| rans16-cdf | 1,283,015 B | +9,055 B | 2,357 B | 595.2 ms | 567.7 ms |
| rans16-bucket8 | 1,283,531 B | +9,571 B | 2,357 B | 527.2 ms | 501.8 ms |
| rans16-flat | 1,414,087 B | +140,127 B | 2,357 B | 470.4 ms | 447.8 ms |

The practical compact speed option is `rans16-bucket8`: **0.75% more data ROM**, 19.8% less Psalm 119 decode time at `-Os`, and 5.9% less at matched `-O2`. `rans16-flat` is faster still (28.5% less time at `-Os`), but adds 136.8 KiB of data ROM. The smallest rANS variant, `rans20-block32`, adds 2.4 KiB while taking about 3.8% longer at `-Os` and 15.1% longer at `-O2`. These percentages describe this chapter, not application load/render time.

At `-Os`, decoder state is **220 B Huffman / 230 B rANS**; observed stack including that state is **388 / 400 B**. At `-O2`, observed stack is **332 / 348 B**. Full search state including its embedded decoder is **840 / 850 B**. Both use **zero heap and zero RAM-resident probability/lookup tables**. The unchanged Search.c object adds 4,229 B at `-Os` (5,185 B at `-O2`). A data-plus-decoder-plus-search object budget is 1,280,142 B for Huffman versus 1,290,117 B for the compact speed option at `-Os`; final applet linking/UI costs are outside this measurement.

For standalone KJV, keep current Huffman when ROM is the priority. Consider the 256-bucket rANS variant only if the measured CPU saving is useful enough to justify the modest ROM increase; confirm it in a real applet integration before changing the production codec. The multi-translation predictive result remains a separate question because its conditional alphabet and models differ.

## What is included

Every data-ROM total contains the complete standalone container, its chapter index, the **253,383-byte Full search index**, 6,144-byte grammar-pruning summary and 2,378-byte verse map. All probability tables, inverse lookup tables, frequency tables, block prefixes, model headers, alignment, per-chapter initial states and encoded bytes are charged. There is no second translation or shared external dictionary/model.

The current production Huffman source is copied unchanged. Both codecs retain its 14,300-entry front dictionary, 2,048 phrase rules, 256-slot ROM spelling cache, original root IDs, metadata, chapter/verse boundaries and inline formatting. Only the entropy representation and entropy-reader initialization are replaced for rANS. The index files are byte-identical and used through the original Search.c API. Both output native text bytes, including style/layout controls; neither time includes firmware text insertion, rendering or UI work.

The fresh KJV has 1,189 chapters, 608,879 encoded roots, 16,334 used root IDs in a namespace of 16,348, and 4,185,428 output bytes. The large root alphabet matters: a 14-bit normalization gives almost every symbol frequency one. At 16 bits the normalized probabilities still increase payload cost; 18–20 bits improve that cost but need a wider representation of cumulative starts. The compact high-precision variants use 16-bit frequencies plus 32-bit block prefixes instead of a full wide CDF. A 20-bit model still uses a native **16×16 MULU**, because its maximum frequency is 16,818 and the state quotient fits in 16 bits. Disassembly confirms MULU and no multiplication/division runtime helper.

## Methods and limits

Probability precisions: 14, 15 and 16 bits, each with binary CDF search, 16-bucket search, 256-bucket search and a direct inverse table; additionally 16, 18 and 20 bits with 16- or 32-symbol frequency blocks. Model/table sizes in the full table include the lookup bytes rather than adding them twice. The same rANS executable supports all variants, so its code size includes all these paths.

The baseline uses current production `Decoder.c` at production `-Os`; the matched `-O2` rows show the compiler effect. Both are freestanding m68000 builds with GCC 12.2.0, matching short-enum/soft-float/omit-frame-pointer flags. SDK separate-data relocation (`-msep-data`) is omitted for both diagnostic executables. These are current-source backend comparisons, not an exact installed SmartApplet binary or its package, fonts, SDK/UI code, relocation tables or linker layout. Decoder code size is the complete decoder object's text/constant size, including the APIs retained for search. Search object code is reported separately. Their sum with data is an object-size budget, not a measured final linked applet; shared memory/runtime support (including the search object’s multiply helper) and final alignment are outside that sum.

Native timings use original Neo 3.15 firmware on Neo/MAME, disposable Flash/RAM, bounded firmware-ready predicates, and emulated instruction time between memory-write phase taps. Each timing includes fresh decoder initialization, opening the chapter, grammar expansion, dictionary/cache spelling and writing the complete output. Genesis 1, Psalm 119, John 3 and Psalm 117 are each repeated three times. Reported values are medians. The Full search resources are staged in Flash but searches are outside the timed interval.

No LCD or model/vision oracle is used. Every native output is compared byte-for-byte against independently parsed current KJV formatting output; raw output, hashes and 60-byte control records were captured during validation; compact hashes/results remain after cleanup. All 19 containers separately pass host decoding of **all 1,189 chapters** (22,591 exact chapter checks), plus 133 Full-index first-result compatibility checks covering word, phrase, wildcard, nearby and absent queries. All three repeats produced identical emulated times. The native timing suite covers 456 complete chapter decodes, not every chapter and not native search performance.

RAM is measured as the Neo ABI decoder/search struct size and an observed stack watermark over the four timed chapters. Search state already embeds decoder state. Stack includes the decoder struct and harness call frames, so these must not be added again. Neither decoder allocates heap or copies its model into RAM. The diagnostic 65,536-byte output capture is additional benchmark RAM; the decoder API itself emits one byte at a time. Production whole-chapter editor/file buffers, firmware RAM and UI state are outside these backend figures. The observed stack maximum is not a proof of a worst-case bound over every possible input.

## Reproduce

From the workspace root:

```sh
python3 betawise/applets/BibleWise/build_data.py --version kjv --output betawise/research/bible-reader/single-kjv-ans/build/data
python3 betawise/research/bible-reader/single-kjv-ans/prepare.py --data --compile
python3 betawise/research/bible-reader/single-kjv-ans/verify.py
python3 betawise/research/bible-reader/single-kjv-ans/run_neo.py
python3 betawise/research/bible-reader/single-kjv-ans/summarize.py
```

`run_neo.py` skips completed runs; remove its generated run directory to obtain fresh timings again. Each `neo.py` invocation refuses an existing output directory. Two independent emulator groups run concurrently; CPU/host scheduling does not alter emulated instruction timings. The reusable Neo boot/timing harness comes from the earlier [predictive ANS study](../multi-translation/prediction/ans/neo.py), while containers, decoder code, expectations and measurements here are new. It preserves raw RAM/control records and uses neither saved user Flash nor saved sessions.
