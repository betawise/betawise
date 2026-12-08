# Fizmo for Neo (experimental)

**Experimental; not included in CI artifacts or general releases.**
It is built by `make all`, or build it separately as described below. Install
`BetaWiseTerminal-Medium.OS3KApp` from the fonts artifact alongside it.
No stories are included.

This port has passed Zork RAM/ROM, save/restore and applet-switching tests in
MAME using the 44×8 monospace display. Physical Neo hardware, other fonts,
broader story compatibility and repeat-session behavior remain unqualified.
Binary story upload and selection still require developer setup; this is not
a finished story-loading workflow. Use disposable stories and saves while
evaluating it. See [MEMORY.md](MEMORY.md) for measurements and test procedures.

Neo frontend for pinned `libfizmo` and `libmonospaceif` submodules, using native
cell drawing and keyboard events rather than ncurses. Private ID FF61.

## Build

From the Betawise root:

```
git submodule update --init applets/Fizmo/libfizmo applets/Fizmo/libmonospaceif
make -C os3k
make -C applets/Fizmo
make -C applets/Fizmo check
```

Output: `applets/Fizmo/build/Fizmo.OS3KApp`. Uses the SDK compiler, linker, CRT
and terminal font provider.

`libfizmo/` and `libmonospaceif/` are pristine upstream submodules pinned to
reviewed post-release commits. [Patch maintenance](patches/README.md) explains
why these snapshots were selected, the release-tag policy and how to refresh
patches from scratch Git commits.

`prepare.py` prepares fresh temporary copies and applies `patches/series` in
two phases. Generator patches emit read-only English locale data; target
patches then adapt the embedded platform and VM. Memory limits and generic
history fixes are separate. No generated locale tables are patched directly.
Each patch carries its base revision, purpose, upstream status and tests.

Make checks an input/output receipt on every invocation. Upstream revisions,
source additions/deletions/content, patches and compiler configuration all
invalidate it. Unchanged inputs preserve object-file reuse. Preparation
rejects dirty or unreviewed upstream sources, failed hunks, fuzz and offsets;
failed preparation leaves no successful receipt. See
[the series](patches/series) and [upstream bases](patches/upstream.json).

The native backend supports cell output, inverse video, rectangular copies and
clears. Libmonospaceif provides windows, wrapping, paging, editing and scrollback.
The 44×8 terminal is qualified by the tests below; 52×9 / 66×10 providers are
available but not covered by this acceptance run. Initial text support is ASCII;
other Unicode becomes `?`. Colour, graphics, sound, timed input and external
transcript/command-record streams are not advertised or enabled.

The interpreter runs on its own 8 KiB stack and yields at input reads. Firmware
callbacks return normally, allowing native applet switching without leaving
interpreter frames on the shared firmware stack. A partial input line and game
state survive focus loss/return. A completed or failed session still requires
fresh applet initialization to start another game.

## Storage and memory

The initial source is a raw binary native file in **Fizmo's file table**, tagged
`5A33`, containing version 3, 5 or 8 Z-code. Blorb/HTML is unsupported. Preflight
rejects unsupported versions and inconsistent/truncated headers. This is not a
polished host upload workflow: do not use AlphaWord text conversion for binary
stories. A future binary uploader should create the Fizmo-owned file, read it
back exactly, then publish its tag. Do not replace the active source during play.

Save files are separate applet-local native files, with names up to 15 bytes.
The default is `save.qut`. Writes cannot target the selected source story.
Save replacement is not power-loss atomic.

`NeoStorySource` provides immutable length and random-access reads. The native
adapter reads by file ID, so firmware compaction can move a RAM story safely.
Only the writable dynamic prefix is copied. Static/code/text bytes use an
8 × 256-byte cache for RAM sources, or direct reads from stable mapped ROM.
Restart and verification still read the untouched original source.

A future resource applet or File Manager archive can select a source with
`neo_use_story_source()` before the session starts. `neo_use_rom_story(bytes,
length)` is the convenience path for a stable ROM extent. The provider and
source must outlive play; `mapped` must never point into movable RAM. With no
explicit provider, the tagged native RAM file remains the default. This port
makes no flash writes or assumptions about archive partitions.

The heap is **64 KiB**, configurable with `HEAP_KIB`. The applet RAM request
includes that entire arena, its private stack and other globals: **90,352 bytes**
in the qualified build. Zork's 11,859-byte writable prefix is already in the
heap; its 73,017 read-only bytes have no working copy. A RAM source still needs
its native file allocation; a ROM source needs none. See
[the memory analysis and real Zork results](MEMORY.md) for full accounting.

`neo_memory` reports active allocations, peak usage,
allocation count and rejections; these figures include allocator block headers.
`neo_stack_peak` reports private-stack canary high-water use separately. It does
not measure the firmware dispatch/interrupt stack outside the interpreter.
Output history is capped at 2,048 Unicode cells, command history at 8 commands,
and undo at one step. Allocation failure ends the session with a RAM diagnostic.

## Validation

From the workspace root, provide Zork I release 88 / serial 840726:

```
python3 betawise/applets/Fizmo/tests/zork.py /path/to/zork1-r88-s840726.z3 --source ram
python3 betawise/applets/Fizmo/tests/zork.py /path/to/zork1-r88-s840726.z3 --source rom
```

The exact checksum, source location, assertions, memory accounting and limitations
are in [MEMORY.md](MEMORY.md). The commercial story is not stored in this repo.
The normal image is rebuilt without the temporary test story after each run.

The independently authored synthetic fixture remains available:

```
python3 betawise/applets/Fizmo/tests/check.py --size 84876
python3 betawise/applets/Fizmo/tests/check.py --size 131070
```

These synthetic tests check native input, save/restore, cursor geometry and six
complete status bitmap references authored in `tests/reference.py`; they are
not evidence for commercial game compatibility. Host `check-source` exercises
immutable sources and invalid headers. `check-locale` tests repeated parameter
substitution and long prefixes in read-only templates. `check-history` stresses ring wraps
and colour state with a small buffer. `check-memory` checks the real RAM/ROM
accessors, cache, source relocation, boundary reads and rejected writes.

All emulator runs use fresh disposable RAM/flash. LCD acceptance uses the
canonical local reader and exact expected text/bitmap assertions, firmware
cursor hiding/restoration and three identical controller samples. Unknown glyphs,
incomplete captures and timeouts fail. No screenshots or model inference are
used as the oracle. Successful runs are deleted by default; `--output NEW_PATH`
retains one, and `--verify-only` rechecks its captured records. See each runner's
help for its argument form. Do not reuse a test output directory as a fresh run.

Remaining qualification: physical hardware, smaller terminal fonts, broader
story compatibility, repeat-session lifecycle and host binary upload/selection.
