#!/usr/bin/env python3
"""Audit the installed ELF runtime archives without retaining extracted objects."""
import argparse
from io import BytesIO
from pathlib import Path
import subprocess
import tempfile
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix',type=Path,required=True,help='installed bin/m68k-elf- prefix')
    parser.add_argument('--math',action='store_true',help='also audit explicitly installed shared math')
    args=parser.parse_args()
    prefix=str(args.prefix)
    total=0
    libraries=['libgcc.a'] + (['libm.a','libos3k-support.a'] if args.math else [])
    for name in libraries:
        library=Path(subprocess.check_output([prefix+'gcc','-print-file-name='+name],text=True).strip())
        if not library.is_file(): raise RuntimeError('Missing runtime '+name)
        with tempfile.TemporaryDirectory(prefix='os3k-runtime-audit-') as directory:
            subprocess.run([prefix+'ar','x',str(library.resolve())],cwd=directory,check=True)
            objects=sorted(Path(directory).glob('*.o'))
            members=subprocess.check_output([prefix+'ar','t',str(library.resolve())],text=True).splitlines()
            if len(objects)!=len(members):
                raise RuntimeError(f'{name}: extraction lost duplicate or non-object members')
            for obj in objects:
                elf=ELFFile(BytesIO(obj.read_bytes()))
                if elf['e_machine']!='EM_68K': raise RuntimeError('Wrong target: '+str(obj))
                symtab=elf.get_section_by_name('.symtab')
                forbidden={'_impure_ptr','_global_impure_ptr','impure_data','__getreent','__sinit'}
                found={sym.name for sym in symtab.iter_symbols()} & forbidden
                if found: raise RuntimeError(f'{name}:{obj.name}: Newlib state {sorted(found)}')
                if name=='libos3k-support.a':
                    state=sum(sec['sh_size'] for sec in elf.iter_sections()
                              if sec['sh_flags'] & 3 == 3)
                    if state!=4: raise RuntimeError(f'{obj.name}: expected one 4-byte scalar, got {state}')
                for section in elf.iter_sections():
                    if not isinstance(section,RelocationSection): continue
                    for rel in section.iter_relocations():
                        if 7<=rel['r_info_type']<=18:
                            raise RuntimeError(f'{name}:{obj.name}: GOT/PLT relocation {rel["r_info_type"]}')
            total+=len(objects)
            print(f'PASS {name}: {len(objects)} m68k objects, no GOT/PLT or Newlib reentrancy state')
    print(f'PASS runtime audit: {total} objects')

if __name__=='__main__': main()
