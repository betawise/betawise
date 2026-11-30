"""Structured ELF identity and addend regressions using real GNU objects."""
import os
import struct
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from elf_reader import Image
import linker_layout
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "os3k"))
from fixups import fixups


class ReaderTests(unittest.TestCase):
    def test_zero_got_pointer_fixups_execute(self):
        """Execute fixups at RAM offset zero when the GOT is eliminated."""
        prefix = os.environ.get('CROSS_COMPILE', 'm68k-linux-gnu-')
        repo = Path(__file__).resolve().parents[2]
        for policy in ('flat', 'grouped'):
            for got in (None, False, True):
                with self.subTest(policy=policy, got=got), tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    script = root/'layout.lds'
                    script.write_text(linker_layout.render((repo/'os3k/os3k.lds').read_text(), policy))
                    def run(*args):
                        return subprocess.run([str(a) for a in args], check=True,
                                              capture_output=True, timeout=30)
                    source = root/'fixture.s'
                    source.write_text('''
.section os3k_header,"a"
.long 0xc0ffeead, __os3k_rom_size, __os3k_ram_size
.space 120
.long Os3kEntry
.space 12
.text
.globl BwProcessMessage
BwProcessMessage:
GOT_LOAD
 rts
.section .rodata,"a"
rom_target: .long 42
.data
.globl pointers
pointers: .long rom_target, ram_target, 0, 0x12345678
.bss
.globl ram_target
ram_target: .space 4
'''.replace('GOT_LOAD', ' move.l rom_target@GOT(%a5),%a0\n move.l (%a0),%d0' if got else ''))
                    if got is None:
                        source.write_text(source.read_text().replace('pointers: .long rom_target, ram_target, 0, 0x12345678', 'pointers: .long 0, 0, 0, 0x12345678'))
                    run(prefix+'as', '-m68000', source, '-o', root/'fixture.o')
                    run(prefix+'as', '-m68000', repo/'os3k/crt0.S', '-o', root/'crt0.o')
                    image = root/'fixture.elf'
                    def link(count):
                        run(prefix+'ld', '-T', script, '--emit-relocs',
                            '--defsym', f'__os3k_reloc_size={count}', root/'fixture.o',
                            root/'crt0.o', '-o', image)
                    link(0)
                    offsets = fixups(image)
                    link(len(offsets))
                    self.assertEqual(fixups(image), offsets)
                    metadata = Image(image)
                    values = metadata.values
                    base = values['pointers'] - 0x80000000
                    self.assertEqual(base, values["__os3k_got_size"])
                    self.assertEqual(values["__os3k_fixups_end"] - values["__os3k_fixups_offset"], len(offsets)*4)
                    self.assertEqual(offsets, [] if got is None else [base, base+4])
                    self.assertEqual(values['__os3k_got_size'] > 0, bool(got))
                    table = root/'table.bin'
                    table.write_bytes(b''.join(struct.pack('>I', n) for n in offsets))
                    if offsets:
                        run(prefix+'objcopy', '--set-section-flags', '.data.reloc=alloc,load,readonly,data,contents', '--update-section', '.data.reloc='+str(table), image)
                    run(prefix+'objcopy', '-O', 'binary', image, root/'image.bin')
                    # Execute the actual startup from its packaged ROM bytes at
                    # a different address, with a separate simulated A5 RAM block.
                    driver = root/'driver.s'
                    checks = f'''
 lea image+{values['rom_target']},%a0
 cmp.l ram+{base},%a0
 bne fail
 lea ram+{values['ram_target']-0x80000000},%a0
 cmp.l ram+{base+4},%a0
 bne fail
 tst.l ram+{base+8}
 bne fail
 cmpi.l #0x12345678,ram+{base+12}
 bne fail
'''
                    if got is None:
                        checks = f' tst.l ram+{base}\n bne fail\n tst.l ram+{base+4}\n bne fail\n'+checks[checks.index(' tst.l ram+'): ]
                    if got:
                        checks += ' cmpi.l #42,%d0\n bne fail\n'
                    driver.write_text(f'''.text
.globl _start
_start:
 lea ram,%a5
 pea status
 clr.l -(%sp)
 pea 24
 lea image+{values['Os3kEntry']},%a0
 jsr (%a0)
 add.l #12,%sp
{checks}
 moveq #0,%d1
 bra exit
fail: moveq #1,%d1
exit: moveq #1,%d0
 trap #0
.balign 4
image: .incbin "{root/'image.bin'}"
.bss
.balign 4
ram: .space {values['__os3k_ram_size']}
status: .space 4
''')
                    run(prefix+'as', '-m68000', driver, '-o', root/'driver.o')
                    run(prefix+'ld', '-e', '_start', root/'driver.o', '-o', root/'driver')
                    run(os.environ.get('QEMU_M68K', 'qemu-m68k'), '-cpu', 'm68000', root/'driver')

    def test_direct_entry_keeps_zero_ram(self):
        prefix = os.environ.get('CROSS_COMPILE', 'm68k-linux-gnu-')
        repo = Path(__file__).resolve().parents[2]
        for policy in ('flat', 'grouped'):
            with self.subTest(policy=policy), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                script = root/'layout.lds'
                script.write_text(linker_layout.render((repo/'os3k/os3k.lds').read_text(), policy))
                source = root/'direct.s'
                source.write_text('.section os3k_header,"a"\n.space 148\n'
                                  '.text\n.globl Os3kEntry\nOs3kEntry: rts\n')
                subprocess.run([prefix+'as', '-m68000', str(source), '-o', str(root/'direct.o')], check=True)
                output = root/'direct.elf'
                subprocess.run([prefix+'ld', '-T', str(script),
                                '--defsym', '__os3k_direct_entry=1', '--defsym',
                                '__os3k_reloc_size=0', str(root/'direct.o'), '-o', str(output)], check=True)
                values = Image(output).values
                self.assertEqual(values['__os3k_fixups_offset'], 148)
                self.assertEqual(values['__os3k_fixups_end'], 148)
                self.assertEqual(values['Os3kEntry'], 148)
                self.assertEqual(values['__os3k_image_size'], 0)
                self.assertEqual(values['__os3k_ram_size'], 0)

    def test_duplicate_locals_and_signed_addends(self):
        prefix = os.environ.get('CROSS_COMPILE', 'm68k-linux-gnu-')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for i, section in enumerate(('.text', '.data')):
                source = root / f'{i}.s'
                source.write_text(f'{section}\n.local duplicate\nduplicate: .long 0\n'
                                  '.section .refs,"a"\n.long 0\n.reloc .-4,R_68K_32,duplicate-4\n')
                subprocess.run([prefix+'as', '-m68000', str(source), '-o', str(root/f'{i}.o')], check=True)
            output = root/'combined.o'
            subprocess.run([prefix+'ld', '-r', str(root/'0.o'), str(root/'1.o'), '-o', str(output)], check=True)
            image = Image(output)
            refs = [rel for rel in image.relocations if rel.symbol.name == 'duplicate']
            self.assertEqual(len(refs), 2)
            self.assertEqual(len({rel.symbol.key for rel in refs}), 2)
            self.assertEqual({image.sections[rel.symbol.section] for rel in refs}, {'.text', '.data'})
            self.assertTrue(all(rel.kind == 1 and rel.addend == -4 and rel.target == -4 for rel in refs))
            self.assertEqual(Image(image).relocations, image.relocations)

    def test_linker_null_symbol_constants_are_not_runtime_pointers(self):
        prefix = os.environ.get('CROSS_COMPILE', 'm68k-linux-gnu-')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root/'zero.s'
            source.write_text('.text\n.long 0\n.reloc .-4,R_68K_32,0\n')
            subprocess.run([prefix+'as', str(source), '-o', str(root/'zero.o')], check=True)
            output = root/'zero.elf'
            definitions = [f'--defsym={name}={value}' for name, value in {
                '__os3k_got_size': 0, '__os3k_image_size': 0,
                '__os3k_rom_size': 4, '__os3k_ram_size': 0}.items()]
            subprocess.run([prefix+'ld', '-e', '0', '-Ttext=0', '--emit-relocs',
                            *definitions, str(root/'zero.o'), '-o', str(output)], check=True)
            image = Image(output)
            self.assertTrue(any(rel.symbol.key[1] == 0 for rel in image.relocations))
            self.assertEqual(fixups(image), [])

    def test_reject_other_architecture(self):
        with self.assertRaisesRegex(ValueError, 'big-endian ELF32 m68k'):
            Image('/bin/true')


if __name__ == '__main__':
    unittest.main()
