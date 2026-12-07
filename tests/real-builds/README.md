# Godbolt-backed production builds

> Historical harness: the current ELF toolchain removed the legacy compiler
> adapter and `tests/rtl-corpus/run.py` / `executable.py` in `5975366`. These
> scripts still import those modules and cannot run against the current tree.
> The offline pipeline tests currently fail during import for that reason.
> Commands and results below describe the earlier campaign, not current
> toolchain qualification. Replaying it requires a separate disposable checkout
> of the original campaign sources, its legacy dependencies and cached inputs.
> Porting the harness to the current ELF build path remains future work.

Build HelloWorld and BetaWise Terminal Medium with all 13 saved m68k GCC
versions (13.1–13.4, 14.1–14.4, 15.1–15.3, 16.1–16.2), then accept the real
packaged images locally:

```sh
# From the betawise repository root. Fetch is explicit; sends these project
# sources and project headers to godbolt.org. No screenshots are uploaded.
python3 tests/real-builds/run.py --fetch

# Replay the entire real build and acceptance matrix without network:
python3 tests/real-builds/run.py

# Run a subset or one phase:
python3 tests/real-builds/run.py --versions 13.1 16.2
python3 tests/real-builds/run.py --accept-only
python3 tests/real-builds/run.py --build-only
python3 tests/real-builds/test_backend.py
```

The full results and provenance are retained in results.json (`results.json`, generated locally).
The completed matrix passed 13 Neo sessions and 26 QEMU font placements, using
78 selected remote C-unit captures and producing 26 packaged images. The backend and remote-preprocessor unit tests also pass. Production RTL eligibility is unchanged.

| GCC releases | HelloWorld ROM bytes | Terminal Medium ROM bytes |
| --- | ---: | ---: |
| 13.1–13.4 | 1438 | 1830 |
| 14.1–14.4 | 1430 | 1830 |
| 15.1–15.3 | 1512 | 1830 |
| 16.1–16.2 | 1498 | 1830 |

Build and API cache directories are ignored, but remain on disk for review and
replay. A clean checkout without the captures must explicitly fetch them first.
The pipeline is invoked directly; it is not part of the normal QEMU check
target. The offline pipeline unit tests require no network or MAME.

## Prerequisites and entry points

Run commands from the BetaWise repository root with Python 3, GNU make, Git,
Pillow, and the initialized applet submodules. The build runner requires local
`m68k-linux-gnu-{as,ld,ar,objcopy,nm,readelf,objdump}` on PATH. Font acceptance
also requires `qemu-m68k` and the compiler selected by `CROSS_COMPILE` (default
`toolchain/build/install/bin/m68k-elf-`). Neo acceptance currently expects the
sibling `mame/neodiag` executable and privately supplied Neo 3.15 System,
SmallROM and AlphaWord images under
`../Ghidra/Alphasmart Neo/SmartApplets/`. The firmware hash is checked; these
private inputs are not distributed with the harness.

Use `--build-only` to omit emulator acceptance. `--accept-only` requires an
existing matching build tree and packaged images; it does not reconstruct them.
A fresh checkout has no remote captures. Explicit `--fetch` permits requests to
Compiler Explorer and sends project C sources and headers there. Cache-only
runs fail when required captures are missing. Historical source snapshots and
captures are local campaign inputs, so an exact historical replay requires
those inputs as well as the authored scripts. A fresh run uses current sources.

The direct Python commands above are the historical entry points. No
`check-godbolt-real-builds` or `check-godbolt-interpreters` Makefile target is
provided. Run the offline pipeline tests separately:

```sh
PYTHONPATH=tools:tests/real-builds python3 -m unittest discover -s tests/real-builds
```

Build trees, API caches, source manifests, JSON reports, diagnostic assembly,
logs and emulator state are generated local outputs and ignored by Git. The
JSON files under `ice/` that define probe cases are authored inputs and remain
versioned. Result filenames mentioned below describe outputs from historical
runs; regenerate them with the relevant runner or supply the original local
campaign inputs. Brief findings remain in these Markdown notes. No generated
report, ROM, saved session or screenshot is required in a source commit.

