# Archived native multi-start placement experiment

**Not part of the production toolchain.** The previous fast placement search
is retained: the extra maintenance was not justified by the small ROM gain.
The patch, isolated study/benchmark runners and two native tests are preserved
here for further research; production builds and tests do not reference them.

The experiment adds three deterministic search streams to BFD/ld, seeded from
the incumbent and an affinity graph. It explores insertions, block moves,
swaps and reversals with integer cooling and a soft cycle penalty. Saved
candidates and final relaxation retain the incumbent's cycle bounds; fixed
PC-relative ranges and fallthrough chains remain protected. GAS, GCC, objcopy,
libgcc and A-line stubs are unchanged; no islands are introduced.

## Recorded result

Measured against `7d194cf`, with identical frozen inputs (details in
[results.json](results.json)):

| MicroPython profile | 8,192 proposals/start | 22,000 proposals/start |
|---|---:|---:|
| Minimal | -16 ROM bytes | -16 ROM bytes |
| Core | -8 | -16 |
| Basic | -12 | -20 |
| Extra | -20 | -24 |

RAM is unchanged. The 28-image cohort saves 56 / 78 ROM bytes respectively;
full search additionally saves two bytes in DebugTool. Other applets and all
19 fonts are unchanged. Profiles are installation alternatives, so the cohort
sum is not a saving available on one device.

Three alternating paired timing rounds measured Extra at **11.850 → 12.446 s**
median wall time (CPU **11.396 → 12.408 s**). The sum of all 28 per-image wall
medians was **25.883 → 26.978 s**. Timing excludes compilation and packaging.
The native suite passed 40 tests with one optional-math skip; Neo acceptance
passed 127 local deterministic assertions. All 29,063 declared sites obeyed
the prior winner's cycle bounds, including at the larger budget. Default ELF
and packaged images repeated exactly; opt-out restored the old output exactly.
The full mapper/scorer oracle also passed complete Extra and Basic links.

The production fast linker has been rebuilt: all 28 complete ELF files and
packaged images match the pre-experiment baseline byte-for-byte. Its native
suite passes 38 tests with one optional-math skip; both archived tests pass
against the preserved experimental linker.

## Reproduce separately

Run from the repository root with matching production patches and fresh paths.
Later compiler inputs can change the measured gains. Keep research tools out of
the production installation; the patch is deliberately absent from build.sh.

```sh
archive="$PWD/research/toolchains/native-multistart"
tools=/tmp/os3k-multistart-tools
study=/tmp/os3k-multistart-study
TOOLCHAIN_WORK="$tools" JOBS=4 ./toolchain/build.sh all
python3 "$archive/study.py" freeze --work "$study" --prefix "$tools/install"
patch --batch -p1 -d "$tools/binutils-2.40" < "$archive/binutils-2.40-multistart.patch"
printf 'research-multistart\n' > "$tools/binutils-2.40/.os3k-patched"
make -C "$tools/build-binutils" -j4 all-ld
make -C "$tools/build-binutils" install-ld
python3 "$archive/study.py" relink --work "$study" --prefix "$tools/install" --mode search
python3 "$archive/study.py" relink --work "$study" --prefix "$tools/install" --mode full --search-steps 22000
python3 "$archive/benchmark.py" --work "$study" --after-prefix "$tools/install" --output /tmp/multistart-timing.json
python3 "$archive/check.py" --prefix "$tools/install/bin/m68k-elf-"
python3 tests/toolchain/accept.py --artifacts "$study/artifacts/search"
```

Small inputs cap each start at 2,048 proposals; cooling resets every 1,024.
`--os3k-no-multistart` selects the control algorithm. Larger budgets are
heuristic explorations, not a promise of monotonic gains. The old Python/GOT
[search](../../function-placement-extra/ORIGINAL-SEARCH.md) inspired the policy;
this patch does not reproduce its RNG trace or island model. Generated builds,
images, site dumps, timing logs and Neo captures are disposable, not archived.
