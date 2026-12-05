# Math Defense sprite benchmark

Measured 2026-12-05 on modeled Neo 3.15 at 33.16 MHz. These are guest execution
times for real packaged code and ROM calls, not host timings or physical panel
response. IRQs are enabled. Each cell is the median of 25 redraws; setup, initial
painting and spawning are outside timing. All active sprites redraw each update.

| Scene | Step | Cached ms | Expression ms | LCD readback ms |
| --- | ---: | ---: | ---: | ---: |
| arithmetic-4 | 1 px | 3.234 | 15.057 | 4.834 |
| arithmetic-4 | 2 px | 3.264 | 15.087 | 4.863 |
| fractions-3 | 1 px | 3.491 | 17.857 | 5.721 |
| fractions-3 | 2 px | 3.548 | 17.915 | 5.779 |
| powers-3 | 1 px | 2.676 | 10.646 | 3.857 |
| powers-3 | 2 px | 2.711 | 10.681 | 3.892 |

| Build | Static applet RAM | ROM |
| --- | ---: | ---: |
| cached | 1044 bytes | 14564 bytes |
| expression | 468 bytes | 14530 bytes |
| screen | 468 bytes | 14770 bytes |

Expression mode reparses, lays out and rasterizes into a 144-byte temporary
bitmap; it does not recalculate the answer. Its layout workspace is also on the
stack. Screen mode captures the old rectangle through ROM RasterOp into the
same-sized stack buffer before moving it. It regenerates from the expression
for newly spawned sprites and full refreshes. Neither mode stores bitmap caches
in A5 RAM. All builds retain game/presenter/SDK state; 468 bytes is not zero RAM.

The beam ends before the target rectangle, including newly appearing sprites
in its lane. This prevents beam pixels from entering a sprite capture. The host
suite explicitly checks a moving sprite under a beam and beam expiry.

Readback is the best measured RAM/time compromise on Neo 3.15: it saves 576
fixed bytes with approximately 1.2–2.2 ms additional redraw work. Expression
rendering adds approximately 8–14 ms versus cached drawing; likely workable at
the present slow animation pace, but not an equivalent CPU cost. Physical input
latency and LCD response have not been measured. Cached remains the default to
avoid adding a newer-firmware requirement to the normal build.

Reproduce from the repository root:

```sh
make -C applets/BrainWise check
python3 applets/BrainWise/tests/benchmark.py
python3 applets/BrainWise/tests/native.py --sprites cached
python3 applets/BrainWise/tests/native.py --sprites expression
python3 applets/BrainWise/tests/native.py --sprites screen
```

Inputs are the configured OS3K toolchain, Pillow, `mame/neodiag`, and the original
Neo 3.15 firmware/AlphaWord files described in the applet README. Tests use fresh
disposable flash/RAM. Benchmark-only hooks and state are excluded from normal
builds; footprint numbers come from the normal images. Each of 18 final screens
passes an independent full-panel pixel comparison using three stable LCD RAM
samples, controller flag checks and cursor hide/restore. No forced refresh is
used for captures. All 450 measured redraws have paired guest markers.

Raw records are temporary by default. `--summary FILE` writes a compact JSON
summary; `--output DIR` explicitly retains a diagnostic run.

Footprints above describe the benchmarked revision. The subsequent launcher
update and SDK linking changes use 976 bytes cached / 400 bytes uncached; see
the applet README. Movement timings have not been remeasured for that revision.

The default build now uses borrowed dialog caches (416 bytes of applet RAM),
while the measured owned-cache comparison is explicitly SPRITES=cached in
build/cached. The borrowed backend has not been added to this timing campaign.