## Real build path and unchanged eligibility

Each version gets an isolated source/build tree under `build/<version>`. The
original Makefiles, production compiler driver, record creation, link adapter,
layout selection, checked final linking, relocation table generation and OS3K
packaging are used. Six actual C translation units are compiled remotely:

- SDK: os3k_console.c, os3k.c, os3k_display.c and syscall.c;
- applet: HelloWorld.c;
- font: FontApplet.c with the normal Medium font-generation inputs/defines.

The SDK archive contains the production members HelloWorld needs plus its real
crt0.S. Unused SDK members and compiler-rt are excluded rather than compiled
locally or replaced with stubs. GNU ld must resolve all retained references.
This initial target is not a full SDK/compiler-runtime rebuild. The font retains
its normal GOT-free direct entry and PC-relative compilation.

The generated version header is frozen once in `cache/source-version.h` and
recorded in the report, so Git activity during the matrix cannot change applet
metadata between compiler versions. Preserve that file with the cache for offline
replay. The copied SDK Makefile's version-generation recipe is changed only to
preserve this frozen source-repository header; it must not accidentally use
the enclosing disposable directory's Git identity. Input Makefiles/linker/startup
and tool sources are hashed. Source/header/flag request bundles must match across
all versions, preventing drift during the comparison.

The GCC-compatible backend is installed through a disposable CROSS_COMPILE
prefix. All C compilation uses Godbolt; GNU as/ld/ar/objcopy remain local. It
passes the actual target, ABI, optimization and font defines, sends the project
headers through the API's files array, and lets the selected remote compiler
use its own system headers and predefined macros. No local preprocessing or
local C-compilation fallback is used. Assembly files and assembler queries go
to the local toolchain. The font acceptance driver's C is local test code, not
part of the shipped applet/font or SDK archive.

The backend reports its selected remote version to the **unchanged production
compiler_driver.py**. Consequently every GCC 13–16 PIC record retains
`status: unqualified-version`, and no RTL facts are attached to its rewrite
sites. The runner asserts this, hashes the production gate, and checks the copied
driver against the original. Normal assembly-proof optimizations remain enabled.
The stage-2 test-only mechanism for injecting newer RTL facts is not used here.

## Captures and local assembler compatibility

API responses are cached by compiler ID and complete source/header/flag request.
The exact request and losslessly compressed response, unfiltered -dP assembly,
final RTL and invocation provenance are retained. Failures, filtering,
truncation, absent compiler identity and missing final RTL for function-bearing
units fail the build. syscall.c contains only top-level assembler declarations;
GCC legitimately produces no final-function RTL for that unit.

Godbolt's presentation whitespace is normalized to GCC's tab/mnemonic/operand
convention before passing assembly through the production adapter. GCC 15–16
also emit `.base64` for font data, which local binutils 2.40 cannot assemble.
The backend strictly decodes those literal strings into equivalent `.byte`
directives, preserving one line per input line and all data bytes. A unit test
assembles all 256 byte values and verifies exact binary equality. This is a data
encoding adaptation, not a new instruction rewrite or optimization proof rule.

The runner defaults to cache-only use. Failed or absent remote compilation never
silently invokes local GCC on the product's C sources. Backend tests explicitly
exercise missing/failed/truncated/filtered captures, unsupported C fallback,
source/header fidelity and the real production version gate for all 13 versions.

## Local acceptance

**Font:** the existing `tests/fonts/check_minimal_fonts.py` checker executes the
packaged flat image at two ROM/RAM placements. It checks all 256 glyphs against
the original BDF, descriptor addresses and metrics, names/IDs, dirty RAM, getters
before MSG_INIT, repeated initialization, missing faces, status words, guards,
GOT absence, direct-entry RAM requirements and relocation legality. Source,
disassembly, relocation listings, harness ELFs and raw descriptor RAM are retained
under each version's `accept-font/` directory.

