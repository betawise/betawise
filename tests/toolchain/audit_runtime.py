#!/usr/bin/env python3
"""Audit the installed ELF runtime archives without retaining extracted objects."""
import argparse
import re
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
                if elf.get_section_by_name('.text')['sh_size'] and (
                        elf.get_section_by_name('.os3k.runtime') or (
                        elf.get_section_by_name('.os3k.opaque')
                        and elf.get_section_by_name('.os3k.insns'))):
                    starts=set()
                    for edge_name in ('.rela.os3k.edges','.rela.os3k.gasedges'):
                        edges=elf.get_section_by_name(edge_name)
                        if edges:
                            starts.update(r['r_addend'] for r in edges.iter_relocations()
                                          if r['r_offset'] % 20 == 0)
                    pc16={r['r_offset'] for section in elf.iter_sections()
                          if isinstance(section,RelocationSection)
                          and elf.get_section(section['sh_info']).name=='.text'
                          for r in section.iter_relocations() if r['r_info_type']==5}
                    disassembly=subprocess.check_output([prefix+'objdump','-d',str(obj)],text=True)
                    # Every direct local Bcc/BRA/BSR and DBcc must be tracked;
                    # otherwise deleting earlier bytes would leave stale bits.
                    for line in disassembly.splitlines():
                        match=re.match(r'^\s*([0-9a-f]+):\s+(?:[0-9a-f]{4}\s+)+([a-z]+)\s+(.*)',line)
                        if not match:continue
                        address,op,operand=match.groups()
                        if op=='lea' and '%pc@(' in operand:
                            at=int(address,16)
                            text=elf.get_section_by_name('.text').data()
                            if text[at+2:at+4]!=b'\0\0' and at+2 not in pc16:
                                raise RuntimeError(f'{obj.name}: untracked PC continuation: {line}')
                        if (op.startswith('b') or op.startswith('db')) and re.search(r'[0-9a-f]+ <',operand):
                            if int(address,16) not in starts:
                                raise RuntimeError(f'{obj.name}: untracked local branch: {line}')
                for section in elf.iter_sections():
                    if not isinstance(section,RelocationSection): continue
                    for rel in section.iter_relocations():
                        if 7<=rel['r_info_type']<=18:
                            raise RuntimeError(f'{name}:{obj.name}: GOT/PLT relocation {rel["r_info_type"]}')
            total+=len(objects)
            print(f'PASS {name}: {len(objects)} m68k objects, no GOT/PLT or Newlib reentrancy state')
    print(f'PASS runtime audit: {total} objects')

if __name__=='__main__': main()
