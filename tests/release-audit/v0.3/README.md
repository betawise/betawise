# v0.3 published-binary alignment audit

This is a historical audit of immutable v0.3 images. Compiler Explorer probes
reuse the [historical build harness](../../real-builds/README.md), whose legacy
dependencies are absent from the current tree. Its commands require the original
campaign environment; this audit does not qualify the current ELF toolchain.

**Confirmed defect:** `MicroPython-extra.OS3KApp` accepts an odd-address buffer
for an RGB565 framebuffer and faults on its first pixel read. This is an
unchecked typed-pointer assumption in the upstream framebuffer implementation,
**not a consequence of Ubuntu disabling strict alignment**. The equivalent
expression emits a word access with strict ELF compilers too.

No other alignment fault was confirmed in this audit. This is not an all-input
safety proof for the other nine images. In particular, a pointer loaded at runtime
cannot be proved even merely by looking at its instruction displacement.

## Published artifacts and exact reconstruction

The actual [v0.3 release asset](https://github.com/betawise/betawise/releases/download/v0.3/betawise-applets-0.3.zip)
was downloaded unchanged. Archive SHA256:

```
93799709104b0536ff099a922d3fcc72614f3e1dd312b6fb71c45f0417a840c7
```

`asset.json` records individual published image hashes. `rebuild.py` reconstructs
tag `v0.3` and its exact two upstream gitlinks in a disposable directory using
the privately extracted official Ubuntu GCC 13.3 and binutils 2.42 packages.
CI's saved artifact name identifies the pre-tag version `v0.2-61-ge2a900a`, so the
version header is reproduced as 0.2+ (not guessed from the current checkout).
The actual MicroPython LCD banner also identifies GCC 13.3.0.

**All ten complete reconstructed images match the published images byte for
byte**, including headers, relocated data, code, constants, and footers. This
makes the recovered ELF symbols applicable to the actual published instructions.
The initial attempt using the host binutils 2.40 differed; only the subsequent
byte-exact Ubuntu-binutils reconstruction supplies the audit symbols.

| Published image | Whole image match | Confirmed alignment fault |
| --- | --- | --- |
| DebugTool | exact | none confirmed |
| HelloWorld | exact | none confirmed |
| MicroPython-minimal | exact | none confirmed |
| MicroPython-core | exact | none confirmed |
| MicroPython-basic | exact | none confirmed |
| MicroPython-extra | exact | RGB565 odd buffer pixel read |
| NeoFontTerminal | exact | none confirmed |
| NeoFontTerminal-Small | exact | none confirmed |
| NeoFontTerminal-Tiny | exact | none confirmed |
| UCBLogo | exact | none confirmed |

`static-results.json` records the exact-match checks and preserved ELF hashes;
`symbols/` preserves those small ELF files. The static triage enumerates 4,125
sized function symbols and 84,181 word/longword memory-instruction candidates,
excluding 76 recognized embedded switch tables. It finds no odd constant
base-register displacements in that code. These counts come from linear
objdump decoding, not a complete control-flow decoder. Data tables initially
looked like odd-displacement instructions; they are not real accesses. Zero odd
displacements is **not** a proof that register-held pointers are even: the
confirmed framebuffer instruction itself has displacement zero.

## Reproduced fault in the actual shipped applet

The native-key test uses the unchanged published Hello, MicroPython-extra and
NeoFontTerminal images, Neo 3.15 firmware, and disposable flash/RAM. No rebuilt
applet substitutes for the shipped image in this test.

```python
import framebuf
b = bytearray(65)
m = memoryview(b)[1:]
f = framebuf.FrameBuffer(m, 2, 1, framebuf.RGB565)
print(f.pixel(0, 0))
```

`runtime-rgb565-odd/address-errors.jsonl` records the CPU's address-error vector
fetch through a passive program-space read tap. The tap never changes read data.
It saves the exception frame/registers and stops this diagnostic run before the
firmware handles the fault. The normal REPL harness correctly reports that this
intentionally interrupted scenario did not complete; **that timeout/incomplete
result is not the fault oracle**. `verify_fault.py` independently validates the
actual exception record against the released instruction bytes and placement:

| Fact | Value |
| --- | --- |
| Exception vector | 3, address error |
| Actual fault address | `0x0006cee1`, odd |
| Shipped image base in this disposable session | `0x0048a6d8` |
| Faulting instruction address | `0x004ab7f6` |
| Offset within the exact release image | `0x0002111e` |
| Recovered function | `rgb565_getpixel` |
| Released instruction bytes | `3030 0800` |
| Decoded access | `move.w (a0,d0.l),d0` |
| Registers | `a0 = 0x6cee1`, `d0 = 0` |

The stacked PC is `0x004ab7f8`, two bytes into the instruction when its data read
faults. The verifier checks that relationship and the effective address; it does
not infer an address error from a screen or a timeout. The adjacent released
`rgb565_setpixel` also uses a word store, at offset `0x210ec`; its odd-buffer
write was not separately executed because the first read already faults.

The source constructor `framebuf_make_new_helper` accepts the buffer after size
validation, without an RGB565 address-alignment check. RGB565 helpers then cast
it to `uint16_t *`. RGB565 code is present only in the shipped **extra** variant.
This is a reachable accepted Python buffer input, not an invented C function
that is absent from the release.

## Passing runtime controls

`runtime-byte-buffers/terminal/results.json` retains six exact offline LCD
assertions with the canonical reader and three identical RAM samples, normal
firmware cursor hide/return/restore, and independent harness cursor checks:

- The offset memoryview is accepted and has length 64.
- Big-endian `struct.pack_into/unpack_from` on the offset view returns the
  exact `(4660, 305419896)` tuple.
- Little-endian operations at a further offset return that same exact tuple.
- SHA256 accepts the offset view and returns a 32-byte digest.
- Hexlify accepts it and returns 128 bytes.
- An aligned RGB565 framebuffer writes and reads the exact value 4660.

These test address handling, not exhaustive cryptographic or codec correctness.
Raw LCD RAM, decoded text, manifests, logs, exception data and assertion results
are preserved. No model/vision inference is used. Earlier incomplete/custom-test
and unavailable-import attempts are retained under clearly named diagnostic
directories; they are not counted as passes or alignment findings.

## Why compiler flags cannot fix the typed-buffer bug

`typed-pixel.c` reduces the actual RGB565 access to:

```c
unsigned pixel(void *p, unsigned i) {
    return ((unsigned short *)p)[i];
}
```

Both CE ELF GCC **13.3 and 16.2** compile this to a word read under **both**
`-mstrict-align` and `-mno-strict-align`. Saved assemblies and
`typed-pixel.results.json` record all four checks. The cast promises the C
compiler a suitably aligned `unsigned short *`. Strict alignment does not turn
an invalid typed-pointer dereference into byte accesses or add runtime checks.

A source fix must reject odd RGB565 buffers before creating the object, or use
explicitly safe byte accessors. A common constructor check covers set/get/fill
and all other RGB565 consumers:

```c
if (format == FRAMEBUF_RGB565 && ((uintptr_t)bufinfo.buf & 1)) {
    mp_raise_ValueError(MP_ERROR_TEXT("RGB565 buffer must be aligned"));
}
```

This audit does **not** change the pinned upstream source or claim that the
proposed guard has passed a patched-image acceptance run. Plain `memcpy` is not
an automatic fix under non-strict compilation: GCC may inline a constant-size
copy as a word/longword access. A byte accessor must remain byte-safe under the
actual compiler flags, or an external copy routine must have a validated
unaligned-access contract.

## ELF compilers, Homebrew and Windows

**We can supply an ELF compiler the relevant command-line option.** The earlier
implication that we could not was incorrect:

```sh
m68k-elf-gcc -m68000 -malign-int -mno-strict-align ...
```

It disables the strict-alignment path that crashes CE GCC 13/16. I tested the
**complete unchanged VM**, including `-dP` and final RTL output, on CE ELF GCC
13.3 and 16.2 with only that flag added: both compile successfully. See
`elf-options-results.json`, request hashes and retained raw captures.

This matches one important part of Ubuntu's behavior. It does not reproduce the
entire Linux target/ABI. For example, Linux's preferred stack boundary is 32 bits
and generic 68000 ELF prefers 16; struct-return defaults also differ. A common
prefix and a passing compile do not by themselves qualify firmware calls,
struct layout/return conventions, runtime helpers or final relocation behavior.

The [GCC m68k options](https://gcc.gnu.org/onlinedocs/gcc/M680x0-Options.html)
describe `-mno-strict-align` as assuming the system handles unaligned references.
Neo's 68000 does not provide that service. Our synthetic packed-member control
already demonstrates the additional hazard: non-strict compilation can emit an
odd-address longword access even though the C source explicitly describes a
packed field. The audit has not found a shipped packed-field miscompilation
attributable to that setting. The confirmed RGB565 bug is different: strict
compilation emits the same unsafe access because the source cast promises
alignment.

[Homebrew currently ships m68k-elf-gcc 16.2.0](https://formulae.brew.sh/formula/m68k-elf-gcc).
Windows ELF distributions should be treated the same way based on their actual
`-dumpmachine`, `-dumpfullversion` and `-v` output; no native Windows compiler
binary was executed during this Linux audit.

A defensible portable setup is:

1. Fix/reject source-level unaligned typed buffers, starting with RGB565.
2. Prefer a strict-alignment ELF compiler whose expand pass works with our ABI
   flags: a qualified 14/15 compiler or validated patches for affected 13/16
   builds. Pin the compiler binary/configuration, not only its major version.
3. If using non-strict ELF flags to match the existing Ubuntu profile, label that
   profile explicitly and require both compiler probes and odd-address runtime
   tests. Do not call the flag itself a safety fix or silently apply it after an
   ICE.
4. Keep ABI/firmware bridge, actual 68000 address-error, relocation and applet
   acceptance checks on the selected toolchain. QEMU user-mode comparisons
   alone are insufficient as an alignment-fault oracle.
5. Retain the current optimization-eligibility gate. No production optimization
   eligibility, CPU flags, ABI flags, applet source, or published asset was
   changed by this audit.

## Reproduction

From the betawise repository root, after fetching the Ubuntu packages with
`tests/real-builds/ice/ubuntu-ci/fetch.py`:

```sh
python3 tests/release-audit/v0.3/rebuild.py
python3 tests/release-audit/v0.3/audit.py
python3 tests/release-audit/v0.3/runtime.py byte-buffers
python3 tests/release-audit/v0.3/runtime.py rgb565-odd
python3 tests/release-audit/v0.3/verify_fault.py
python3 tests/release-audit/v0.3/probe_elf_options.py  # cached, no network
```

Generated reports, disassembly, downloaded archives, extracted images, symbols
and emulator sessions are ignored local outputs. The filenames above document
the historical run; these files are not distributed with the audit scripts.
Obtain the published archive at the URL above, verify its stated SHA256, and
extract its applet/font images into `tests/release-audit/v0.3/images/` before
running `audit.py` or `runtime.py`. `rebuild.py` expects the local `v0.3` tag,
pinned upstream Git objects and the private Ubuntu toolchain extraction. Some
compile probes also require the clean-header Compiler Explorer captures from
`tests/real-builds/`; they cannot replay from a fresh checkout alone.

Runtime output directories should be fresh disposable destinations. The fault
scenario intentionally terminates at an address-error exception; the separate
fault verifier is the passing diagnostic check. Replaying existing local static and fault evidence does not require a new
release build; a fresh checkout must first regenerate that evidence.