**HelloWorld:** a fresh Neo 3.15 MAME session stages the original AlphaWord,
newly built font and newly built HelloWorld into disposable flash. The harness
acknowledges the recovery/restart prompts using the pinned firmware's keyboard
poll PC, stable controller state and ordered key transitions with bounded
frame deadlines. It does not decode firmware menus with the Terminal font.
It waits for firmware registration and the idle PC, then dispatches the packaged
HelloWorld entry with MSG_INIT and MSG_SETFOCUS on a test stack with guarded,
dirty applet RAM. These are real entry/startup and firmware syscall executions,
not locally substituted SDK C functions. Guest registers and scratch RAM are
saved/restored, and the test session never opens a user's saved NVRAM.

Acceptance independently checks zero message status, ABI-preserved registers,
SP, RAM guards and selection of the newly built font descriptor/bitmap by the
SDK. HelloWorld's native PutStringCentered service uses the ROM system font,
not the SDK's Terminal renderer. The explicit font profile is pinned to the
Neo 3.15 ROM hash and descriptor at 0x44af8e: fixed 6x16, 12 bytes/glyph,
bitmap at 0x44a38e (SHA-256 b88c903b2aaafc0dd46189738351640491df33fcc29515cb7be54f07bc65cb9f).
It has unique printable-ASCII glyph patterns. The expected greeting is rendered
independently from that ROM table at x=96, y=0; no expectation comes from a
captured screen.

Cursor geometry is checked **before hiding** (x=168, y=0, correct font/metrics
and a supported native mode). The normal firmware SetCursorMode API is called,
its return and hidden mode observed, three identical controller RAM/flag samples
recorded through NeoLCD.lua, and the original cursor mode restored through the
same API. screen_bitmap.py compares the complete 264x64 raster against the
independent reference. A separate exact 6x16 profile reader requires the expected
44x4 text and rejects unknown/ambiguous glyphs in every sample. No cursor pixels
are erased, no characters are inferred and no screenshots/model inference are
used as an oracle. Raw LCD JSON, decoded text, reference/diagnostic bitmaps,
geometry, applet RAM, commands, logs and assertions stay in fresh `neo-*` sessions.

## Scope

This supplies production build/package and local acceptance evidence for these
two targets with the existing eligibility rules. It does not enable GCC 13–16
RTL optimizations, qualify all applets or compiler-runtime routines, or test
physical hardware. The existing broader Neo REPL suite is not rebuilt by this
initial HelloWorld/font pipeline.

## Interpreter matrix

`interpreters.py` extends the same backend to the pinned UCBLogo sources and
MicroPython's `extra` ROM level. It rebuilds the actual retained SDK and
compiler-rt providers from source, then uses the normal production link/package
path. The provider lists select source files; no local GCC product objects or
stub runtime implementations are imported. The final GNU link must resolve all
references. The previously accepted same-version Terminal Medium image is used
by the Neo fixture.

```sh
python3 tests/real-builds/interpreters.py --fetch
# Cache-only replay; missing captures fail:
python3 tests/real-builds/interpreters.py
python3 tests/real-builds/interpreters.py --apps UCBLogo --versions 13.1 16.2
python3 tests/real-builds/interpreters.py --accept-only
PYTHONPATH=tools:tests/real-builds python3 -m unittest discover -s tests/real-builds
```

The large interpreter trees/captures live under ignored `build-interpreters/`
and `cache-interpreters/`. Remote preprocessing uses the selected GCC's
unfiltered `ppOutput`, including stdin for qstr generation, and validates its
predefined compiler identity. No locally preprocessed generated-header fixture
is substituted for a real build. Host qstr concurrency is capped at two API
clients; target compiler flags and feature eligibility are unchanged. Version
metadata is pinned to the existing MicroPython revision and reproducible date.
Embedded uzlib, re1.5 and crypto C fragments are included as API files, rather
than treated as independent translation units. Dependency sidecars conservatively
list all bundled inputs.

