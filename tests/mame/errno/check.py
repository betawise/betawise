#!/usr/bin/env python3
"""Run writable SDK errno against three original ROMs in disposable MAME state."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from elftools.elf.elffile import ELFFile

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
WS=REPO.parent
FLAGS=['-m68000','-msoft-float','-mno-strict-align','-msep-data',
       '-fomit-frame-pointer','-fshort-enums','-fno-store-merging','-Os',
       '-fno-builtin','-ffunction-sections','-fdata-sections','-I'+str(REPO/'os3k')]


def run(args,**kw):
    p=subprocess.run(list(map(str,args)),capture_output=True,text=True,**kw)
    if p.returncode:raise RuntimeError(str(args)+'\n'+p.stdout+'\n'+p.stderr)
    return p.stdout


def build(work,prefix,image,report):
    work.mkdir()
    for name,source in [('stdlib',REPO/'os3k/os3k_errno.c'),('syscall',REPO/'os3k/syscall.c'),('probe',HERE/'probe.c')]:
        run([prefix+'gcc',*FLAGS,'-c',source,'-o',work/(name+'.o')])
    # Test the actual compiler defaults, including ELF's full-width groups.
    # Ordinary relocations execute their unrelaxed fallbacks in this RAM image.
    (work/'entry.s').write_text('.text\n.globl entry\nentry:\n move.l #'+str(report)+',-(%sp)\n bsr.w errno_probe\n addq.l #4,%sp\n rts\n')
    run([prefix+'as','-m68000',work/'entry.s','-o',work/'entry.o'])
    (work/'probe.lds').write_text(f'''ENTRY(entry)
SECTIONS {{
 . = {image};
 .text : {{ *(.text .text.*) }}
 .rodata : {{ *(.rodata .rodata.*) }}
 . = {image+0x4000};
 .got : {{ _GLOBAL_OFFSET_TABLE_ = .; *(.got.plt) *(.got .got.*) }}
 .data : {{ *(.data .data.*) }}
 .bss : {{ *(.bss .bss.*) *(COMMON) }}
 /DISCARD/ : {{ *(.os3k.*) *(.comment) *(.note*) }}
}}\n''')
    run([prefix+'ld','--gc-sections','-static','-T',work/'probe.lds',
         work/'entry.o',work/'probe.o',work/'stdlib.o',work/'syscall.o','-o',work/'probe.elf'])
    run([prefix+'objcopy','-O','binary',work/'probe.elf',work/'probe.bin'])
    with (work/'probe.elf').open('rb') as f:
        elf=ELFFile(f);symbols={s.name:s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()}
        assert symbols['__errno']==symbols['_OS3K_errno_location']
        for sec in elf.iter_sections():
            if sec['sh_flags']&3==3 and sec.name not in ('.got',):
                assert sec['sh_size']==0,(sec.name,sec['sh_size'])
        section=elf.get_section(elf.get_section_by_name('.symtab').get_symbol_by_name('_OS3K_errno')[0]['st_shndx'])
        offset=symbols['_OS3K_errno']-section['sh_addr']
        assert section.data()[offset:offset+2]==bytes.fromhex('a32c')
    return dict(path=str(work/'probe.bin'),entry=symbols['entry'],a5=symbols['_GLOBAL_OFFSET_TABLE_'])


def fixture(work,row):
    system=(WS/row['path']).read_bytes()
    assert hashlib.sha256(system).hexdigest()==row['sha256']
    neo=row['name']!='as3000';driver='asneo' if neo else 'asma3k'
    romdir=work/'roms'/driver;romdir.mkdir(parents=True)
    nv=work/'nvram'/driver;nv.mkdir(parents=True)
    cfg=work/'cfg';cfg.mkdir()
    if neo:
        old=row['name']=='neo_3_01'
        firmware=WS/('Ghidra/Alphasmart 3000/SmartApplets' if old else 'Ghidra/Alphasmart Neo/SmartApplets')
        small=(firmware/('SMALLOS3KNeoROM.OS3KOS' if old else 'smallos3kneorom.os3kos')).read_bytes()
        flash=bytearray(b'\xff'*0x400000);flash[:len(small)]=small
        if old:
            flash[0x1c0000:0x200000]=system[:0x40000];flash[0x6000:0x6014]=system[0x40000:0x40014]
        else:
            source=0
            for off in range(0x50,0x70,8):
                address=int.from_bytes(system[off:off+4],'big');size=int.from_bytes(system[off+4:off+8],'big')
                if not address and not size:break
                size=(size+1023)&~1023
                flash[address-0x400000:address-0x400000+size]=system[source:source+size];source+=size
        (nv/'flashnv').write_bytes(flash)
        for filename in ['smallos3kneorom.os3kos','os3kneorom.os3kos']:
            shutil.copyfile(WS/'Ghidra/Alphasmart Neo/SmartApplets'/filename,romdir/filename)
        (cfg/'asneo.cfg').write_text('<mameconfig version="10"><system name="asneo"><input><port tag=":NOR_PROFILE" type="CONFIG" mask="1" defvalue="0" value="1" /></input></system></mameconfig>')
        image,stack,report,park=0x60000,0x74000,0x76000,0x75000
        exe=WS/'mame/mame'
    else:
        small=(WS/'mame/roms/asma3k/smallos3krom.os3kos').read_bytes()
        flash=bytearray(b'\xff'*0x100000);flash[:len(small)]=small;flash[0xc0000:]=system[:0x40000];flash[0x4000:0x7bf0]=system[0x40000:]
        if sys.byteorder=='little':flash[0::2],flash[1::2]=flash[1::2],flash[0::2]
        (nv/'flash').write_bytes(flash)
        (romdir/'smallos3krom.os3kos').write_bytes(small);(romdir/'os3krom.os3kos').write_bytes(system)
        image,stack,report,park=0x20000,0x34000,0x36000,0x35000
        exe=WS/'mame/mame'
    return driver,exe,image,stack,report,park


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output',type=Path,help='explicitly retain diagnostic artifacts')
    ap.add_argument('--elf-prefix',default=str(WS/'.research-work/os3k-elf-toolchain/install/bin/m68k-elf-'))
    a=ap.parse_args()
    with tempfile.TemporaryDirectory(prefix='os3k-errno-roms-') as temporary:
        root=a.output.resolve() if a.output else Path(temporary);root.mkdir(parents=True,exist_ok=True)
        for row in json.loads((REPO/'research/abi-audit/rom-inventory.json').read_text()):
            work=root/row['name'];work.mkdir()
            driver,exe,image,stack,report,park=fixture(work,row)
            probes=[]
            for name,prefix in [('linux','m68k-linux-gnu-'),('elf',a.elf_prefix)]:
                probe=build(work/name,prefix,image,report);probe['name']=name;probes.append(probe)
            system=(WS/row['path']).read_bytes();getter=row['targets'][203];off=getter-row['base'];cell=int.from_bytes(system[off+2:off+6],'big')
            table=row['base']+row['table_offset'];mask='000007fc' if row['name']=='neo_3_15' else '000003fc'
            signature=bytes.fromhex('206f000230100280'+mask+'41f9')+table.to_bytes(4,'big')+bytes.fromhex('d1c05c8f20504ed0')
            handler=row['base']+system.index(signature)
            definitions=dict(image=image,stack=stack,report=report,park=park,table=table,getter=getter,cell=cell,handler=handler)
            lua='local model='+json.dumps(row['name'])+'\n'
            lua+='\n'.join(f'local {k}={v}' for k,v in definitions.items())+'\n'
            lua+='local probes={'+','.join('{name='+json.dumps(p['name'])+',path='+json.dumps(p['path'])+',entry='+str(p['entry'])+',a5='+str(p['a5'])+'}' for p in probes)+'}\n'
            lua+=(HERE/'probe.lua').read_text();(work/'probe.lua').write_text(lua)
            command=[exe,driver,'-rompath',str(work/'roms')+';'+str(WS/'mame/roms'),'-nvram_directory',work/'nvram','-cfg_directory',work/'cfg','-video','none','-sound','none','-nothrottle','-seconds_to_run','30','-autoboot_delay','0','-autoboot_script',work/'probe.lua', '-noreadconfig']
            p=subprocess.run(list(map(str,command)),cwd=work,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},capture_output=True,text=True,timeout=120)
            text=p.stdout+p.stderr;(work/'mame.log').write_text(text)
            assert p.returncode==0 and 'PASS errno '+row['name']+' both compilers' in text and 'FAIL errno' not in text and 'LUA ERROR' not in text,text
            print('\n'.join(line for line in text.splitlines() if line.startswith('PASS errno')),flush=True)
        print('PASS SDK errno: 3 ROMs x 2 compilers; disposable diagnostics '+('retained' if a.output else 'removed'))


if __name__=='__main__':main()
