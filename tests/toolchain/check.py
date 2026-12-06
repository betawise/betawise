#!/usr/bin/env python3
"""Deterministic native-link tests. Python is an oracle, never a build adapter."""
import argparse
import json
import os
from io import BytesIO
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SDK = HERE.parents[1]
from image import fixups
from elftools.elf.elffile import ELFFile

HEADER = '''.section os3k_header,"a"
.long 0, __os3k_rom_size, __os3k_ram_size
.space 0x78
.long Os3kEntry
.space 12
.section os3k_footer,"a"
.word 0
'''
MARKER_MACRO = r""".macro os3k_ref target,reg
.Los3k_marker\@ = .-4
adda.l #0,\reg
.reloc .-4,R_68K_PC32,\target+4
.Los3k_end\@:
.pushsection .os3k.groups
.long .Los3k_marker\@,.Los3k_end\@
.long 0
.popsection
.endm
.macro os3k_br op,target
.Los3kb\@: \op \target
.Los3ke\@:
.pushsection .os3k.edges
.long .Los3kb\@,.Los3ke\@,\target,.Los3kb\@+2
.long 0
.popsection
.endm
"""
HEADER = MARKER_MACRO + HEADER
PREFIX = ''


def run(args, success=True, env=None):
    p = subprocess.run([str(a) for a in args], capture_output=True, timeout=120, env=env)
    if success and p.returncode:
        raise AssertionError(f'{args}\n{p.stderr.decode()}')
    return p


def elf(path):
    return ELFFile(BytesIO(path.read_bytes()))


def symbols(image):
    return {s.name: s['st_value'] for s in image.get_section_by_name('.symtab').iter_symbols()}


BUILTINS = 'libgcc'
MATH = False


def runtime_libraries():
    names=['libm.a','libos3k-support.a'] if MATH else []
    if BUILTINS=='libgcc': names.append('libgcc.a')
    result=[run([PREFIX+'gcc','-print-file-name='+name]).stdout.decode().strip() for name in names]
    return result


