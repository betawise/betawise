"""Execute split GOT pointer loads, across layouts, with actual GNU tools."""
import sys
from io import BytesIO
from elftools.elf.elffile import ELFFile
from pathlib import Path
import subprocess
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tools'))
from got_addends import repair, mark


class GOTAddends(unittest.TestCase):
    def test_local_markers_allow_identical_objects(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'p.s').write_text('.text\n move.w external+2@GOT(%a5),%d0\n')
            subprocess.run(['m68k-linux-gnu-as','-m68000',root/'p.s','-o',root/'p.o'],check=True)
            self.assertEqual(mark(root/'p.o'),1)
            subprocess.run(['m68k-linux-gnu-ld','-r',root/'p.o',root/'p.o','-o',root/'joined.o'],check=True)
            self.assertEqual(mark(root/'joined.o'),0)

    def test_unsupported_slice_fails_without_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'p.s').write_text('.text\n move.w external+4@GOT(%a5),%d0\n')
            subprocess.run(['m68k-linux-gnu-as','-m68000',root/'p.s','-o',root/'p.o'],check=True)
            before=(root/'p.o').read_bytes()
            with self.assertRaisesRegex(ValueError,'outside four-byte GOT entry'):mark(root/'p.o')
            self.assertEqual((root/'p.o').read_bytes(),before)

    def test_split_pointer_load_and_idempotence(self):
        for base,padding in [(0x10000,14),(0x24000,46)]:
            with self.subTest(base=base),tempfile.TemporaryDirectory() as directory:
                root=Path(directory)
                (root/'probe.s').write_text('''
.text
.globl _start
_start:
 lea _GLOBAL_OFFSET_TABLE_,%a5
 lea -64(%sp),%sp
 move.l thing@GOT(%a5),46(%sp)
 move.w thing+2@GOT(%a5),-(%sp)
 move.w 48(%sp),-(%sp)
 move.l (%sp)+,%d0
 lea 64(%sp),%sp
 cmp.l #thing,%d0
 seq %d1
 and.l #1,%d1
 eor.l #1,%d1
 moveq #1,%d0
 trap #0
.section .rodata
.space '''+str(padding)+'''
thing: .asciz "expected pointer"
.section .note.GNU-stack,"",@progbits
''')
                (root/'link.lds').write_text(f'ENTRY(_start)\nSECTIONS {{ .text {base} : {{ *(.text) *(.rodata) }} .got 0x80000000 : {{ *(.got*) }} _GLOBAL_OFFSET_TABLE_ = ADDR(.got); }}')
                subprocess.run(['m68k-linux-gnu-as','-m68000',root/'probe.s','-o',root/'probe.o'],check=True)
                before=ELFFile(BytesIO((root/'probe.o').read_bytes())).get_section_by_name('.text').data()
                self.assertEqual(mark(root/'probe.o'),1)
                self.assertEqual(ELFFile(BytesIO((root/'probe.o').read_bytes())).get_section_by_name('.text').data(),before)
                self.assertEqual(mark(root/'probe.o'),0)
                subprocess.run(['m68k-linux-gnu-ld','--emit-relocs','-T',root/'link.lds',root/'probe.o','-o',root/'probe'],check=True)
                raw=subprocess.run(['qemu-m68k','-cpu','m68000',root/'probe']).returncode
                result=repair(root/'probe')
                self.assertEqual(result['repaired'],int(raw!=0))
                self.assertEqual(subprocess.run(['qemu-m68k','-cpu','m68000',root/'probe']).returncode,0)
                data=(root/'probe').read_bytes()
                self.assertEqual(repair(root/'probe')['repaired'],0)
                self.assertEqual((root/'probe').read_bytes(),data)


if __name__=='__main__':unittest.main()
