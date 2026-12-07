# Neo LCD rendering and keyboard benchmark

Measured 2026-11-30 using original Neo 3.15 firmware executing native 68000
instructions in the local `mame/neodiag` model. These are **modeled guest times**,
not host wall time, physical-device FPS, LCD scan frequency, or panel response.
The driver is a hardware-boot scaffold; its VZ carrier, memory/LCD bus timing,
and optical behavior do not constitute a cycle-accurate physical qualification.
The modeled PLL configuration during these runs yields 33,161,216 Hz.

## Results

The update column is the median of three batch averages, each containing 17
updates. It includes marker/loop overhead and excludes scene setup and input
polling. The keyboard columns measure a physical-matrix A press through the
real ROM scanner and `GetKey(false)`, followed by a bitmap acknowledgment.
They come from nine samples per workload: three repetitions at each of three
injection positions. They are observed maxima, not general worst-case bounds.

| Workload | Guest ms/update | Key accepted, median/max ms | Acknowledgment complete, max ms |
| --- | ---: | ---: | ---: |
| Empty marker/loop baseline | 0.009 | 14.568 / 14.573 | 14.688 |
| Prebuilt full 264×64 bitmap, y=0 | 2.580 | 11.257 / 13.833 | 13.948 |
| Prebuilt 264×63 bitmap, y=1 | 9.046 | 19.927 / 20.769 | 20.884 |
| Compose eight words in C, then aligned full bitmap | 10.355 | 11.354 / 12.195 | 12.310 |
| Erase/redraw one 24×8 word | 0.491 | 14.298 / 14.784 | 14.899 |
| Erase/redraw four words | 1.923 | 12.048 / 13.964 | 14.079 |
| Erase/redraw eight words | 3.338 | 9.323 / 12.389 | 12.504 |
| Change both start-line registers only | 0.012 | 12.920 / 12.928 | 13.043 |
| Scroll and clear newly exposed 264×1 strip | 0.840 | 10.962 / 11.835 | 11.951 |
| Scroll, strip, fixed 264×8 HUD drawn row by row | 12.298 | 14.157 / 26.488 | 26.735 |
| Scroll, strip, fixed HUD drawn in bitmap bands | 2.811 | 8.747 / 11.801 | 12.047 |

The isolated bare-scroll operation measures 8.021 microseconds including its
marker/function overhead; its complete loop above measures 12.041 microseconds.
The empty marked operation measures 4.584 microseconds. Raw measurements are
not baseline-subtracted. The report also gives clock-equivalent cycle counts
(guest time × modeled frequency), not independent hardware cycle-counter reads.

`ScanKeyboard()` plus `GetKey(false)` generally costs 0.841 ms when no event is
delivered, and approximately 0.998 ms on event delivery. The per-run data
contains every measured scan. End-to-end input delays need not increase
monotonically with draw cost: scanner acceptance and polling phase interact.
Slow Keys, Sticky Keys, release events, idle sleep, and auto-repeat all read
disabled in this disposable fixture. Input is polled after every render, with
no 30/60 Hz frame cap. A game should keep scanning while waiting for its next
animation deadline rather than tying scanning to a low frame rate.

## Implications for a typing game

- Use dirty rectangles for a small number of independently moving words. Four
  words take about 1.9 ms per update in this workload, leaving room within a
  16.7 ms software frame budget even after keyboard polling.
- Hardware scrolling is effective for a whole wave moving together. A fixed
  HUD must be repainted as the main display moves; batching that repaint is
  important. A freshly exposed strip alone is much cheaper than a full redraw.
- An aligned full-screen transfer is inexpensive in this model. Its source
  image must already contain the shifted words; moving the *destination* down
  a pixel selects a substantially slower ROM path. The simple per-pixel C
  compositor is deliberately unoptimized and is not a lower bound on software
  composition cost.
- The benchmark does not add new words, delete completed words, query a
  Thesaurus provider, or update gameplay/scoring inside the render interval.
  Those operations need a budget in the eventual game loop.