class NativeLink(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='os3k-native-')
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)

    def link(self, text, *, native=True, relax=False, extra=(), success=True, script=None, gas=False, verify=False):
        source = self.out / 'test.s'
        source.write_text(HEADER + text)
        obj, output = self.out / 'test.o', self.out / 'test.elf'
        run([PREFIX+'as', '-m68000', *(['--os3k-metadata'] if gas else []), source, '-o', obj])
        options = ['--os3k'] if native else []
        if relax:
            options += ['--os3k-relax-rom']
        result = run([PREFIX + 'ld', *options, '--gc-sections', '--emit-relocs',
                      '-static', '-T', script or SDK / 'os3k/os3k.lds', obj, *extra,
                      '-o', output], success=success,
                     env={**os.environ,'OS3K_VERIFY_FAST':'1'} if verify else None)
        return output, result

    def test_table_and_flat_image(self):
        source = '''.text
.globl Os3kEntry
Os3kEntry:
 lea 0(%pc),%a0
 os3k_ref refs,%a0
 rts
rom: .long 123
.data
.globl refs
refs: .long rom,rom+2,ram,ram+4,bss+8,0,0x12345678
ram: .long 5,6
.bss
bss: .space 8
.section .data.dead,"aw"
.long rom
'''
        output, _ = self.link(source)
        image = elf(output)
        values = symbols(image)
        table = image.get_section_by_name('.data.reloc').data()
        expected = list(range(values['refs'] - 0x80000000,
                              values['refs'] - 0x80000000 + 20, 4))
        self.assertEqual(list(struct.unpack('>' + 'I' * 5, table)), expected)
        self.assertEqual(fixups(output), expected)
        self.assertEqual(values['__os3k_fixups_end'] - values['__os3k_fixups_offset'], len(table))
        flat = self.out / 'test.OS3KApp'
        run(['m68k-linux-gnu-objcopy', '-O', 'binary', output, flat])
        self.assertEqual(flat.stat().st_size, values['__os3k_rom_size'])
        self.assertEqual(flat.read_bytes()[0x94:0x94+len(table)], table)

    def test_empty_table(self):
        output, _ = self.link('.text\n.globl Os3kEntry\nOs3kEntry: rts\n')
        self.assertEqual(fixups(output), [])
        values = symbols(elf(output))
        self.assertEqual(values['__os3k_fixups_end'], 0x94)





    def test_reject_unsafe_relocations(self):
        cases = [
            ('.text\n.long target\ntarget: rts\n', 'absolute pointer outside'),
            ('.text\n.word 0x206d\np: .word 0\n.reloc p,R_68K_GOT16O,target\n.set target,123\n', 'GOT/PLT references are unsupported'),
            ('.text\n move.l target+4@GOT(%a5),%a0\ntarget: rts\n', 'GOT/PLT references are unsupported'),
            ('.text\n lea 0(%pc),%a0\n os3k_ref refs,%a0\n.data\nrefs: .long refs+0x1000000\n', 'pointer target outside'),
            ('.text\n lea 0(%pc),%a0\n os3k_ref refs,%a0\n.data\n.byte 0\nrefs: .long refs\n', 'odd or duplicate'),
            ('.text\n lea 0(%pc),%a0\n os3k_ref refs,%a0\n.data\nrefs: .long refs\n.reloc refs,R_68K_32,refs\n', 'odd or duplicate'),
        ]
        for source, message in cases:
            with self.subTest(message=message):
                output, p = self.link('.text\n.globl Os3kEntry\nOs3kEntry:\n' + source,
                                      success=False)
                self.assertNotEqual(p.returncode, 0)
                self.assertIn(message, p.stderr.decode())
                self.assertFalse(output.exists())

    def test_invalid_modes(self):
        for flags in [('--os3k', '-r'), ('--os3k', '-shared'), ('--os3k', '--got=multigot'),
                      ('--os3k-relax-rom',)]:
            with self.subTest(flags=flags):
                _, p = self.link('.text\n.globl Os3kEntry\nOs3kEntry: rts\n',
                                  native=False, extra=flags, success=False)
                self.assertNotEqual(p.returncode, 0)

    def test_archive_selection_and_gc(self):
        objects = []
        for name in ('used', 'unused'):
            src, obj = self.out / (name+'.s'), self.out / (name+'.o')
            src.write_text(f'.section .data.{name},"aw"\n.globl {name}\n{name}: .long {name}\n')
            run(['m68k-linux-gnu-as', '-m68000', src, '-o', obj])
            objects.append(obj)
        archive = self.out / 'members.a'
        run(['m68k-linux-gnu-ar', 'rcs', archive, *objects])
        output, _ = self.link('.text\n.globl Os3kEntry\nOs3kEntry: lea 0(%pc),%a0\nos3k_ref used,%a0\n rts\n',
                              extra=(archive,))
        image = elf(output)
        v = symbols(image)
        self.assertNotIn('unused', v)
        self.assertEqual(fixups(output), [v['used'] - 0x80000000])
        self.assertEqual(image.get_section_by_name('.data.reloc').data(),
                         struct.pack('>I', v['used'] - 0x80000000))

    def test_compiler_unknown_storage_class(self):
        source, obj = self.out/'extern.c', self.out/'extern.o'
        source.write_text('extern int external; int *address(void) { return &external; }\n')
        run([PREFIX+'gcc', '-m68000', '-msep-data', '-mos3k-relax', '-Os',
             '-fomit-frame-pointer', '-c', source, '-o', obj])
        self.assertIsNotNone(elf(obj).get_section_by_name('.os3k.groups'))
        original = obj.read_bytes()
        for section, opcode in [('.data', b'\x20\x4d'), ('.section .rodata', b'\x41\xfa')]:
            with self.subTest(section=section):
                output, _ = self.link('.text\n.globl Os3kEntry\nOs3kEntry: rts\n'
                                      +section+'\n.globl external\nexternal: .long 17\n',
                                      extra=(obj, '-u', 'address'))
                image = elf(output)
                rom = image.get_section_by_name('.rom')
                offset = symbols(image)['address'] - rom['sh_addr']
                self.assertEqual(rom.data()[offset:offset+2], opcode)
                self.assertEqual(symbols(image).get('__os3k_got_size',0), 0)
                run(['m68k-linux-gnu-objcopy', '-O', 'binary', output, self.out/'flat.bin'])
                self.assertEqual(obj.read_bytes(), original)

    def test_folded_operands_calls_and_live_registers(self):
        source, obj = self.out/'ops.c', self.out/'ops.o'
        source.write_text("""extern volatile int external;
extern int callee(int);
int load(void) { return external; }
void store(int x) { external = x+1; }
int call(int x) { return callee(x) + 1; }
int tail(int x) { return callee(x); }
struct Pair { int first, second; };
extern volatile struct Pair pair;
int field(void) { return pair.second; }
int *address(void) { return (int *)&external; }
int live(void) {
    register volatile int *p __asm__("a2") = &external;
    int v = *p;
    __asm__ volatile ("" : "+a" (p) : : "memory");
    return v + (p == &external);
}
""")
        run([PREFIX+'gcc', '-m68000', '-msep-data', '-mos3k-relax', '-Os',
             '-ffunction-sections', '-c', source, '-o', obj])
        image=elf(obj)
        kinds=[int.from_bytes(image.get_section_by_name('.os3k.groups').data()[i+8:i+12], 'big')
               for i in range(0, image.get_section_by_name('.os3k.groups')['sh_size'], 12)]
        self.assertTrue({0,1,2,3,4}.issubset(kinds))
        output,_=self.link('.text\n.globl Os3kEntry\nOs3kEntry: rts\n'
                           '.globl callee\ncallee: moveq #1,%d0\n rts\n'
                           '.data\n.globl external\nexternal: .long 17\n.globl pair\npair: .long 2,3\n',
                           extra=(obj, '-u', 'load', '-u', 'store', '-u', 'call', '-u', 'address', '-u', 'live', '-u', 'tail', '-u', 'field'))
        image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom');data=rom.data()
        load=v['load']-rom['sh_addr']
        self.assertEqual(data[load:load+2], b'\x20\x15')
        self.assertEqual(v.get('__os3k_got_size',0),0)
        self.assertEqual(next(sym['st_size'] for sym in image.get_section_by_name('.symtab').iter_symbols()
                              if sym.name=='load'),4)
        start=v['call']-rom['sh_addr'];end=v['address']-rom['sh_addr']
        calls=[i for i in range(start,end,2) if data[i]==0x61]
        self.assertTrue(calls)
        at=calls[0]
        displacement=int.from_bytes(data[at+1:at+2],'big',signed=True)
        if displacement==0: displacement=int.from_bytes(data[at+2:at+4],'big',signed=True)
        self.assertEqual(rom['sh_addr']+at+2+displacement,v['callee'])
        start=v['tail']-rom['sh_addr']
        # Empty blockage is retained by GCC but no longer prevents grouping.
        branch=int.from_bytes(data[start:start+2],'big')
        self.assertEqual(branch&0xff00,0x6000)
        disp=int.from_bytes(data[start+1:start+2],'big',signed=True)
        if not disp:disp=int.from_bytes(data[start+2:start+4],'big',signed=True)
        self.assertEqual(v['tail']+2+disp,v['callee'])
        start=v['field']-rom['sh_addr']
        self.assertEqual(data[start:start+2],b'\x20\x2d')
        self.assertEqual(int.from_bytes(data[start+2:start+4],'big'),v['pair']+4-0x80000000)
        # Opaque inline asm keeps its group extent. The compiler-selected
        # address output register must still be assigned, even when that
        # address is subsequently copied into the named A2 register.
        start=v['live']-rom['sh_addr']
        original=elf(obj).get_section_by_name('.text.live').data()
        offset=next(i for i in range(0,len(original)-2,2)
                    if (int.from_bytes(original[i:i+2],'big') & 0xf1ff)==0x41fa)
        opcode=int.from_bytes(original[offset:offset+2],'big')
        self.assertEqual(int.from_bytes(data[start+offset:start+offset+2],'big'),
                         (opcode & 0x0e00) | 0x204d)

    def test_split_displacements_and_payloads(self):
        for region in ('forward','backward','ram','zero','farforward','farbackward','farram'):
            with self.subTest(region=region):
                position=region.removeprefix('far')
                gap=80000 if region.startswith('far') else 40000
                code='.text\n.globl Os3kEntry\nOs3kEntry: rts\n'
                if position=='backward': code+=f'target: .long 17\n.space {gap}\n'
                payloads=['', 'move.b (%a2),%d3', 'move.w (%a2),%d3', 'move.l (%a2),%d3',
                          'move.b %d3,(%a2)', 'move.w %d3,(%a2)', 'move.l %d3,(%a2)',
                          'jsr (%a2)', 'jmp (%a2)']
                kinds=[0,1,1,1,2,2,2,3,4]
                for i,(payload,kind) in enumerate(zip(payloads,kinds)):
                    code+=f'site{i}: lea 0(%pc),%a2\nadda.l #0,%a2\n.reloc .-4,R_68K_PC32,target+4\n'
                    code+=payload+f'\nend{i}:\n.pushsection .os3k.groups\n.long site{i},end{i}\n.long {kind}\n.popsection\n'
                if position=='forward': code+=f'.space {gap}\ntarget: .long 17\n'
                elif position=='ram': code+=f'.data\n.space {gap}\ntarget: .long 17\n'
                elif region=='zero': code+='.data\ntarget: .long 17\n'
                output,_=self.link(code)
                image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom');data=rom.data()
                expected=[0xd4fc,0x162a,0x362a,0x262a,0x1543,0x3543,0x2543,0x4eaa,0x4eea]
                for i,kind in enumerate(kinds):
                    off=v[f'site{i}']-rom['sh_addr']
                    if region.startswith('far'):
                        if kind==0 or (kind==2 and position!='ram'):
                            if position=='ram':
                                self.assertEqual(v[f'end{i}']-v[f'site{i}'],8)
                                self.assertEqual(int.from_bytes(data[off+4:off+8],'big'),gap)
                            else:
                                self.assertEqual(v[f'end{i}']-v[f'site{i}'],10 if kind==0 else 12)
                                self.assertEqual(data[off:off+6],b'\x45\xfa\0\0\xd5\xfc')
                                self.assertEqual(v[f'site{i}']+2+int.from_bytes(data[off+6:off+10],'big',signed=True),v['target'])
                            continue
                        self.assertEqual(v[f'end{i}']-v[f'site{i}'],10)
                        self.assertEqual(data[off:off+2],b'\x24\x7c')
                        indexed=[None,0x163b,0x363b,0x263b,None,None,None,0x4ebb,0x4efb]
                        if position=='ram': indexed=[None,0x1635,0x3635,0x2635,0x1b83,0x3b83,0x2b83,0x4eb5,0x4ef5]
                        self.assertEqual(int.from_bytes(data[off+6:off+8],'big'),indexed[i])
                        self.assertEqual(data[off+8:off+10],b'\xa8\0')
                        base=0x80000000 if position=='ram' else v[f'site{i}']+8
                        self.assertEqual((base+int.from_bytes(data[off+2:off+6],'big'))&0xffffffff,v['target'])
                        continue
                    if region=='zero':
                        self.assertEqual(v[f'end{i}']-v[f'site{i}'],2)
                        zero=[0x244d,0x1615,0x3615,0x2615,0x1a83,0x3a83,0x2a83,0x4e95,0x4ed5]
                        self.assertEqual(int.from_bytes(data[off:off+2],'big'),zero[i])
                        continue
                    self.assertEqual(v[f'end{i}']-v[f'site{i}'],8)
                    if region=='ram' and kind==0:
                        self.assertEqual(data[off:off+4],b'\x24\x4d\xd5\xfc')
                        self.assertEqual(int.from_bytes(data[off+4:off+8],'big'),40000)
                        continue
                    self.assertEqual(int.from_bytes(data[off:off+2],'big'),0x45ed if region=='ram' else 0x45fa)
                    self.assertEqual(int.from_bytes(data[off+4:off+6],'big'),expected[i])
                    delta=sum(int.from_bytes(data[off+j:off+j+2],'big',signed=True) for j in (2,6))
                    base=0x80000000 if region=='ram' else v[f'site{i}']+2
                    self.assertEqual(base+delta,v['target'])

    def test_placement_and_pointer_fixups(self):
        code='.text\n.globl Os3kEntry\nOs3kEntry:lea 0(%pc),%a1\nos3k_ref refs,%a1\nrts\n'
        code+='.section .text.work,"ax"\n.globl work\nwork: lea 0(%pc),%a0\nos3k_ref target,%a0\nrts\n'
        code+='.section .text.bulk,"ax"\n.globl bulk\nbulk: .space 40000\n'
        code+='.section .rodata.target,"a"\n.globl target\ntarget: .long 17\n.data\nrefs:.long work,target,bulk\n'
        plain,_=self.link(code,extra=('--os3k-no-place',))
        old=elf(plain);old_size=symbols(old)['__os3k_rom_size']
        output,report=self.link(code,extra=('--os3k-report',),verify=True)
        image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom');data=rom.data()
        self.assertLess(v['__os3k_rom_size'],old_size)
        start=v['work']-rom['sh_addr']
        self.assertEqual(data[start:start+2],b'\x41\xfa')
        self.assertEqual(v['work']+2+int.from_bytes(data[start+2:start+4],'big',signed=True),v['target'])
        self.assertEqual(fixups(output),[0,4,8])
        self.assertIn('improving candidates',report.stderr.decode())

    def test_bulk_bss_placement_and_fixups(self):
        code = '.text\n.globl Os3kEntry\nOs3kEntry:\n'
        for target in ('refs', 'first', 'second', 'heap'):
            code += f'lea 0(%pc),%a0\nos3k_ref {target},%a0\n'
        code += ('rts\n.data\nrefs: .long first,second,heap\n'
                 '.section .bss.first,"aw",@nobits\n.balign 4\nfirst: .space 4\n'
                 '.section .bss.heap,"aw",@nobits\n.balign 4\nheap: .space 65536\n'
                 '.section .bss.second,"aw",@nobits\n.balign 4\nsecond: .space 4\n')
        before, _ = self.link(code, extra=('--os3k-no-bss-place',))
        old = symbols(elf(before))
        output, report = self.link(code, extra=('--os3k-report',), verify=True)
        image = elf(output)
        now = symbols(image)
        self.assertLess(now['first'], now['second'])
        self.assertLess(now['second'], now['heap'])
        self.assertEqual(now['__os3k_ram_size'], old['__os3k_ram_size'])
        self.assertLess(now['__os3k_rom_size'], old['__os3k_rom_size'])
        self.assertEqual(now['heap'] % 4, 0)
        pointers = image.get_section_by_name('.rom.ram').data()
        self.assertEqual(struct.unpack('>III', pointers),
                         tuple(now[n] for n in ('first', 'second', 'heap')))
        self.assertEqual(fixups(output), [0, 4, 8])
        self.assertIn('accepted bulk-last', report.stderr.decode())

    def test_bulk_bss_rejects_slower_heap_reference(self):
        code = '.text\n.globl Os3kEntry\nOs3kEntry:\n'
        for target in ('refs', 'heap', 'tail', 'tail+4', 'tail+8'):
            code += f'lea 0(%pc),%a0\nos3k_ref {target},%a0\n'
        code += ('rts\n.data\nrefs: .long low\n'
                 '.section .bss.low,"aw",@nobits\nlow: .space 32760\n'
                 '.section .bss.heap,"aw",@nobits\nheap: .space 65536\n'
                 '.section .bss.tail,"aw",@nobits\ntail: .space 16\n')
        before, _ = self.link(code, extra=('--os3k-no-bss-place',))
        original = before.read_bytes()
        after, report = self.link(code, extra=('--os3k-report',), verify=True)
        self.assertEqual(after.read_bytes(), original)
        self.assertIn('rejected bulk-last', report.stderr.decode())

    def test_bulk_bss_rejects_ram_growth_from_alignment(self):
        code = ('.text\n.globl Os3kEntry\nOs3kEntry:\n'
                'lea 0(%pc),%a0\nos3k_ref heap+4,%a0\n'
                'lea 0(%pc),%a0\nos3k_ref tail,%a0\nrts\n'
                '.section .bss.heap,"aw",@nobits\n.balign 8\n'
                'heap: .space 65536\n'
                '.section .bss.tail,"aw",@nobits\ntail: .space 4\n')
        before, _ = self.link(code, extra=('--os3k-no-bss-place',))
        original = before.read_bytes()
        after, report = self.link(code, extra=('--os3k-report',), verify=True)
        self.assertEqual(after.read_bytes(), original)
        self.assertIn('rejected bulk-last', report.stderr.decode())

    def test_bulk_bss_preserves_explicit_script_order(self):
        code = ('.text\n.globl Os3kEntry\nOs3kEntry:\n'
                'lea 0(%pc),%a0\nos3k_ref tail,%a0\nrts\n'
                '.section .bss.heap,"aw",@nobits\nheap: .space 65536\n'
                '.section .bss.tail,"aw",@nobits\ntail: .space 4\n')
        default = (SDK / 'os3k/os3k.lds').read_text()
        for expression in ('KEEP(*(.bss .bss.*))',
                           '*(SORT_BY_NAME(.bss.*))'):
            with self.subTest(expression=expression):
                script = self.out / 'ordered.lds'
                script.write_text(default.replace('*(.bss .bss.*)', expression))
                before, _ = self.link(code, script=script,
                                      extra=('--os3k-no-bss-place',))
                original = before.read_bytes()
                after, _ = self.link(code, script=script, verify=True)
                self.assertEqual(after.read_bytes(), original)

    def test_indexed_mapper_matches_reference_boundaries(self):
        # Query starts, interiors and ends of several shrinking groups. The
        # retained slow oracle checks every lookup, map and proposal score.
        for ram_gap,rom_gap in [(0,0),(32766,126),(32768,40000),(40000,80000)]:
            with self.subTest(ram_gap=ram_gap,rom_gap=rom_gap):
                code='.text\n.globl Os3kEntry\nOs3kEntry:\n'
                for n,target in enumerate(['ram','nearrom','farrom']):
                    code+=f'site{n}:lea 0(%pc),%a{n}\nos3k_ref {target},%a{n}\n'
                code+='os3k_br bne.w,site1\nrts\nnearrom:.long 17\n'
                code+=f'.space {rom_gap}\nfarrom:.long 23\n.data\n.space {ram_gap}\nram:.long 0\n'
                code+=''.join(f'.long site{n}+{offset}\n' for n in range(3) for offset in range(0,11,2))
                output,_=self.link(code,verify=True)
                self.assertEqual(len(fixups(output)),18)

    def test_broader_effective_address_payloads(self):
        cases=[(1,'move.l (%a2),%a2'),(1,'move.l (%a2),16(%a3)'),
               (2,'move.l 16(%a3),(%a2)'),(2,'move.l #0x12345678,(%a2)'),
               (5,'add.l (%a2),%d3'),(5,'adda.l (%a2),%a3'),
               (6,'addq.l #3,(%a2)'),(6,'addi.l #0x12345678,(%a2)'),
               (6,'clr.l (%a2)'),(7,'pea (%a2)')]
        for gap in (0,100,40000,80000):
            with self.subTest(gap=gap):
                code='.text\n.globl Os3kEntry\nOs3kEntry:rts\n'
                for n,(kind,operation) in enumerate(cases):
                    code+=f'site{n}:lea 0(%pc),%a2\nadda.l #0,%a2\n.reloc .-4,R_68K_PC32,target+4\n{operation}\nend{n}:\n.pushsection .os3k.groups\n.long site{n},end{n}\n.long {kind}\n.popsection\n'
                code+=f'.data\n.space {gap}\ntarget:.long 17\n'
                output,_=self.link(code)
                image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom');data=rom.data()
                original=elf(self.out/'test.o');ov=symbols(original);raw=original.get_section_by_name('.text').data()
                for n,(kind,_) in enumerate(cases):
                    old=raw[ov[f'site{n}']+10:ov[f'end{n}']]
                    at=v[f'site{n}']-rom['sh_addr'];end=v[f'end{n}']-rom['sh_addr']
                    prefix=0 if gap<=32767 else 4 if gap<65500 else 6
                    payload=data[at+prefix:end]
                    word=int.from_bytes(payload[:2],'big');before=int.from_bytes(old[:2],'big')
                    ea=(((word>>6)&7)<<3)|((word>>9)&7) if kind==2 else word&63
                    self.assertEqual(ea,0x15 if gap==0 else 0x2d if gap==100 else 0x2a if gap==40000 else 0x35)
                    mask=0xf03f if kind==2 else 0xffc0
                    self.assertEqual(word&mask,before&mask)
                    if gap==0:self.assertEqual(payload[2:],old[2:])
                    elif kind==1:self.assertEqual(payload[4:],old[2:])
                    else:self.assertEqual(payload[2:-2],old[2:])
                    if gap:
                        extension=int.from_bytes(payload[2:4] if kind==1 else payload[-2:],'big',signed=True)
                        if gap==100:self.assertEqual(extension,gap)
                        elif gap==40000:
                            first=int.from_bytes(data[at+2:at+4],'big',signed=True)
                            self.assertEqual(first+extension,gap)
                        else:
                            self.assertEqual(extension&0xffff,0xa800)
                            self.assertEqual(int.from_bytes(data[at+2:at+6],'big'),gap)

    def test_duplicate_branch_shrink_records_rejected(self):
        code='.text\n.globl Os3kEntry\nOs3kEntry:os3k_br bne.w,target\nrts\ntarget:rts\n'
        code+='.pushsection .os3k.edges\n.long Os3kEntry,Os3kEntry+4,target,Os3kEntry+2\n.long 0\n.popsection\n'
        _,result=self.link(code,success=False)
        self.assertNotEqual(result.returncode,0)
        self.assertIn(b'overlapping shrink groups',result.stderr)

    def test_compiler_late_compares_and_shared_base(self):
        source,obj=self.out/'late.c',self.out/'late.o'
        source.write_text('extern int location; extern int a(int),b(int);\n'
                          'int nonzero(void){return location!=0;}\n'
                          'int less(int n){return location<n;}\n'
                          'void condition(void){if(location)a(1); }\n'
                          'int region(int n){int v=a(n);v+=b(n+1);v+=a(n+2);return v;}\n')
        run([PREFIX+'gcc','-m68000','-msep-data','-mos3k-relax','-Os',
             '-fomit-frame-pointer','-ffunction-sections','-c',source,'-o',obj])
        image=elf(obj);meta=image.get_section_by_name('.os3k.regions')
        self.assertIsNotNone(meta)
        self.assertGreaterEqual(meta['sh_size'],12)
        output,_=self.link('.text\n.globl Os3kEntry\nOs3kEntry:rts\n'
                           '.globl a,b\na:moveq #1,%d0\nrts\nb:moveq #2,%d0\nrts\n'
                           '.data\n.globl location\nlocation:.long 17\n',
                           extra=(obj,'-u','nonzero','-u','less','-u','region','-u','condition'))
        image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom');data=rom.data()
        at=v['nonzero']-rom['sh_addr']
        self.assertIn(data[at:at+2],(b'\x4a\x95',b'\x20\x15',b'\x70\0'))
        at=v['condition']-rom['sh_addr']
        self.assertIn(b'\x4a\x95',data[at:at+12])

    def test_dead_shared_base_metadata_does_not_resolve_symbols(self):
        code='.text\n.globl Os3kEntry\nOs3kEntry:rts\n.section .text.dead,"ax"\n'
        code+='site:lea 0(%pc),%a0\nadda.l #0,%a0\n.reloc .-4,R_68K_PC32,missing+4\njsr (%a0)\nend:rts\n'
        code+='.pushsection .os3k.groups\n.long site,end\n.long 3\n.popsection\n'
        code+='.pushsection .os3k.regions\n.long site,missing_anchor\n.long 2\n.popsection\n'
        self.link(code)

    def test_shared_rom_base_and_far_fallback(self):
        for same,gap,length in ((False,0,4),(True,0,2),(False,80000,10)):
            with self.subTest(same=same,gap=gap):
                code='.text\n.globl Os3kEntry\nOs3kEntry:lea 0(%pc),%a2\nos3k_ref anchor,%a2\n'
                code+='site:lea 0(%pc),%a0\nadda.l #0,%a0\n.reloc .-4,R_68K_PC32,target+4\njsr (%a0)\nend:rts\n'
                code+='.pushsection .os3k.groups\n.long site,end\n.long 3\n.popsection\n'
                code+='.pushsection .os3k.regions\n.long site,anchor\n.long 2\n.popsection\n'
                code+='.space 80000\nanchor:'
                if not same:code+='rts\n'+f'.space {gap}\n'
                code+='target:rts\n'
                output,_=self.link(code)
                image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom');data=rom.data()
                self.assertEqual(v['end']-v['site'],length)
                at=v['site']-rom['sh_addr']
                if length==4:
                    self.assertEqual(data[at:at+2],b'\x4e\xaa')
                    d=int.from_bytes(data[at+2:at+4],'big',signed=True)
                    self.assertEqual(v['anchor']+d,v['target'])
                elif length==2:self.assertEqual(data[at:at+2],b'\x4e\x92')
                else:self.assertEqual(data[at+6:at+10],b'\x4e\xbb\x88\0')

    def test_local_word_branch_shortening(self):
        code = '.text\n.globl Os3kEntry\nOs3kEntry:rts\n'
        code += 'forward: os3k_br bne.w,target\n'
        code += 'lea 0(%pc),%a0\nos3k_ref ram,%a0\n'
        code += 'target: os3k_br bra.w,forward\nafter:rts\n'
        code += '.data\nram:.long forward,target,after\n'
        output,_=self.link(code)
        image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom');data=rom.data()
        for name,op,dest in [('forward',0x66,'target'),('target',0x60,'forward')]:
            at=v[name]-rom['sh_addr']
            self.assertEqual(data[at],op)
            d=int.from_bytes(data[at+1:at+2],'big',signed=True)
            self.assertNotEqual(d,0)
            self.assertEqual(v[name]+2+d,v[dest])
        self.assertEqual(v['after']-v['target'],2)
        # Ordinary GAS PC16 relocation from a separate input section is
        # consumed before its now-deleted word could overwrite the next op.
        code='.text\n.globl Os3kEntry\nOs3kEntry:os3k_br bne.w,target\nrts\n'
        code+='.section .text.target,"ax"\ntarget:rts\n'
        output,_=self.link(code,extra=('--os3k-no-place',))
        image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom');data=rom.data()
        at=v['Os3kEntry']-rom['sh_addr']
        self.assertEqual(data[at],0x66)
        self.assertEqual(data[at+2:at+4],b'\x4e\x75')
        # A self-shortening forward branch would acquire forbidden byte
        # displacement zero. Widen/pin it instead of oscillating or emitting
        # the word-form escape byte without its extension.
        output,_=self.link('.text\n.globl Os3kEntry\nOs3kEntry:os3k_br bra.w,after\nafter:rts\n')
        image=elf(output);v=symbols(image)
        self.assertEqual(v['after']-v['Os3kEntry'],0)

    def test_runtime_edges_release_and_report(self):
        code = r""".text
.globl Os3kEntry
Os3kEntry:
lea 0(%pc),%a0
os3k_ref ram,%a0
branch:os3k_br bne.w,target
continuation:
.reloc .+2,R_68K_PC16,target
lea target(%pc),%a1
target:rts
.pushsection .os3k.runtime
.long Os3kEntry
.popsection
.data
ram:.long 0
"""
        report=self.out/'sites.json'
        output,_=self.link(code,extra=('--os3k-no-place','--os3k-report-sites='+str(report)))
        compact=output.read_bytes();image=elf(output);v=symbols(image)
        compact_size=image.get_section_by_name('.rom')['sh_size']
        data=json.loads(report.read_text());sites=data['sites']
        self.assertTrue(sites)
        self.assertTrue(all(s['runtime'] and not s['opaque'] for s in sites))
        self.assertTrue(all(s['padding']==0 for s in sites))
        rom=image.get_section_by_name('.rom');at=v['Os3kEntry']-rom['sh_addr']
        # A5 load, short BNE, then relocated continuation LEA.
        self.assertEqual(rom.data()[v['branch']-rom['sh_addr']:v['branch']-rom['sh_addr']+2],b'\x66\x04')
        self.assertEqual(rom.data()[v['continuation']-rom['sh_addr']:v['continuation']-rom['sh_addr']+4],b'\x43\xfa\x00\x02')
        plain,_=self.link(code,extra=('--os3k-no-place',))
        self.assertEqual(compact,plain.read_bytes())
        old,_=self.link(code,extra=('--os3k-no-place','--os3k-no-runtime-relax',
                                   '--os3k-report-sites='+str(report)))
        self.assertGreater(elf(old).get_section_by_name('.rom')['sh_size'],compact_size)
        sites=json.loads(report.read_text())['sites']
        self.assertTrue(all(s['opaque'] for s in sites))
        self.assertGreater(sum(s['padding'] for s in sites),0)

    def test_gas_tracks_opaque_assembly(self):
        code = r""".text
.globl Os3kEntry
Os3kEntry:
lea 0(%pc),%a0
os3k_ref ram,%a0
branch:bne.w target
continuation:lea target(%pc),%a1
loop:dbra %d0,loop
target:rts
.pushsection .os3k.opaque
.long Os3kEntry
.popsection
.data
ram:.long 0
"""
        report=self.out/'gas.sites.json'
        options=('--os3k-no-place','--os3k-report-sites='+str(report))
        output,_=self.link(code,extra=options,gas=True)
        image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom')
        sites=json.loads(report.read_text())['sites']
        self.assertTrue(all(s['runtime'] and not s['opaque'] for s in sites))
        self.assertEqual(sum(s['padding'] for s in sites),0)
        at=v['branch']-rom['sh_addr']
        self.assertEqual(rom.data()[at:at+2],b'\x66\x08')
        at=v['continuation']-rom['sh_addr']
        self.assertEqual(rom.data()[at:at+4],b'\x43\xfa\x00\x06')
        at=v['loop']-rom['sh_addr']
        self.assertEqual(rom.data()[at:at+4],b'\x51\xc8\xff\xfe')
        compact=rom['sh_size']
        output,_=self.link(code,extra=options)
        self.assertGreater(elf(output).get_section_by_name('.rom')['sh_size'],compact)
        for unknown in ['.word 0x4e71', 'lea 4(%pc),%a2',
                        'move.l #(target-Os3kEntry),%d1',
                        '.set delta,target-Os3kEntry\nmove.l #delta,%d1',
                        'u0:nop\nu1:\n.if (u1-u0)>0\nnop\n.endif']:
            with self.subTest(unknown=unknown):
                self.link(code.replace('target:rts','target:'+unknown+'\nrts'),extra=options,gas=True)
                self.assertTrue(all(s['opaque'] for s in json.loads(report.read_text())['sites']))
        short,_=self.link(code.replace('branch:bne.w','branch:bne.s'),extra=options,gas=True)
        image=elf(short);v=symbols(image);rom=image.get_section_by_name('.rom')
        self.assertTrue(all(not s['opaque'] for s in json.loads(report.read_text())['sites']))
        at=v['branch']-rom['sh_addr']
        self.assertEqual(rom.data()[at:at+2],b'\x66\x08')
        biased=code.replace('branch:bne.w target',
                            'branch:bne.s continuation\nlea 0(%pc),%a0\nos3k_ref ram,%a0')
        output,_=self.link(biased,extra=options,gas=True)
        image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom')
        at=v['branch']-rom['sh_addr']
        self.assertEqual(rom.data()[at:at+2],b'\x66\x02')
        cross=code.replace('branch:bne.w','branch:bne.s')
        cross=cross.replace('target:rts','.section .text.target,"ax"\ntarget:rts')
        output,_=self.link(cross,extra=options,gas=True)
        image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom')
        at=v['branch']-rom['sh_addr']
        self.assertEqual(int.from_bytes(rom.data()[at+1:at+2],'big',signed=True),
                         v['target']-v['branch']-2)
        self.assertTrue(all(not s['opaque'] for s in json.loads(report.read_text())['sites']))
        unwind=code.replace('Os3kEntry:\n','Os3kEntry:\n.cfi_startproc\n')
        unwind=unwind.replace('target:rts','target:rts\n.cfi_endproc')
        self.link(unwind,extra=options,gas=True)
        self.assertTrue(all(s['opaque'] for s in json.loads(report.read_text())['sites']))
        self.link(code.replace('.os3k.opaque','.os3k.fixed'),extra=options,gas=True)
        self.assertTrue(all(s['opaque'] for s in json.loads(report.read_text())['sites']))

    def test_switch_index_survives_intervening_shrink(self):
        # GCC may hoist a symbolic callee address between an indexed table
        # load and the JMP/table. Stock GAS otherwise resolves this byte.
        source,obj=self.out/'switch.c',self.out/'switch.o'
        source.write_text('extern int callee(const char *); int dispatch(int n) {'
                          'switch(n) {'+''.join(f'case {i}:callee("{i}");return {i*7};'
                                                for i in range(1,6))+'default:return -1;}}')
        run([PREFIX+'gcc','-m68000','-msep-data','-mos3k-relax','-Os',
             '-fomit-frame-pointer','-c',source,'-o',obj])
        self.assertTrue(any(rel['r_info_type']==6
                            for section in elf(obj).iter_sections()
                            if section['sh_type']=='SHT_RELA'
                            for rel in section.iter_relocations()),
                        'compiler must retain the switch load PC8 relocation')
        code = '.text\n.globl Os3kEntry\nOs3kEntry:rts\n'
        code += 'dispatch:\n.reloc .+3,R_68K_PC8,table+1\nmove.w table(%pc,%d1.l),%d0\n'
        code += 'lea 0(%pc),%a2\nos3k_ref target,%a2\n'
        code += 'jmp 2(%pc,%d0.w)\ntable:.word 2\ntarget:rts\n'
        for flags in ((),('--os3k-no-place',),('--os3k-speed-placement',)):
            output,_=self.link(code,extra=flags)
            image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom')
            at=v['dispatch']-rom['sh_addr'];data=rom.data()
            self.assertEqual(data[at:at+2],b'\x30\x3b')
            displacement=int.from_bytes(data[at+3:at+4],'big',signed=True)
            self.assertEqual(v['dispatch']+2+displacement,v['table'])
            self.assertEqual(v['table']-v['dispatch'],12)

    def test_pointer_call_overwrites_target_register(self):
        source,obj=self.out/'pointer.c',self.out/'pointer.o'
        source.write_text('extern int *callee(void);\n'
                          'int *tail(void) { return callee(); }\n'
                          'int read_result(void) { return *callee()+1; }\n')
        run([PREFIX+'gcc','-m68000','-msep-data','-mos3k-relax','-Os',
             '-fomit-frame-pointer','-ffunction-sections','-c',source,'-o',obj])
        image=elf(obj);groups=image.get_section_by_name('.os3k.groups').data()
        kinds=[int.from_bytes(groups[i+8:i+12],'big') for i in range(0,len(groups),12)]
        self.assertEqual(sorted(kinds),[3,4])
        output,_=self.link('.text\n.globl Os3kEntry\nOs3kEntry:rts\n'
                           '.globl callee\ncallee:move.l %a5,%d0\nrts\n',
                           extra=(obj,'-u','tail','-u','read_result'))
        image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom')
        data=rom.data()
        self.assertEqual(data[v['tail']-rom['sh_addr']],0x60)
        at=v['read_result']-rom['sh_addr']
        # A real direct BSR replaces address construction plus JSR(A0), while
        # the subsequent dereference still consumes the pointer returned in A0.
        body=data[at:at+16]
        self.assertIn(0x61,body[::2])
        self.assertIn(b'\x20\x10',body)

    def test_placement_does_not_trade_away_near_calls(self):
        def call(label,target):
            return f'{label}:lea 0(%pc),%a0\nadda.l #0,%a0\n.reloc .-4,R_68K_PC32,{target}+4\njsr (%a0)\n{label}_end:\n.pushsection .os3k.groups\n.long {label},{label}_end\n.long 3\n.popsection\n'
        code='.text\n.globl Os3kEntry\nOs3kEntry:lea 0(%pc),%a1\nos3k_ref refs,%a1\nrts\n'
        code+='.section .text.A,"ax"\nA:\n'+''.join(call(f'ac{n}','C') for n in range(5))+call('ab','B')+'.space 19900\nrts\n'
        code+='.section .text.B,"ax"\nB:\n'+call('bc','C')+'.space 19988\nrts\n'
        code+='.section .text.C,"ax"\nC:rts\n.space 19998\n.data\nrefs:.long A,B,C\n'
        for flags in (('--os3k-no-place',),('--os3k-speed-placement','--os3k-report')):
            output,_=self.link(code,extra=flags)
            image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom');data=rom.data()
            for label in ('ab','bc'):
                at=v[label]-rom['sh_addr']
                self.assertEqual(data[at:at+2],b'\x61\0')
            self.assertEqual(v['ac0_end']-v['ac0'],8)

        strict_size=v['__os3k_rom_size']
        output,report=self.link(code,extra=('--os3k-size-placement','--os3k-report'))
        # The heuristic may keep this all-large-section order even when tradeoffs are allowed.
        self.assertLessEqual(symbols(elf(output))['__os3k_rom_size'],strict_size,report.stderr.decode())

    def test_syscall_entry_is_not_inlined_or_cloned(self):
        stub=self.out/'syscall.s';obj=self.out/'syscall.o'
        stub.write_text('.section .text.FirmwareCall,"ax"\n.globl FirmwareCall\nFirmwareCall:.word 0xa000\n')
        run(['m68k-linux-gnu-as','-m68000',stub,'-o',obj])
        script=self.out/'syscall.lds'
        script.write_text((SDK/'os3k/os3k.lds').read_text().replace('/* OS3K_PLACEMENT_BEGIN */',
            'KEEP(*syscall.o(.text.FirmwareCall))\n        KEEP(*(.text.padding))\n        KEEP(*(.text.calls))\n        /* OS3K_PLACEMENT_BEGIN */'))
        code='.text\n.globl Os3kEntry\nOs3kEntry:rts\n.section .text.padding,"ax"\n.space 80000\n.section .text.calls,"ax"\n'
        code+='site:lea 0(%pc),%a0\nadda.l #0,%a0\n.reloc .-4,R_68K_PC32,FirmwareCall+4\njsr (%a0)\nend:\n.pushsection .os3k.groups\n.long site,end\n.long 3\n.popsection\nrts\n'
        output,_=self.link(code,extra=(obj,),script=script)
        image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom');data=rom.data()
        at=v['site']-rom['sh_addr'];entry=v['FirmwareCall']-rom['sh_addr']
        self.assertEqual(v['end']-v['site'],10)
        self.assertEqual(data[at:at+2],b'\x20\x7c')
        self.assertEqual(data[at+6:at+10],b'\x4e\xbb\x88\0')
        delta=int.from_bytes(data[at+2:at+6],'big',signed=True)
        self.assertEqual(v['site']+8+delta,v['FirmwareCall'])
        self.assertEqual(data[entry:entry+2],b'\xa0\0')

    def test_merged_string_targets(self):
        objects=[]
        for name,text in [('one','const char *first(void){return "tail";}\nconst char *second(void){return "prefix-tail";}\n'),
                          ('two','const char *third(void){return "long-prefix-tail";}\n')]:
            source,obj=self.out/(name+'.c'),self.out/(name+'.o')
            source.write_text(text)
            run([PREFIX+'gcc','-m68000','-msep-data','-mos3k-relax','-Os',
                 '-fmerge-constants','-ffunction-sections','-c',source,'-o',obj])
            objects.append(obj)
        output,_=self.link('.text\n.globl Os3kEntry\nOs3kEntry:rts\n',
                           extra=(*objects,'-u','first','-u','second','-u','third'))
        image=elf(output);v=symbols(image);rom=image.get_section_by_name('.rom');data=rom.data()
        for name,wanted in [('first',b'tail\0'),('second',b'prefix-tail\0'),('third',b'long-prefix-tail\0')]:
            start=v[name]-rom['sh_addr']
            self.assertEqual(data[start:start+2],b'\x41\xfa')
            address=v[name]+2+int.from_bytes(data[start+2:start+4],'big',signed=True)
            off=address-rom['sh_addr']
            self.assertEqual(data[off:off+len(wanted)],wanted)

    def test_stock_objcopy_intermediate_rename(self):
        source, obj = self.out/'extern.c', self.out/'extern.o'
        source.write_text('extern int external; int *address(void) { return &external; }\n')
        run([PREFIX+'gcc', '-m68000', '-msep-data', '-mos3k-relax', '-Os',
             '-c', source, '-o', obj])
        run(['m68k-linux-gnu-objcopy', '--redefine-sym', 'external=renamed', obj])
        self.assertIsNotNone(elf(obj).get_section_by_name('.os3k.groups'))
        output, _ = self.link('.text\n.globl Os3kEntry\nOs3kEntry: rts\n'
                              '.data\n.globl renamed\nrenamed: .long 17\n',
                              extra=(obj, '-u', 'address'))
        image = elf(output)
        self.assertEqual(symbols(image).get('__os3k_got_size',0), 0)
        self.assertIsNone(image.get_section_by_name('.os3k.groups'))
        run(['m68k-linux-gnu-objcopy', '-O', 'binary', output, self.out/'flat.bin'])

    def test_reject_bad_markers(self):
        for body, error in [
            ('.word 0x206d,0\nos3k_ref target,%a0\n', 'full-width address instructions'),
            ('lea 0(%pc),%a0\nos3k_ref target,%a0\nos3k_ref target,%a0\n', 'overlapping compiler groups'),
            ('f: lea 0(%pc),%a0\nadda.l #0,%a0\ne:\n.pushsection .os3k.groups\n.long f,e\n.long 0\n.popsection\n',
             'lacks its PC32'),
            ('rts\n.pushsection .os3k.groups\n.byte 0\n.popsection\n', 'metadata extent'),
        ]:
            with self.subTest(error=error):
                _, result = self.link('.text\n.globl Os3kEntry\nOs3kEntry:\n'+body+
                                      'target: .long 17\n', success=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr.decode())

    def test_marked_shared_slot_and_compaction(self):
        output, _ = self.link(""".text
.globl Os3kEntry
Os3kEntry:
 lea 0(%pc),%a0
 os3k_ref target,%a0
 rts
target: .long 17
.space 40000
.globl far_site
far_site:
 lea 0(%pc),%a1
 os3k_ref target,%a1
 lea 0(%pc),%a2
 os3k_ref target,%a2
 rts
.section .text.dead,"ax"
 lea 0(%pc),%a0
 os3k_ref dead_target,%a0
.section .data.dead,"aw"
dead_target: .long 0
""")
        image = elf(output)
        v = symbols(image)
        self.assertEqual(v.get('__os3k_got_size',0), 0)
        self.assertNotIn('dead_target', v)
        rom = image.get_section_by_name('.rom')
        self.assertEqual(rom.data()[:2], b'\x41\xfa')
        offset = v['far_site'] - rom['sh_addr']
        self.assertEqual(rom.data()[offset:offset+2], b'\x43\xfa')
        self.assertEqual(rom.data()[offset+4:offset+6], b'\xd2\xfc')
        displacement=sum(int.from_bytes(rom.data()[offset+i:offset+i+2],'big',signed=True) for i in (2,6))
        self.assertEqual(v['far_site']+2+displacement,v['target'])
        run(['m68k-linux-gnu-objcopy', '-O', 'binary', output, self.out/'flat.bin'])

    def test_marked_ram_range_and_all_slots_removed(self):
        for padding, near in [(0, True), (32766, True), (32768, False), (40000, False)]:
            with self.subTest(padding=padding):
                output, _ = self.link(f""".text
.globl Os3kEntry
Os3kEntry:
 lea 0(%pc),%a0
 os3k_ref target,%a0
 rts
.bss
.space {padding}
target: .space 2
""")
                image = elf(output)
                v = symbols(image)
                self.assertEqual(v.get('__os3k_got_size',0), 0)
                self.assertEqual(image.get_section_by_name('.rom').data()[:2],
                                 b'\x20\x4d' if padding==0 or not near else b'\x41\xed')
                if near:
                    self.assertEqual(v['target'] - 0x80000000, padding)

    def test_compiler_a5_scope(self):
        src = self.out / 'frames.c'
        src.write_text('extern volatile int global; extern int opaque(int);\n'
                       'int call(int x) { return opaque(x) + global; }\n')
        assemblies = {}
        for mode in ('-msep-data', '-fPIC'):
            for name, compiler in [('stock', 'm68k-linux-gnu-gcc'), ('patched', PREFIX+'gcc')]:
                out = self.out / (name+'.s')
                run([compiler, *(['-mno-os3k-relax'] if name == 'patched' else []), '-msoft-float', '-mno-strict-align',
                     *(['-mno-sep-data'] if mode == '-fPIC' else []),
                     '-m68000', '-Os', '-fomit-frame-pointer', mode,
                     '-S', src, '-o', out])
                text = '\n'.join(line for line in out.read_text().splitlines()
                                  if '.ident' not in line and '.note.GNU-stack' not in line)
                assemblies[name, mode] = text
        self.assertIn('move.l %a5,-(%sp)', assemblies['stock', '-msep-data'])
        self.assertNotIn('move.l %a5,-(%sp)', assemblies['patched', '-msep-data'])
        self.assertNotIn('movem', assemblies['patched', '-msep-data'])

    def test_crt_fixup_table_displacement_guard(self):
        script=self.out/'distant-table.lds'
        script.write_text((SDK/'os3k/os3k.lds').read_text().replace(
            '.data.reloc : {', '.data.reloc 0x8000 : {'))
        code='.text\n.globl Os3kEntry\nOs3kEntry:rts\n'
        _,result=self.link(code,script=script,success=False)
        self.assertNotEqual(result.returncode,0)
        self.assertIn(b'CRT fixup table offset must fit',result.stderr)

    def test_sdk_crt_ram_boundaries(self):
        cases = [
            ('empty', '', '*s=(m==24 || m==25)?0:1;', False),
            ('minimal', '', '*s=(m==24 || m==25)?0:1;', True),
            ('data', 'static volatile unsigned char value=55;',
             'if(m==24){*s=value!=55;value=66;}else *s=value!=66;', False),
            ('data-word', 'static volatile unsigned value=55;',
             'if(m==24){*s=value!=55;value=66;}else *s=value!=66;', False),
            ('bss', 'static volatile unsigned char value;',
             'if(m==24){*s=value!=0;value=66;}else *s=value!=66;', False),
            ('aligned', 'static volatile unsigned char value=55;'
             'static volatile unsigned char zero __attribute__((aligned(16)));'
             'static volatile unsigned char* volatile pointer=&zero;',
             'if(m==24){*s=value!=55 || pointer!=&zero || *pointer!=0;zero=66;}'
             'else *s=zero!=66 || value!=55;', False),
            ('large-bss', 'static volatile unsigned char zeros[131074];',
             'if(m==24){*s=0;for(unsigned i=0;i<sizeof zeros;i++)if(zeros[i])*s=1;'
             'zeros[sizeof zeros-1]=66;}else *s=zeros[sizeof zeros-1]!=66;', False),
        ]
        for name, declarations, body, minimal in cases:
            with self.subTest(case=name):
                source, obj=self.out/(name+'.c'),self.out/(name+'.o')
                source.write_text(declarations+'\nvoid ProcessMessage(unsigned m,unsigned p,unsigned*s)'
                                  '{(void)p;'+body+'}\n')
                run([PREFIX+'gcc','-Os','-ffunction-sections','-fdata-sections','-c',source,'-o',obj])
                extra=[obj]
                if minimal: extra += [SDK/'os3k/build/crt0-minimal.o']
                extra += [SDK/'os3k/build/libos3k.a']
                output,_=self.link('',extra=extra)
                v=symbols(elf(output)); size=v['__os3k_ram_size']; entry=v['Os3kEntry']
                self.assertEqual(v['__os3k_minimal_startup'],int(minimal))
                if minimal:self.assertEqual(size,0)
                flat=self.out/(name+'.bin')
                run([PREFIX+'objcopy','-O','binary',output,flat])
                self.assertEqual(struct.unpack_from('>I',flat.read_bytes(),0x84)[0],entry)
                driver=self.out/'crt-driver.s'
                driver.write_text(f""".text
.globl _start
_start:
 lea ram1,%a5
 lea image1+{entry},%a4
 bsr test
 lea ram2,%a5
 lea image2+{entry},%a4
 bsr test
 moveq #0,%d1
 bra exit
fail: moveq #1,%d1
exit: moveq #1,%d0
 trap #0
test:
 move.l %a5,%a0
 move.l #{size+4},%d0
dirty: move.b #0xa5,(%a0)+
 subq.l #1,%d0
 bne dirty
 lea -4(%a0),%a3
 move.l %a5,%a2
 move.l #24,%d2
message:
 move.l #0x76543210,status
 pea status
 clr.l -(%sp)
 move.l %d2,-(%sp)
 jsr (%a4)
 lea 12(%sp),%sp
 tst.l status
 bne fail
 cmpa.l %a5,%a2
 bne fail
 cmpi.l #0xa5a5a5a5,(%a3)
 bne fail
 addq.l #1,%d2
 cmpi.l #26,%d2
 bne message
 rts
.balign 2
image1: .incbin "{flat}"
.space 512
.balign 2
image2: .incbin "{flat}"
.bss
.balign 4
ram1: .space {size+4}
.space 2
ram2: .space {size+4}
status: .space 4
""")
                driver_obj, executable=self.out/'crt-driver.o',self.out/'crt-driver'
                run(['m68k-linux-gnu-as','-m68000',driver,'-o',driver_obj])
                run(['m68k-linux-gnu-ld','-static',driver_obj,'-o',executable])
                run(['qemu-m68k','-cpu','m68000',executable])

    def test_minimal_crt_rejects_ram(self):
        cases = [
            'volatile unsigned value; void ProcessMessage(unsigned m,unsigned p,unsigned*s){*s=value;}',
            'volatile unsigned value=17; void ProcessMessage(unsigned m,unsigned p,unsigned*s){*s=value;}',
            'char arena[16] __attribute__((aligned(4)));'
            'void ProcessMessage(unsigned m,unsigned p,unsigned*s){*s=(unsigned)arena;}',
            'extern int putchar(int);'
            'void ProcessMessage(unsigned m,unsigned p,unsigned*s){*s=putchar(65);}',
        ]
        for index,code in enumerate(cases):
            with self.subTest(case=index):
                source,obj=self.out/'requires-ram.c',self.out/'requires-ram.o'
                source.write_text(code)
                run([PREFIX+'gcc','-Os','-ffunction-sections','-fdata-sections','-c',source,'-o',obj])
                _,result=self.link('',extra=[obj,SDK/'os3k/build/crt0-minimal.o',
                                            SDK/'os3k/build/libos3k.a'],success=False)
                self.assertNotEqual(result.returncode,0)
                self.assertIn(b'minimal CRT requires zero applet RAM',result.stderr)

    def test_crt_rebasing_on_m68000(self):
        for optimization in ('-O0', '-Os', '-O2'):
            for frame in ('-fomit-frame-pointer', '-fno-omit-frame-pointer'):
                with self.subTest(optimization=optimization, frame=frame):
                    self.exercise_crt(optimization=optimization, frame=frame)

    def test_far_crt_rebasing_on_m68000(self):
        for gap in (40000,80000):
            with self.subTest(gap=gap): self.exercise_crt(far=True,gap=gap)

    def test_speed_placement_rebasing_on_m68000(self):
        self.exercise_crt(far=True,gap=80000,speed_placement=True)

    def test_header_entry_alias(self):
        output,_=self.link('.text\n.globl handler,Os3kEntry\nhandler: rts\n.set Os3kEntry,handler\n')
        self.assertEqual(fixups(output),[])
        # An entry with a different value must not become a header exception.
        source=self.out/'bad-header.s'
        source.write_text(HEADER.replace('.long Os3kEntry','.long Os3kEntry+2')+
                          '.text\n.globl Os3kEntry\nOs3kEntry: rts\n')
        obj=self.out/'bad-header.o'
        run([PREFIX+'as','-m68000',source,'-o',obj])
        result=run([PREFIX+'ld','--os3k','--gc-sections','--emit-relocs','-static',
                    '-T',SDK/'os3k/os3k.lds',obj,'-o',self.out/'bad.elf'],success=False)
        self.assertNotEqual(result.returncode,0)

    def test_elf_compiler_defaults(self):
        if 'm68k-elf-' not in PREFIX:
            self.skipTest('ELF defaults only')
        src=self.out/'defaults.c'
        src.write_text("""
#ifndef __OS3K_RELAX__
#error Missing OS3K relaxation default
#endif
#ifdef __linux__
#error Bare-metal compiler must not define Linux
#endif
#ifdef __HAVE_68881__
#error Hardware floating point is not an SDK default
#endif
_Static_assert(sizeof(enum { small=1 })==1,"short enum ABI");
_Static_assert(__builtin_types_compatible_p(__SIZE_TYPE__,unsigned long),"size type ABI");
extern int object;
int load(void) { return object; }
""")
        out=self.out/'defaults.s'
        run([PREFIX+'gcc','-Os','-S',src,'-o',out])
        self.assertIn('.os3k.groups',out.read_text())
        macros=run([PREFIX+'gcc','-mno-os3k-relax','-dM','-E','-x','c','/dev/null']).stdout.decode()
        self.assertNotIn('#define __OS3K_RELAX__',macros)

    def test_nontrig_math_does_not_link_trig(self):
        if not MATH:
            self.skipTest('shared math is explicitly disabled')
        if 'm68k-elf-' not in PREFIX:
            self.skipTest('standalone runtime only')
        source=self.out/'nontrig.c'
        source.write_text('extern double sqrt(double);\nvolatile double input=4, result;\n'
                          'void Os3kEntry(void) { result=sqrt(input); }\n')
        obj=self.out/'nontrig.o'
        run([PREFIX+'gcc','-Os','-ffunction-sections','-fdata-sections','-c',source,'-o',obj])
        libraries=runtime_libraries()
        output,_=self.link('',extra=[obj,'--start-group',*libraries,'--end-group'])
        names=symbols(elf(output))
        self.assertIn('sqrt',names)
        self.assertFalse(any('rem_pio2' in name or name in ('sin','cos','sinf','cosf',
                             '__kernel_sin','__kernel_cos') for name in names))
        self.assertNotIn('_impure_ptr',names)
        self.assertNotIn('impure_data',names)
        self.assertNotIn('os3k_math_signgam',names)
        self.assertEqual(fixups(output),[])

    def test_elf_runtime_libraries(self):
        if 'm68k-elf-' not in PREFIX:
            self.skipTest('ELF runtime build only')
        self.exercise_crt(far=True,gap=80000,runtime=True)


    def exercise_crt(self, *, far=False, optimization='-Os', frame='-fomit-frame-pointer', gap=40000, speed_placement=False, runtime=False):
        # Execute the actual SDK CRT and freshly compiled C at two independent
        # flash/RAM placements. No firmware services or saved sessions involved.
        code = self.out / 'applet.c'
        code.write_text("""#include <stdarg.h>
int value = 17;
int *ptr = &value;
struct PointerBox { int pad; int *member; };
struct PointerBox box = { 0, &value };
const char text[] = "abc";
const char *romptr = text;
static int seen;
int far_data;
int *far_ref = &far_data;
static __attribute__((noinline)) int sum(int count, ...) {
    va_list ap; int result = 0; va_start(ap, count);
    while (count--) result += va_arg(ap, int);
    va_end(ap); return result;
}
static __attribute__((noinline)) int frame_test(int n) {
    volatile int a[n]; a[0] = value; a[n-1] = sum(3, 1, 2, 3);
    return a[0] + a[n-1];
}
static __attribute__((noinline,noclone)) int *field_pointer(void) { return box.member; }
struct LargeResult { int a,b,c,d; };
static __attribute__((noipa)) struct LargeResult large_result(int n) {
    struct LargeResult result={n,n+1,n+2,n+3}; return result;
}
static __attribute__((noipa)) int hidden_result_argument(void) {
    struct LargeResult result=large_result(23);
    return result.a+result.b+result.c+result.d;
}
extern const int compare_rom;
static __attribute__((noipa)) int rom_compare(int n) { return compare_rom<n; }
int compare_value=17;
short compare_short=-5;
unsigned char compare_byte=201;
static __attribute__((noipa)) int compare_ops(int n) {
    return (compare_value<n) | ((compare_value==n)<<1)
        | ((compare_value!=0)<<2) | ((compare_value>=n)<<3);
}
static __attribute__((noipa)) int compare_branch(int n) {
    if(compare_value<n)return 23;else return 47;
}
static __attribute__((noipa)) int compare_small(short n,unsigned char c) {
    return (compare_short<n)+2*(compare_byte>c);
}
static __attribute__((noipa)) int region_a(int n) {return n+3;}
static __attribute__((noipa)) int region_b(int n) {return n+5;}
static __attribute__((noipa)) int region_calls(int n) {
    int v=region_a(n);v+=region_b(n+1);v+=region_a(n+2);return v;
}
static __attribute__((noipa)) int *pointer_result(void) { return &value; }
static __attribute__((noipa)) int *pointer_tail(void) { return pointer_result(); }
static __attribute__((noipa)) int pointer_read(void) { return *pointer_result() + 1; }
static __attribute__((noinline,noclone)) int direct_tail(int n) { return sum(1,n); }
static __attribute__((noinline,noclone)) int broader(int n) {
    int temp=value; value=31; value+=n; value^=7;
    int result=value; value=temp;
    return result;
}
int copy_sink;
static __attribute__((noipa)) void increment_value(void) { value += 3; }
static __attribute__((noipa)) void mask_value(void) { value ^= 7; }
static __attribute__((noipa)) void copy_value(void) { copy_sink = value; }
static __attribute__((noipa)) int pointer_argument(int *p) { return *p; }
static __attribute__((noipa)) int memory_operations(void) {
    increment_value(); mask_value(); copy_value();
    int result = pointer_argument(&value);
    value = 17;
    return result + copy_sink;
}
static __attribute__((noinline,noclone)) int live_value(void) {
    register int *p __asm__("a0") = &value;
    int v = *p;
    __asm__ volatile ("" : "+a" (p) : : "memory");
    return v + (p == &value);
}
static __attribute__((noipa)) int switch_effect(const char *s) { return *s; }
static __attribute__((noipa)) int switched_call(int n) {
    switch(n) {
      case 1: switch_effect("one"); return 91;
      case 2: switch_effect("two"); return 23;
      case 3: switch_effect("three"); return 45;
      case 4: switch_effect("four"); return 61;
      case 5: switch_effect("five"); return 17;
      default:return -1;
    }
}
static __attribute__((noinline,noclone)) int computed(int n) {
    static const void *table[] = { &&a, &&b, &&c };
    goto *table[n];
    a: return value + 2;
    b: return value + 5;
    c: return value - 3;
}
static __attribute__((noinline,noclone,optimize("no-tree-switch-conversion"))) int switched(int n) {
    switch (n) {
      case 0: return value+2; case 1: return value+5;
      case 2: return value-3; case 3: return value+7;
      case 4: return value-9; case 5: return value+11;
      case 6: return value-13; case 7: return value+17;
      default: return value-19;
    }
}
static __attribute__((noinline,noclone)) const char *literal(int n) {
    return n ? "prefix-tail" : "tail";
}
extern int native_flags(void);
int BwProcessMessage(int msg, unsigned param, unsigned *status) {
    if (msg != 24 || param != 123 || seen || *ptr != 17 || ptr != &value
        || romptr != text || romptr[2] != 'c' || native_flags()
        || *far_ref || far_ref != &far_data || frame_test(17) != 23
        || field_pointer()!=&value || pointer_tail()!=&value || pointer_read()!=18
        || hidden_result_argument()!=98
        || compare_ops(19)!=5 || compare_ops(17)!=14 || compare_ops(15)!=12
        || compare_branch(18)!=23 || compare_branch(16)!=47
        || compare_small(-4,200)!=3 || compare_small(-6,202)!=0
        || region_calls(10)!=44 || rom_compare(18)!=1 || rom_compare(16)!=0
        || direct_tail(9)!=9 || broader(2)!=38
        || memory_operations()!=38 || value!=17 || copy_sink!=19
        || live_value()!=18 || computed(0)!=19 || computed(1)!=22 || computed(2)!=14
        || switched_call(1)!=91 || switched_call(2)!=23 || switched_call(3)!=45
        || switched_call(4)!=61 || switched_call(5)!=17 || switched_call(6)!=-1
        || switched(0)!=19 || switched(2)!=14 || switched(5)!=28
        || switched(7)!=34 || switched(10)!=-2
        || literal(1)[0]!='p' || literal(0)[0]!='t' || literal(0)[3]!='l') return 9;
    *far_ref = 91; if (far_data != 91) return 10;
    seen = 1;
    *status = 0x12345678;
    return 0;
}
""")
        runtime_objects = []
        if runtime:
            smoke = self.out/'runtime-smoke.c'
            smoke.write_text((HERE/'runtime-smoke.c').read_text())
            smoke_obj = self.out/'runtime-smoke.o'
            run([PREFIX+'gcc','-Os','-ffunction-sections','-fdata-sections',
                 *(['-DOS3K_TEST_LIBM'] if MATH else []),
                 *(['-DOS3K_TEST_LIBGCC'] if BUILTINS == 'libgcc' else []),'-c',smoke,'-o',smoke_obj])
            runtime_objects = [smoke_obj, '--start-group'] + runtime_libraries() + ['--end-group']
            code.write_text(code.read_text().replace('int BwProcessMessage(', 'extern int runtime_smoke(void);\nint BwProcessMessage(').replace(
                '    if (msg != 24', '    int runtime_result=runtime_smoke(); if (runtime_result) return 40+runtime_result;\n    if (msg != 24'))
        flag_source, flag_obj = self.out / 'flags.s', self.out / 'flags.o'
        lines = ['.text', '.globl native_flags', 'native_flags:',
                 ' lea 0(%pc),%a1',
                 ' os3k_ref flag_target,%a1']
        for mode in range(32):
            lines += [f' move.w #{mode},%ccr',
                      ' lea 0(%pc),%a0',
                      ' os3k_ref flag_target,%a0',
                      ' move.w %sr,%d0', ' and.l #31,%d0',
                      f' cmpi.l #{mode},%d0', ' os3k_br jne,flag_fail',
                      ' cmpa.l %a1,%a0', ' os3k_br jne,flag_fail']
        lines += [' cmpi.l #123,(%a1)', ' os3k_br jne,flag_fail',
                  ' moveq #0,%d0', ' rts', 'flag_fail:', ' moveq #1,%d0',
                  ' rts', '.section .rodata.flagtarget,"a"', 'flag_target: .long 123', '.globl compare_rom', 'compare_rom: .long 17']
        flag_source.write_text(MARKER_MACRO+'\n'.join(lines)+'\n')
        run([PREFIX+'as', '-m68000', flag_source, '-o', flag_obj])
        obj, crt = self.out / 'applet.o', self.out / 'crt.o'
        run([PREFIX + 'gcc', '-m68000', '-msoft-float', '-msep-data', optimization,
             frame, '-ffunction-sections', '-fdata-sections', '-mos3k-relax',
             '-c', code, '-o', obj])
        run(['m68k-linux-gnu-gcc', '-m68000', '-c', SDK / 'os3k/crt0.S', '-o', crt])
        extra = [obj, crt, flag_obj] + runtime_objects
        if speed_placement: extra += ['--os3k-speed-placement']
        if far:
            padding, padding_obj = self.out/'padding.s', self.out/'padding.o'
            padding.write_text(f'.text\n.globl rom_padding\nrom_padding: .space {gap}\n'
                               f'.bss\n.globl ram_padding\nram_padding: .space {gap}\n')
            run([PREFIX+'as', '-m68000', padding, '-o', padding_obj])
            # Put the padding object's ordinary BSS before the C object's BSS.
            # This forces far_data beyond the padding without a heap section.
            extra = [padding_obj, '-u', 'rom_padding', '-u', 'ram_padding'] + extra
        for relax in (False, True):
            with self.subTest(relax=relax):
                output, _ = self.link('', extra=extra, relax=relax)
                self.assertGreaterEqual(len(fixups(output)), 7) if runtime else self.assertEqual(len(fixups(output)), 7)
                image = elf(output)
                v = symbols(image)
                if runtime:
                    self.assertNotIn('_impure_ptr',v)
                    self.assertNotIn('impure_data',v)
                    states={sym.name:sym['st_size'] for sym in image.get_section_by_name('.symtab').iter_symbols()}
                    if MATH:
                        self.assertEqual(states['os3k_math_errno'],4)
                        self.assertEqual(states['os3k_math_signgam'],4)
                    else:
                        self.assertNotIn('os3k_math_errno',states)
                        self.assertNotIn('os3k_math_signgam',states)
                flat = self.out / 'applet.bin'
                run(['m68k-linux-gnu-objcopy', '-O', 'binary', output, flat])
                driver = self.out / 'driver.s'
                entry = v['Os3kEntry']
                if far:
                    self.assertGreaterEqual(v['far_data'] - v['ram_padding'], gap)
                ram_bytes = max(512, v['__os3k_ram_size'])
                self.assertEqual(v.get('__os3k_got_size',0), 0)
                driver.write_text(f""".text
.globl _start
_start:
 lea ram1,%a5
 lea image1+{entry},%a4
 bsr test
 tst.l %d0
 bne fail
 lea ram2,%a5
 lea image2+{entry},%a4
 bsr test
 tst.l %d0
 bne fail
 moveq #0,%d1
 bra exit
fail: move.l %d0,%d1
exit: moveq #1,%d0
 trap #0
test:
 move.l %a5,%a2
 move.l %a5,%a0
 move.l #{ram_bytes},%d0
dirty: move.b #0xa5,(%a0)+
 subq.l #1,%d0
 bne dirty
 lea status,%a0
 clr.l (%a0)
 move.l %a0,-(%sp)
 move.l #123,-(%sp)
 move.l #24,-(%sp)
 jsr (%a4)
 lea 12(%sp),%sp
 tst.l %d0
 bne done
 cmpa.l %a5,%a2
 bne bad
 cmpi.l #0x12345678,status
 bne bad
 rts
bad: moveq #2,%d0
done: rts
.balign 2
image1: .incbin "{flat}"
.space 512
.balign 2
image2: .incbin "{flat}"
.bss
.balign 4
ram1: .space {ram_bytes}
.space 256
ram2: .space {ram_bytes}
status: .space 4
""")
                driver_obj, executable = self.out / 'driver.o', self.out / 'driver'
                run(['m68k-linux-gnu-as', '-m68000', driver, '-o', driver_obj])
                run(['m68k-linux-gnu-ld', '-static', driver_obj, '-o', executable])
                run(['qemu-m68k', '-cpu', 'm68000', executable])

    def test_unmodified_binutils_behavior(self):
        source = self.out / 'ordinary.s'
        source.write_text('.text\n.globl _start\n_start: move.l data@GOT(%a5),%a0\n rts\n.data\ndata: .long 123\n')
        obj = self.out / 'ordinary.o'
        run([PREFIX+'as', '-m68000', source, '-o', obj])
        binaries = []
        for name, linker in [('stock', 'm68k-linux-gnu-ld'), ('patched', PREFIX + 'ld')]:
            output, flat = self.out / (name+'.elf'), self.out / (name+'.bin')
            run([linker, '--build-id=none', '-static', obj, '-o', output])
            run(['m68k-linux-gnu-objcopy', '-O', 'binary', output, flat])
            binaries.append(flat.read_bytes())
        self.assertEqual(*binaries)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--prefix', required=True)
    parser.add_argument('--math',action='store_true',help='exercise the explicitly installed shared libm')
    args, rest = parser.parse_known_args()
    PREFIX = args.prefix
    MATH = args.math
    unittest.main(argv=[sys.argv[0], *rest], verbosity=2)