Godbolt's bare-metal GCC uses Newlib headers. `logo_stdio_compat.h` disables
Newlib's stdio macros so Logo's existing out-of-line port stdio implementations
can compile. It is scoped to Logo's core/runtime units; SDK and applet entry
units do not receive it. This changes no optimizer flags or production proof
rules. The existing Logo port remains responsible for the FILE/runtime ABI.

The initial MicroPython VM feasibility matrix is retained in
interpreter-probes.json (`interpreter-probes.json`, generated locally): GCC 13.1–13.4 and 16.1–16.2
crash inside GCC's RTL expansion with the production flags. GCC 14.1–14.4 and
15.1–15.3 compile that unit. These are **compile probes using an existing generated
header fixture**, not clean build or acceptance results. The real-build runner
reports those six releases as blocked and does not claim local acceptance for
them. `--retry-blocked` explicitly attempts fresh builds for those versions too. Diagnostic attempts with `-fno-defer-pop` and `-fno-omit-frame-pointer` on
13.1/16.1 also failed; no workaround profile is adopted. A probe can be rerun
with `probe_interpreters.py --fixture FILE [--fetch]`; FILE explicitly specifies
`cwd`, `env` and compiler `args`, and its referenced generated headers must exist.

Canonical local acceptance runs `check-repl.py --no-build --images ...` against
fresh disposable flash. Logo runs text, exact graphics and workspace cases.
MicroPython runs backspace, editing, terminal, history, completion, interrupts
and modes. The explicit image manifest prevents accidental use of local-GCC
interpreter binaries; a previously accepted Hello image fills the second menu
slot for the MicroPython fixture. All existing cursor/controller assertions,
three identical LCD samples, exact glyph decoding, bounded predicates and
independently authored graphics references remain unchanged.

Interpreter captures use HTTP compression and bounded retries for transient
transport errors. Incomplete transfers never become successful captures.
Godbolt currently enables every RTL dump to enumerate its pane. Interpreter
requests redirect unused pass diagnostics to `/dev/null` and retain the final
pass under `ce.999r.final`; the API returns that complete pass, including library
functions. This avoids hundreds of megabytes of irrelevant intermediate dumps.
dump-transport-smoke.json (`dump-transport-smoke.json`, generated locally) records a remote comparison:
assembly/final RTL match after normalizing compiler heap addresses, and assembled
objects are byte-identical. Default Hello/font requests remain unchanged. Large
interpreter request JSON is losslessly gzip-compressed after capture; cache keys
still cover the exact uncompressed request.

The follow-up clean-header VM matrix (`interpreter-clean-probes.json`, generated locally) repeats all
13 probes with hashes of headers generated through Godbolt GCC 14.1. It confirms
the same six compiler ICEs and seven successful VM compilations; these remain
compile evidence, not seven accepted applications. Reproduce it from an existing
clean staged build with:

```sh
python3 tests/real-builds/probe_interpreters.py \
  --project tests/real-builds/build-interpreters/14.1 \
  --report tests/real-builds/interpreter-clean-probes.json --fetch
```

`--resume` rebuilds an existing staged source snapshot without copying source
files over it; `--accept-only` leaves its build artifacts intact. `--jobs 2`
allows two compiler versions at a time, each with at most two compilation
clients. Version builds and cache captures are locked, successful JSON captures
are installed atomically, and a concurrent reader cannot observe half a cache
entry. The cache-lock contract has an offline competing-reader regression test.
For completed, inactive versions, `compact.py --versions ...` losslessly compresses
old request JSON and preserves interrupted HTTP bytes separately as
`partial-response.json.gz`; partial responses never become successful captures.

The interpreter campaign freezes authored inputs once in
`build-interpreters/source-snapshot/`; hashes are retained in
interpreter-source-manifest.json (`interpreter-source-manifest.json`, generated locally). This run
seeded that snapshot from the first accepted staged build, so concurrent changes
to the live workspace cannot change later compiler versions. Staging verifies
those bytes, with only the documented frozen-version-header recipe and host
qstr concurrency substitutions. Generated probe assembly/metadata and the obsolete
unused static grouped linker script are excluded. Live workspace files are never
rolled back. Each acceptance attempt gets a fresh `run-*` directory and immutable
copies of its packaged images; earlier raw captures and build logs are retained.