These measurements support prototyping smooth vertical animation; they do not
establish the panel's usable optical frame rate. A physical-device test still
needs to check moving-text readability, smearing, tearing, and input response.
The lack of Doom videos does not identify which of these costs is limiting.

## Workloads and exact validation

Sources are [the runner](../../tests/mame/asneo/benchmark-lcd.py),
[native C driver](../../tests/mame/asneo/LCDBenchmark.c), and
[Lua observer](../../tests/mame/asneo/LCDBenchmark.lua).

The benchmark uses an explicitly authored monochrome 5×7 font in 6×8 cells and
the words WAVE, TYPE, REEF, FISH. Moving rectangles alternate between adjacent
pixel rows. The erase covers the union of old/new positions. The compositor
clears and rebuilds its 2,112-byte framebuffer and shifts the words in software.
The unaligned full-screen comparison uses 63 rows at y=1 to stay within the
main 64-row ring. None of these cases uses COMS as a scrolling row.

Scroll cases decrement both controllers' start lines. The strip is cleared
before becoming visible. The banded HUD splits across the ring boundary and
uses at most two draw calls; the row baseline issues eight draws. The HUD says
TYPE in the first 24 columns, with the rest of its full-width band blank.
The keyboard acknowledgment writes WAVE at screen coordinate (240,56), also
splitting at a ring boundary when necessary. Its timestamp is the completion
of the guest draw calls, not an optical or host-video presentation timestamp.

Lua observes writes to a private control block to timestamp individual render
and scanner intervals in emulated machine time. Key injection occurs at the
second iteration: before rendering, immediately before scanning, or immediately
after an empty scan. Interrupts remain enabled; idle sleep is disabled through
the firmware API. No queue-injected keystrokes or test-specific firmware shims
replace the native scanner. The total batch time provides a separate check
on the per-iteration intervals.

After the driver returns, the harness checks cursor geometry, invokes the normal
cursor-hide syscall, observes its return, and saves three identical complete
LCD RAM/flag samples using `NeoLCD.lua`. It restores the original cursor mode
through the same API, then restores the capture scratch RAM and guest registers.
All 264×65 visible pixels are compared with independently specified source-word
geometry using `screen_bitmap.py`. Start-line, display/reset/all-points flags,
and the exact returned A key code have additional assertions. Graphics are
validated as bitmaps; there is no guessed firmware-font decoding or vision.
Expected bitmaps are generated from the explicit source fixture and geometry,
never from a failing capture.

The primary run passed 132 cases (33 timing batches and 99 key trials), including
1,299 render intervals. An additional 11 timing cases, each running 66 updates,
passed to exercise ring wraparound and the alternate final word position.
The five generic bitmap-comparator unit tests also passed. No production SDK
or emulator code was changed.

## Reproduce and evidence

From the AlphaSmart workspace, with the locally inventoried firmware,
`m68k-linux-gnu-gcc`/binutils, Pillow, and `mame/neodiag` available:

```sh
python3 betawise/tests/mame/asneo/benchmark-lcd.py \
  --output /tmp/neo-lcd-benchmark-new --trials 3
python3 betawise/tests/mame/asneo/benchmark-lcd.py \
  --output /tmp/neo-lcd-wrap-new --trials 1 --repeats 66 --timing-only
```

Each output directory must be new. The runner creates fresh flash/RAM/config
state and injects only the benchmark into disposable RAM. Boot, execution, and
capture use ordered predicates and bounded deadlines. No user session is read
or changed. ROM hashes are pinned; compiler flags/version, source hashes,
executable hash, generated source/assets, linked 68k binary/disassembly,
timestamp logs, raw LCD records, bitmap hashes, and exact assertions are retained.

The local primary evidence is
`.research-work/neo-lcd-benchmark-20261130/final/`; the wrap validation is in
`wrap-even/` alongside it. Earlier exploratory runs are retained separately.
See the machine-readable summary (`results-summary.json`, generated locally). Vendor firmware and
disposable flash/RAM images remain local and are not included in this research
directory.
