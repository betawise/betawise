#!/usr/bin/env python3
"""Check ELF pointer returns, wire layouts and six-byte ROM result adapters."""
from pathlib import Path
import json
import os
import re
import subprocess
import tempfile
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[2]
CROSS = os.environ.get('CROSS_COMPILE', str(ROOT/'toolchain/build/install/bin/m68k-elf-'))
FLAGS = ['-mno-sep-data','-mno-os3k-relax','-Os','-fno-builtin','-ffunction-sections',
         '-fdata-sections','-I'+str(ROOT/'os3k')]


def run(args):
    subprocess.run(list(map(str,args)),check=True)


entries = json.loads((Path(__file__).with_name('pointer-services.json')).read_text())
source = '#include "os3k.h"\nuintptr_t mock_result;\nint test(void) {\n'
mocks = '#include "os3k.h"\nextern uintptr_t mock_result;\n'
for result in ('0','0x12345678'):
    source += f'mock_result={result};\n'
    for index,(name,params) in enumerate(entries,1):
        args=[]; checks=[]
        if params != 'void':
            for number,param in enumerate(params.split(','),1):
                kind,arg=param.strip().rsplit(' ',1)
                args.append(f'({kind}){number}')
                checks.append(f'(uintptr_t){arg}!={number}')
        source += f'if((uintptr_t){name}({", ".join(args)})!=mock_result)return {index};\n'
        if result == '0':
            condition=' || '.join(checks) or '0'
            mocks += f'''uintptr_t mock_{name}({params}) __asm__("{name}");
uintptr_t mock_{name}({params}) {{
 uintptr_t result=({condition})?0xdeadbeef:mock_result;
 __asm__ volatile("move.l #0x76543210,%%a0" ::: "a0");
 return result;
}}
'''
source += 'return 0; }\n'
source += '''
_Static_assert(__OS3K_ELF_ABI__==1,"OS3K ELF required");
_Static_assert(__builtin_types_compatible_p(size_t,unsigned long),"ELF size_t");
_Static_assert(__builtin_types_compatible_p(ptrdiff_t,long),"ELF ptrdiff_t");
_Static_assert(sizeof(MarkupResult_t)==6 && offsetof(MarkupResult_t,offset)==2,"six-byte result");
_Static_assert(sizeof(AppletHeader_t)==0x94 && offsetof(AppletHeader_t,entryPoint)==0x84,"header");
_Static_assert(sizeof(FileInfo_t)==0x48 && offsetof(FileInfo_t,name)==0x34,"file");
_Static_assert(sizeof(FontHeader_t)==16 && offsetof(FontHeader_t,bitmap_data)==12,"font");
_Static_assert(sizeof(BufferSearch_t)==18 && offsetof(BufferSearch_t,case_sensitive)==16,"search");
'''
start='''.text
.globl _start
_start:
 jsr test
 move.l %d0,%d1
 moveq #1,%d0
 trap #0
'''
with tempfile.TemporaryDirectory(prefix='os3k-elf-abi-') as temp:
    out=Path(temp)
    for name,text in [('test.c',source),('mocks.c',mocks),('start.S',start)]:
        (out/name).write_text(text)
    run([CROSS+'gcc',*FLAGS,'-nostdlib','-static','-Wl,--gc-sections',out/'start.S',
         out/'test.c',out/'mocks.c','-o',out/'test.elf'])
    run(['qemu-m68k','-cpu','m68000',out/'test.elf'])
    # Audit the actual assembled result thunks and every raw syscall opcode.
    run([CROSS+'gcc','-c',ROOT/'os3k/syscall.c','-o',out/'syscall.o'])
    helpers=[]
    with (out/'syscall.o').open('rb') as stream:
        image=ELFFile(stream)
        syms={s.name:s for s in image.get_section_by_name('.symtab').iter_symbols()}
        stubs=re.findall(r'^DEFINE_SYSCALL(?:_NEO)?\((\d+),\s*(\w+)\)',
                         (ROOT/'os3k/syscall.c').read_text(),re.M)
        assert len(stubs)==264
        for slot,name in stubs:
            sym=syms[name];section=image.get_section(sym['st_shndx'])
            assert section.data()[sym['st_value']:sym['st_value']+2] == (0xa000+4*int(slot)).to_bytes(2,'big'), name
        for name,offset in [('MarkupParse',24),('MarkupGetAttribute',24),('MarkupGetText',20),
                            ('MarkupFindElements',24),('MarkupGetChildAttribute',28),('MarkupGetChildText',24)]:
            helper=syms['_OS3K_Call'+name];raw=syms['_OS3K_'+name]
            section=image.get_section(helper['st_shndx'])
            assert raw['st_value']==helper['st_value']+4
            assert section.data()[helper['st_value']:raw['st_value']]==bytes.fromhex('226f')+offset.to_bytes(2,'big'), name
            helpers.append((name,section.data()[helper['st_value']:raw['st_value']]))
    # Execute the real C adapters with the actual assembled A1 setup bytes.
    # QEMU has no OS3K A-line dispatcher, so only the ROM body is mocked.
    assembly='.text\n'
    for name,code in helpers:
        assembly += '.globl _OS3K_Call'+name+'\n_OS3K_Call'+name+':\n'
        assembly += '.byte '+','.join(str(n) for n in code)+'\n'
        assembly += """ move.b mock_status+3,(%a1)
 move.b #0xa5,1(%a1)
 move.l mock_offset,2(%a1)
 movea.l #0x77777770,%a0
 move.l #0x76543210,%d0
 rts
"""
    calls=['MarkupParse(0,0,0,0,0)','MarkupGetAttribute(0,0,0,0,0)',
           'MarkupGetText(0,0,0,0)','MarkupFindElements(0,0,0,0,0)',
           'MarkupGetChildAttribute(0,0,0,0,0)','MarkupGetChildText(0,0,0,0,0)']
    checks='#include "os3k.h"\nvolatile int mock_status,mock_offset;\nint test(void) {\n'
    for status in (0,12):
        checks += f'mock_status={status};mock_offset=0x12345678;\n'
        for index,call in enumerate(calls,1):
            checks += '{ MarkupResult_t r='+call+'; if(r.status!=mock_status || r.reserved || r.offset!='+('0' if status==0 else 'mock_offset')+f') return {index}; }}\n'
    checks+='return 0; }\n'
    (out/'markup-test.c').write_text(checks)
    (out/'markup-mocks.S').write_text(assembly)
    run([CROSS+'gcc',*FLAGS,'-nostdlib','-static','-Wl,--gc-sections',out/'start.S',
         out/'markup-test.c',out/'markup-mocks.S',ROOT/'os3k/os3k_markup.c',
         '-o',out/'markup.elf'])
    run(['qemu-m68k','-cpu','m68000',out/'markup.elf'])
print(f'PASS ELF ABI: {len(entries)} direct pointer services, wire layouts, 264 A-line opcodes and six executed A1 adapters (success/error normalization)')