The per-project `.ce-profile.json` pins **Logo only** to `gnu17` on every compiler.
GCC 15/16's newer default C dialect rejects Logo's old unspecified-argument
function declarations. Explicit GNU C17 matches the local production baseline
and avoids version-specific source patches. SDK and MicroPython retain their
normal language flags. The exact language flag is included in each API request
and cache key; changing this profile invalidates Logo's staged object files.
This is a language-compatibility setting, not an optimization-eligibility change.
The production GCC 12 RTL gate remains untouched.

The offline backend/preprocessor/input suite contains 14 tests. The Neo reader,
bitmap, memory and graphics regression suite contains 30 tests. Final reports
can be combined with `summarize_interpreters.py --inputs REPORT...`; it checks
accepted image hashes, frozen source inputs, actual C/header/flag profiles,
remote capture identity and unchanged RTL eligibility before reporting totals.


## Baseline interpreter results (before GOT correction)

The audited matrix (`interpreter-results.json`, generated locally) built 20 packaged images and
accepted 18 complete application/version suites. Logo passed on all 13 GCC
versions using the common GNU C17 profile. MicroPython `extra` passed on
14.1–14.4 and 15.2; 15.2's interrupt suite also passed an independent fresh-session
repeat. All versions retain the unchanged production RTL gate and consume zero
newer-GCC RTL facts.

| GCC releases | UCBLogo | MicroPython extra |
| --- | --- | --- |
| 13.1–13.4 | Passed | VM compiler ICE; full build/acceptance blocked |
| 14.1–14.4 | Passed | Passed |
| 15.1 | Passed | Built; Ctrl-C/traceback acceptance failed |
| 15.2 | Passed | Passed, including interrupt confirmation |
| 15.3 | Passed | Built; Ctrl-C/traceback acceptance failed |
| 16.1–16.2 | Passed | VM compiler ICE; full build/acceptance blocked |

The GCC 15.1 optimized image emits garbage before `KeyboardInterrupt:`. GCC 15.3
hits an unknown/ambiguous glyph after Ctrl-C. Both failures retain raw LCD RAM,
decoded output, manifests and logs; neither is accepted or hidden by a relaxed
assertion. The remaining modes cases were run independently after the original
fail-fast suite, and the driver now continues independent cases after a failure.
An offline regression checks that continuation still reports the failed suite.

A GCC 15.1 diagnostic build (`micropython-baseline-diagnostic.json`, generated locally) with adapter
rewrites disabled also fails the interrupt test. This does not isolate the root
cause and is not a qualification build. GNU C17 VM diagnostics (`micropython-c17-probes.json`, generated locally)
do not avoid the GCC 16 compiler ICEs. No optimization workaround or expanded
eligibility rule was adopted. The four GCC 13 Logo images were rebuilt with the
explicit C17 setting and required to match their already accepted immutable
images byte for byte.

The completed report includes both successful and failing compatibility results.
The runner and aggregator return nonzero for requested versions that fail or
are compiler-blocked. A cache-only replay therefore preserves known failures;
it does not silently turn them into passing skips. Run the offline pipeline tests and `interpreters.py` directly to check this
matrix. No network is used unless `--fetch` is explicit.


## Traceback correction

The subsequent [GOT/traceback investigation](GOT-TRACEBACK-FIX.md) found that the
GCC 15.2 baseline also omitted traceback frames. The test now requires both
frames explicitly. Input GOT byte offsets are preserved across ld and repaired
in checked packaging; compiler flags and optimization eligibility stay unchanged.
Use micropython-got-fix-results.json (`micropython-got-fix-results.json`, generated locally) for the
corrected GCC 15 comparison, rather than the historical baseline table above.

MicroPython GCC 13/16 compiler ICE reductions, the 26-check matrix, rejected
ABI/CPU workarounds, and compiler patch candidates are documented in
[ice/README.md](ice/README.md). These compile probes do not qualify new
optimization eligibility.
