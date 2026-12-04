# BibleWise validation

All tests use local source/glyph assertions; native tests use disposable flash
and RAM. Generated executables, reports and evidence belong under `build/`.
Historical aggregate snapshots were moved to `build/history/` and are not
committed or treated as current release measurements.

Run from the repository root, choosing fresh output directories:

```sh
python3 -m unittest discover -s tests/biblewise -p 'test_*.py'
python3 tests/biblewise/check.py --output tests/biblewise/build/host
python3 tests/biblewise/check-formatting.py --version kjv --output tests/biblewise/build/format-kjv
python3 tests/mame/asneo/check-biblewise.py --case family-picker --output tests/biblewise/build/picker
python3 tests/mame/asneo/check-biblewise.py --case default-font --vendor-font vlarge --output tests/biblewise/build/default
```

Each report-producing runner writes its `results.json` inside the supplied
output directory. Full native suites and optional experiments are described in
[the applet manual](../../applets/BibleWise/README.md) and
[reader research](../../research/bible-reader/README.md).

Empty-verse regression: `test_empty_verses.py` checks leading, consecutive,
trailing and entirely empty canonical slots, including adjacent headings. It
also compiles the production C chapter writer and asserts that empty slots
emit neither superscript verse markers nor blank lines, with verse numbers
enabled and disabled. `test_verse_offsets.py` checks empty-slot bounds.
To verify the affected translations, run `make -C applets/BibleWise VERSION=ESV`
(repeat for NIV and CSB), then run `check-formatting.py` as above with
`--version esv`, `niv` and `csb` and fresh output directories. The formatter
checks every decoded C event against source rows, including empty boundaries.
The search singleton test selects a word from the current translation when
that translation does not contain the traditional `Raca` fixture.

CSB section-heading regression: `test_csb_headings.py` checks all ten reviewed
chapter boundaries, the order before existing headings, unchanged heading
counts and rejection of chapter-end headings. Section introductions tagged
with the preceding chapter in the pinned source are moved to the next chapter
during conversion. No chapter-end heading encoding is supported.

2026-12-04: all 12 host unit tests passed; ESV, NIV and CSB production applet
images built successfully. Empty-slot native-writer assertions passed with
verse numbers enabled and disabled. Each translation also passed all 1,189
chapter-format comparisons and 399 source-oracle search cases.
CSB heading follow-up: all 14 host unit tests passed and the production image
rebuilt with section introductions at the following chapter's start.
The rebuilt CSB also passed all 1,189 chapter-format comparisons and 399
source-oracle search cases.

The italic comparison reports can be regenerated from retained raw suite
folders with `research/bible-reader/smallcaps-italics/summarize.py` and
`compare_followup.py`. Their default outputs are in the helpers' own `build/`
directory. Reports requiring historical evidence are not recreated from current
captures or used as test oracles.
