# GCC 15 MicroPython traceback investigation

This is a historical investigation of the retired GOT-based build path. See
[the harness status](README.md) for missing legacy dependencies and replay
requirements; these commands do not qualify the current ELF toolchain.

The emitted `mp_obj_print_exception` function is identical after stripping RTL
comments on GCC 15.1, 15.2 and 15.3; see
traceback-investigation.json (`traceback-investigation.json`, generated locally). The apparent compiler
version difference came from linked addresses, not different traceback code.

With `-malign-int`, these compilers sometimes split a pointer argument into word
loads. The actual sequence includes:

```asm
move.l .LC2@GOT(%a5),46(%sp)
move.w .LC2+2@GOT(%a5),-(%sp)
move.w 48(%sp),-(%sp)
```

The second load needs the low word of the GOT entry. GNU binutils 2.40 drops the
input `R_68K_GOT16O` RELA addend when resolving the reference, and also clears it
in the emitted relocation metadata. Both instructions consequently address the
start of the entry. Reconstructed string pointers contain the high word twice.
This behavior is visible in the
[upstream m68k BFD implementation](https://gnu.googlesource.com/binutils-gdb/+/f31b12c215571ee2348d20cd0cbc065ea631a765/bfd/elf32-m68k.c)
and is independently reproduced by the local executable regression.

GCC 15.1 printed garbage and 15.3 produced unknown glyphs. GCC 15.2 happened to
land on empty data: it printed the traceback heading and `KeyboardInterrupt:`
but omitted both frames. The old assertion did not require the frames, so its
passing result was insufficient. The interrupt suite now requires the exact
`<stdin>` and `<string>` frames for all three interrupt-key scenarios. It still
uses native keys, exact glyph decoding, cursor/controller checks and three
identical cursor-free LCD RAM samples. Unknown glyphs continue to fail.

`tools/got_addends.py` preserves input byte-slice offsets in nonloaded local ELF
symbols before ld can erase them. Checked packaging repairs the corresponding
resolved displacement fields after final layout and before binary extraction.
It accepts already-correct offsets, validates bounds/alignment/relocation width,
and rejects unsupported offsets rather than guessing. Symbol marking preserves
instruction/data section bytes. Repairs preserve instruction sizes and addresses,
add no ROM/RAM metadata, and change no optimization selection rules. Cached
assembler outputs are upgraded as well. The compiler dependency stamp includes
the helper so existing objects are rebuilt when its implementation changes.

The original source snapshot and manifest are retained as
`source-snapshot-before-got-fix/` and
interpreter-source-manifest-before-got-fix.json (`interpreter-source-manifest-before-got-fix.json`, generated locally).
The active snapshot overlays only this correction on that baseline; unrelated
live workspace layout changes are not copied into the comparison campaign.
The GCC qualification gate remains unchanged, and no GCC 15 RTL facts are used.
The SDK archive member selection is also tracked, so switching between Logo's
and MicroPython's runtime providers cannot leave the other applet's archive.

Reproduce the reduced executable regression:

```sh
python3 tests/qemu/test_got_addends.py
```

Rebuild and accept the real `extra` images using cached Godbolt captures:

```sh
python3 tests/real-builds/interpreters.py --apps MicroPython \
  --versions 15.1 15.2 15.3 --resume
```

Full image results (`micropython-got-fix-results.json`, generated locally) retain the immutable images,
raw RAM sessions and exact checkpoint results. The associated `.elf.package.json`
files list every repaired field. Eligibility evidence (`got-fix-eligibility.json`, generated locally)
compares original and marked-object optimization records. The earlier
baseline matrix (`interpreter-results.json`, generated locally) records the pre-fix investigation and
its weaker traceback assertion; it is not post-fix qualification evidence.

Validation completed: all seven canonical cases pass on each of GCC 15.1, 15.2
and 15.3 (21 fresh Neo sessions, 171 checkpoint assertions). Each image repairs
19 surviving GOT slice references, and a second validation makes no changes.
The four GCC 14 interrupt captures pass offline revalidation under the stronger
oracle; the old GCC 15.2 capture is correctly rejected for missing frames.
The three QEMU relocation regressions, 14 pipeline unit tests, five build-tool
tests, five ELF-reader tests, eight RTL-hint tests and 30 Neo oracle tests pass.
