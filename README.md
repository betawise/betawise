<img src="logo.svg" alt="BetaWise" width="360">

Custom applets for the **AlphaSmart 3000, NEO, and NEO2**, plus an SDK and research
for people who want to make their own.

## Download applets

You don't need a compiler to use BetaWise applets.

- **Latest release: [v0.3](https://github.com/betawise/betawise/releases/tag/v0.3).**
  Download the `betawise-applets-*.zip` asset for MicroPython, UCBLogo, terminal
  fonts, Hello World, and DebugTool. No GitHub account is needed. Unzip it to
  find the `.OS3KApp` files. GitHub's “Source code” downloads are for developers.
- **Latest development builds:** open [CI runs](https://github.com/betawise/betawise/actions/workflows/ci.yml),
  choose a successful run for `master`, and download its `betawise-applets-*`
  artifact. GitHub requires you to sign in to download artifacts, and older
  artifacts may expire. These builds include work newer than the releases.

## Installing custom applets

**Current Neo / Neo2 development applets with small-font menus or lists require
System 3.7 or later; full acceptance is tested on US System 3.15.** This includes
BetaWriter, BibleWise and the Neo FileManager interface. There is no normal-font
fallback in the shared small-font list renderer. Other language ROMs and older
versions still need full applet qualification. Neo USB transfer has a separate,
stricter firmware/controller qualification documented by FileManager.

The small-font service is present by sampled 3.7 and absent on 3.4; its exact
introducing release is not established. RasterOp alone works on sampled 3.4,
and an unsupported scrollbar flag is harmless. Neither justifies requiring
3.15. These requirements describe development builds, not a new compatibility
claim for the older v0.3 release.

AS3000 support uses separate compatible builds and System 3.01. The Neo-required
header flag distinguishes hardware, but does not enforce a minimum System
version. There is currently no general runtime minimum-version check.

Connect your device with a USB cable and back up your documents before changing
installed applets. Choose an installer below.

### Linux / macOS: neotools

[neotools](https://github.com/lykahb/neotools) is a command-line alternative to
Manager for the AlphaSmart 3000, NEO, and NEO2. Applet installation is marked
as experimental, but it is verified working by many users.

On Debian/Ubuntu, install Python's virtual-environment support and libusb:

```sh
sudo apt-get install python3-venv libusb-1.0-0
```

On macOS, install Python 3 and libusb with [Homebrew](https://brew.sh):

```sh
brew install python libusb
```

Then, on either system, install neotools in its own environment:

```sh
python3 -m venv ~/.venvs/neotools
source ~/.venvs/neotools/bin/activate
python -m pip install neotools
```

With your device connected, check the connection, export your AlphaWord documents,
and install a downloaded applet (replace the example path with your own):

```sh
neotools info
mkdir -p ~/neo-backup
neotools files read-all --path ~/neo-backup/
neotools applets install ~/Downloads/HelloWorld.OS3KApp
```

Read and answer the installation confirmation, then wait for completion before
disconnecting. To use neotools in a new terminal, run the `source` command above
again. For Linux USB permission errors, follow the upstream
[udev instructions](https://github.com/lykahb/neotools#access-denied).
The document export saves AlphaWord text; it is not a complete device backup.

### Windows: NEO Manager / AlphaSmart Manager

Use NEO Manager for NEO/NEO2, or an AS3000-compatible AlphaSmart Manager with
System 3 firmware for the 3000. The legacy
[NEO Manager download page](https://support.renaissance.com/techkb/techkb/13002475e.asp)
may no longer be available.

Once Manager recognizes your device:

1. Choose **File → Add to Applet List…** and select the `.OS3KApp` file.
2. In **SmartApplets**, select the applet and click **Add**.
3. In **Send List**, click **Send** and wait for completion.

Leave **Delete SmartApplets that are not in the Install List…** unchecked
unless you intend to remove other installed applets.

If you can't get Manager working, neotools is another option and can run
natively on Windows with Python and a suitable USB backend. See the
[neotools commands above](#linux--macos-neotools) and the
[PyUSB installation guide](https://github.com/pyusb/pyusb#installing) for USB
backend setup.

### After installation

Disconnect the USB cable, press **Applets**, and choose the installed applet.
On NEO/NEO2, also install `BetaWiseTerminal-Medium.OS3KApp` for MicroPython and UCBLogo.
The AS3000 uses its built-in text display and does not need this font applet.
The [font guide and visual specimens](fonts/README.md#font-specimens) describe the optional
Small and Tiny variants; install only one font variant at a time because they
share an applet ID.

## What can I run?

✓ = supported model; — = not supported. These columns describe applet
compatibility, not a claim that every model has been tested on physical hardware.
AS3000 applets require System 3 firmware.

| Applet | 3000 | NEO | NEO2 | What it does |
| --- | :---: | :---: | :---: | --- |
| [MicroPython](applets/MicroPython/README.md) | ✓ | ✓ | ✓ | An interactive Python prompt, with four profiles to choose from. See the guide for features, keys, and limitations. |
| [UCBLogo](applets/UCBLogo/README.md) | — | ✓ | ✓ | Turtle graphics and small Logo procedures. Requires the NEO graphics display. |
| [BrainWise](applets/BrainWise/README.md) | ✓ | ✓ | ✓ | Math Defender, Number Hunter, Word Defense and Word Hunter, with optional installed-Thesaurus groups. Separate Neo graphics and AS3000 text builds. |
| [BetaWise Terminal](fonts/README.md) | — | ✓ | ✓ | Monospaced fonts for more characters on the screen; also usable in AlphaWord. |
| [BetaWise reading fonts](fonts/README.md#font-specimens) | — | ✓ | ✓ | Serif, Sans, Book and Mono in four sizes, with bold and italic styles. |
| [Hello World](applets/HelloWorld/README.md) | ✓ | ✓ | ✓ | A minimal demonstration applet and starting point for developers. |
| [DebugTool](applets/DebugTool/README.md) | ✓ | ✓ | ✓ | Low-level tools for firmware and SDK development. |
| [File Manager](applets/FileManager/README.md) | ✓ | ✓ | ✓ | An experimental file browser with rename, move, and delete operations. Read its prototype limitations before use. |

To open the applet chooser at power-on, hold **Left Shift + Tab** while turning
on the device.

## Build from source

The supported compiler is the repository's patched **m68k-elf GCC 12.2.0**
with binutils 2.40. Build it from the checksum-pinned releases before building
applets; a stock Linux or ELF compiler cannot replace it. The compiler and
linker perform address generation, relaxation, placement and pointer-fixup
emission directly. GAS and objcopy are unchanged; no Python code conversion
or ELF rewriting is used.

On Debian/Ubuntu, install the host dependencies listed in the
[CI workflow](.github/workflows/ci.yml). From a Git checkout with tags:

```sh
make submodules
make toolchain
make -j4
make check
```

The `submodules` target initializes only this repository's direct dependencies
with `git -c submodule.recurse=false submodule update --init`. Do not use
recursive checkout (or `git clone --recurse-submodules`): MicroPython's nested
dependencies are unnecessary for OS3K. A failed recursive checkout can
be resumed with `make submodules`; already downloaded nested dependencies
can remain in place.

The build selects `toolchain/build/install/bin/m68k-elf-` automatically.
Applet images appear under `applets/<name>/build/`; fonts appear under
`fonts/build/`. [Toolchain documentation](toolchain/README.md) describes
configuration, ABI changes and validation. Python remains a host tool for
font generation, source preparation and tests, not target-code conversion.

### Build platforms

Linux is covered by CI. macOS and Windows through WSL use the same ELF target;
macOS needs GNU make and the host libraries described in the toolchain guide.
Native Windows/MSYS2 builds have not been qualified. Prior stock-toolchain
experiments are historical, not supported alternatives to the patched compiler.

### SDK notes

The normal link uses firmware libc and the toolchain's libgcc. It does not link
Newlib libc, a reentrancy structure, compiler-rt, or global libm. MicroPython
retains its bundled math; Logo retains its compact math implementation.

The embedded ELF ABI returns pointers in D0. The SDK transparently adapts the
six markup aggregate calls from ELF hidden A0 storage to ROM hidden A1 storage.
All SDK objects, libraries and applets must be rebuilt when migrating; old GOT
objects are rejected by the OS3K linker. The A5 base remains unchanged.

OS3K applets must support two-byte alignment for their RAM and flash bases.
Firmware placement may put either base two bytes past a four-byte boundary,
even when the linker aligns offsets within an applet image.

Neo small-font menus share [SmallList](os3k/os3k_small_list.h). The caller owns
selection and viewport state. Indexed navigation uses a count and direct
arithmetic; lazy navigation takes a neighbor function for opaque item identities.
Neither constructs a model descriptor. The common layer decodes navigation keys,
scrolls the viewport, draws bounded text and selection rows, and supports partial
redraws. Five rows leave room for a footer; six rows use the full panel. Font
discovery is per draw, with no retained descriptors, labels or allocations.
Neighbor and drawing callbacks are borrowed only for the current call. Item
identities are bytes (0–254, with 255 meaning no selection), matching the
existing 255-entry FileManager limit. State occupies four word-aligned bytes,
so aggregate snapshots remain safe on the 68000. Full and partial redraws have
separate entry points, allowing the linker to omit unused partial painting.

The font picker specializes this layer with family ordering, size preference
and provider resolution. FileManager specializes it with applet/file enumeration
and move-destination filtering. Applets own acceptance, cancellation, focus,
event pumping and file mutations; the menu core does not perform those actions.

Use the [SmartApplet ID block registry](applets/REGISTRY.md) to look up
assignments or request a public block. Tests and local fixtures use the
unregistered private range `0xFF00`–`0xFFFE`. Bundled public applets, including
Hello World, retain their registered IDs.

## Testing and contributing

Initialize submodules and build the pinned toolchain with `make toolchain JOBS=2`.
See [the CI workflow](.github/workflows/ci.yml) for system dependencies.

Before each commit or push, run `make clean && make all && make check-all`.
This verifies a fresh build followed by CI and local emulator checks.
`make clean` removes generated build directories, test/research outputs and
compiler/Python caches throughout the repository. It preserves `toolchain/`,
submodule sources and private firmware inputs. Use `python3 tests/clean.py --dry-run` to inspect the cleanup list.

| Command | Purpose |
| --- | --- |
| `make all` | Build all applets and fonts, including experimental applets. EhBASIC remains excluded. |
| `make optimize-size` | Estimate per-object flag savings across the default images. |
| `make check` | Run the complete firmware-free CI checks and builds. GitHub Actions uses this same command. |
| `make check-emu` | Run the canonical Neo REPL/Logo and AS3000 firmware acceptance suites. |
| `make check-all` | Run `check`, followed by `check-emu`. |

For a narrower sweep, run `make optimize-size SIZE_ARGS="--jobs 2 FileManager"`.
The [size experiment](research/optimize-size.py) tries seven combinations of
three GCC flags on linked C objects, including MicroPython archive members.
It tests disabling single-call inlining and tree loop optimization, and
re-enabling loop invariant motion. Reported flags append to the defaults.
It ranks each object independently with OS3K relaxation disabled, then
measures the combined selection with the production linker. Trial outputs
are temporary. Reported savings are candidates for review. Check hot paths
and stack depth before adopting flags, since the largest individual frame
does not account for nested calls. Totals include alternative builds.

The CI bundle excludes experimental FileManager, BetaWriter and Fizmo.
`make -C applets built-applets` lists default build outputs; `make -C applets published-applets` selects the
normal bundle independently of the build list.

Emulator checks require private ROMs and the sibling `mame/mame` executable;
missing inputs fail validation. MAME is a separate development dependency,
not a submodule. Build both models from `betawise/mame` branch `alphasmart`:

```sh
make -C ../mame -j2 SUBTARGET=mame \
  SOURCES=src/mame/skeleton/alphasneo.cpp,src/mame/skeleton/alphasma3k.cpp
```

Both model suites use that sibling binary directly; they do not search `PATH`.
See the [AS3000 guide](tests/mame/asma3k/README.md) and
[Neo guide](tests/mame/asneo/README.md).
Tests use disposable sessions and exact local text/bitmap assertions. Additional
applet-specific scenarios remain required when those features change.

See [TODO.md](TODO.md) for current work and the [research index](research/README.md)
for firmware and SDK findings. Contributions and bug reports are welcome through
[GitHub issues](https://github.com/betawise/betawise/issues).

## Licensing

BetaWise’s own applets and tools are GPLv3-or-later. The OS3K SDK is
LGPLv3-or-later, and the HelloWorld template is CC0. See the
[licensing overview](LICENSING.md) for fonts and third-party notices.
