#!/usr/bin/env python3
"""Audit every declared syscall category and compare firmware-visible layouts.

This is a compiler/type audit. Live firmware execution is independently covered
by research/syscalls/coverage; it is not exhaustive ROM branch verification.
"""
from collections import Counter
from pathlib import Path
import argparse
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def run(args):
    return subprocess.check_output(list(map(str,args)),stderr=subprocess.STDOUT)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--prefix',default=str(ROOT/'toolchain/build/install/bin/m68k-elf-'))
    args=ap.parse_args()
    stubs=re.findall(r'^DEFINE_SYSCALL(?:_NEO)?\((\d+),\s*(\w+)\)',
                     (ROOT/'os3k/syscall.c').read_text(),re.M)
    assert len(stubs)==264
    with tempfile.TemporaryDirectory(prefix='os3k-syscall-abi-') as directory:
        out=Path(directory)
        run([args.prefix+'gcc','-I'+str(ROOT/'os3k'),'-aux-info',out/'api.aux',
             '-fsyntax-only','-x','c',ROOT/'os3k/os3k.h'])
        prototypes={m[2]:(m[1].strip(),m[3]) for m in re.finditer(
            r'\*/ extern (.*?)\b(\w+) \((.*?)\);',(out/'api.aux').read_text())}
        categories=Counter()
        for slot,raw in stubs:
            if raw=='_OS3K_errno':
                categories['internal errno']+=1
                continue
            name=raw if raw in prototypes else raw.removeprefix('_OS3K_')
            assert name in prototypes, f'{slot}: missing declaration for {raw}'
            result,params=prototypes[name]
            if result=='MarkupResult_t':
                assert 271<=int(slot)<=276
                categories['A0/A1 aggregate adapter']+=1
            elif '*' in result:
                categories['D0 pointer']+=1
                assert raw==name, f'redundant pointer adapter: {raw}'
            elif result=='void':
                categories['void']+=1
            else:
                assert result in {'size_t','uint8_t','KeyMod_e','int8_t','_Bool',
                    'uint16_t','uint32_t','int32_t','int','SendSpeed_e','BatteryType_e',
                    'char','Key_e','IrdaStatus_e','long int','int16_t','SpeechQueueResult_e'}, result
                categories['D0 scalar']+=1
        assert categories['D0 pointer']==20 and categories['A0/A1 aggregate adapter']==6
        # Capture every concrete public record and field; an ELF ABI change
        # must not silently alter a firmware wire layout or enum width.
        expressions=[];records=[]
        for header in sorted((ROOT/'os3k').glob('os3k*.h')):
            if 'internal' in header.name or header.name=='os3k_flash.h':continue
            text=re.sub(r'/\*.*?\*/|//[^\n]*','',header.read_text(),flags=re.S)
            for match in re.finditer(r'typedef struct\s+\w*\s*\{((?:[^{}]|\{[^{}]*\})*)\}\s*(\w+)\s*;',text,re.S):
                body,name=match.groups();records.append(name)
                expressions += [f'sizeof({name})',f'_Alignof({name})']
                body=re.sub(r'struct\s+\w*\s*\{[^{}]*\}', 'char', body)
                for field in body.split(';'):
                    field=field.strip()
                    if not field:continue
                    pointer=re.search(r'\(\s*\*\s*(\w+)\s*\)',field)
                    member=pointer[1] if pointer else re.search(r'(\w+)\s*(?:\[[^]]*\]\s*)*$',field)[1]
                    expressions.append(f'offsetof({name},{member})')
            for match in re.finditer(r'typedef enum\s+\w*\s*\{[^{}]*\}\s*(\w+)\s*;',text,re.S):
                expressions += [f'sizeof({match[1]})',f'_Alignof({match[1]})']
        assert len(records)>=19, records
        (out/'layout.c').write_text('#include "os3k.h"\nconst unsigned long layouts[]={'+','.join(expressions)+'};\n')
        layouts=[]
        for name,prefix,flags in [('linux','m68k-linux-gnu-', ['-m68000','-msoft-float','-mno-strict-align','-fshort-enums','-fno-store-merging']),('elf',args.prefix,[])]:
            run([prefix+'gcc',*flags,'-I'+str(ROOT/'os3k'),'-c',out/'layout.c','-o',out/(name+'.o')])
            run([prefix+'objcopy','-O','binary','--only-section=.rodata',out/(name+'.o'),out/(name+'.bin')])
            layouts.append((out/(name+'.bin')).read_bytes())
        assert layouts[0] and layouts[0]==layouts[1], 'firmware record/enum layout changed'
        print(f'PASS all {len(stubs)} syscall ABI categories: '+', '.join(f'{n} {k}' for k,n in sorted(categories.items())))
        print(f'PASS {len(records)} public records and {len(expressions)} size/alignment/field checks match the qualified firmware layouts')


if __name__=='__main__':main()
