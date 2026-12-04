"""Preserve byte offsets within m68k GOT entries after a checked GNU link.

GCC can split a pointer load into words (notably with -malign-int). GNU ld
2.40 discards the RELA addend on GOT-offset relocations, so symbol+2@GOT
incorrectly reads the high word again. GOT entries are four-byte aligned;
the displacement residue distinguishes the broken and already-correct forms.
This changes resolved operand bytes only, never optimizer selection or layout.
"""
from elf_reader import Image
from io import BytesIO
from pathlib import Path
import hashlib
import re
import subprocess
import tempfile
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection
from elftools.elf.sections import SymbolTableSection

WIDTHS = {10: 4, 11: 2, 12: 1}  # R_68K_GOT{32,16,8}O

_SEEN_COMPLETE = set()

MARKER = re.compile(r'__os3k_got_slice_([124])_([123])_([0-9a-f]{64})_(\d+)')


def mark(path,objcopy='m68k-linux-gnu-objcopy'):
    """Save input RELA byte offsets in nonloaded symbols; ld erases addends."""
    path=Path(path);data=path.read_bytes();digest=hashlib.sha256(data).hexdigest()
    if digest in _SEEN_COMPLETE:return 0
    elf=ELFFile(BytesIO(data))
    if elf.elfclass!=32 or elf.little_endian or elf['e_machine']!='EM_68K':
        raise ValueError('GOT marking requires big-endian ELF32 m68k')
    if elf['e_type']!='ET_REL':raise ValueError('GOT marking requires a relocatable object')
    existing=set()
    if b'__os3k_got_slice_' in data:
        for section in elf.iter_sections():
            if isinstance(section,SymbolTableSection):
                for symbol in section.iter_symbols():
                    m=MARKER.fullmatch(symbol.name)
                    if m:existing.add((symbol['st_shndx'],symbol['st_value'],int(m[1]),int(m[2])))
    args=[]
    for section in elf.iter_sections():
        if not isinstance(section,RelocationSection):continue
        if not section.is_RELA():raise ValueError('implicit GOT relocation addends unsupported')
        for rel in section.iter_relocations():
            width=WIDTHS.get(rel['r_info_type']);addend=rel['r_addend']
            if width is None or addend==0:continue
            if not 0<addend<4:raise ValueError('unsupported offset outside four-byte GOT entry')
            key=(section['sh_info'],rel['r_offset'],width,addend)
            if key in existing:continue
            target=elf.get_section(section['sh_info'])
            if target['sh_type']=='SHT_NOBITS' or not 0<=rel['r_offset']<=target['sh_size']-width:
                raise ValueError('GOT slice outside file-backed input section')
            name=target.name
            if ',' in name or '=' in name:raise ValueError('unsupported GOT slice section name')
            marker=f'__os3k_got_slice_{width}_{addend}_{digest}_{len(args)//2}'
            args+=['--add-symbol',f'{marker}={name}:{rel["r_offset"]},local']
    if args:
        with tempfile.TemporaryDirectory(dir=path.parent)as directory:
            output=Path(directory)/'marked.o'
            subprocess.run([objcopy,*args,str(path),str(output)],check=True)
            output.replace(path)
        _SEEN_COMPLETE.add(hashlib.sha256(path.read_bytes()).hexdigest())
    else:
        _SEEN_COMPLETE.add(digest)
    return len(args)//2


def repair(path):
    path = Path(path)
    data = bytearray(path.read_bytes())
    image = Image.from_bytes(bytes(data), path)
    if image.header['e_type'] not in ('ET_EXEC', 'ET_DYN'):
        raise ValueError('GOT addends require a resolved linked ELF')
    bases=[symbol.value for symbol in image.all_symbols if symbol.name=='_GLOBAL_OFFSET_TABLE_']
    if any(base%4 for base in bases):raise ValueError('GOT base is not four-byte aligned')
    edits = []; correct = 0
    relocations={}
    for target_index, group in image.relocation_groups:
        for rel in group:
            if rel.kind in WIDTHS:
                key=(target_index,rel.offset)
                if key in relocations:raise ValueError('duplicate GOT relocation field')
                relocations[key]=rel
    for symbol in image.all_symbols:
        match=MARKER.fullmatch(symbol.name)
        if not match:continue
        width,addend=map(int,match.group(1,2));address=symbol.value
        key=(symbol.section,address)
        if key not in relocations or WIDTHS[relocations[key].kind]!=width:
            raise ValueError('GOT slice marker lacks its matching relocation')
        if relocations[key].addend not in (0,addend):
            raise ValueError('GOT slice addend changed unexpectedly')
        target=image.section_headers[symbol.section];offset=address-target['sh_addr']
        if target['sh_type']=='SHT_NOBITS' or not 0<=offset<=target['sh_size']-width:
            raise ValueError('GOT marker outside file-backed section')
        position=target['sh_offset']+offset
        value=int.from_bytes(data[position:position+width],'big',signed=True)
        if value%4==addend:
            correct+=1;continue
        if value%4:raise ValueError('GOT displacement is neither aligned nor corrected')
        fixed=value+addend
        if not -(1<<(width*8-1))<=fixed<(1<<(width*8-1)):
            raise ValueError('corrected GOT displacement overflows')
        edits.append(dict(address=address,marker=symbol.name,addend=addend,before=value,after=fixed))
        data[position:position+width]=fixed.to_bytes(width,'big',signed=True)
    # Validate every relocation before mutating the output.
    if edits:
        path.write_bytes(data)
    return dict(repaired=len(edits), already_correct=correct, edits=edits)
