#!/usr/bin/env python3
"""Execute the actual OS3K-compiled resolver against original ROM bytes in QEMU.

Optional --mame also supplies the live A-line vector in disposable original-ROM
sessions. No screens, models, network, saved sessions, or ROM files are changed.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
WORKSPACE = REPO.parent
PREFIX = REPO/'toolchain/build/install/bin/m68k-elf-'
PROFILES = {'as3000': (0x4d12d4, 0),
            'neo_3_01': (0x5d5320, 0x5cffac),
            'neo_3_15': (0x426768, 0x420c20)}


def run(args, **kwargs):
    p = subprocess.run(list(map(str, args)), capture_output=True, text=True, **kwargs)
    if p.returncode:
        raise RuntimeError(f'{args[0]} exited {p.returncode}\n{p.stdout}\n{p.stderr}')
    return p.stdout


def compile_resolver(out, name, flags):
    obj = out/(name+'.o')
    run([str(PREFIX)+'gcc', '-Os', '-mno-os3k-relax', '-ffunction-sections',
         '-fdata-sections', '-Wall', '-Wextra', '-Werror', *flags,
         '-c', HERE/'resolver.c', '-o', obj])
    size = sum(int(line.split()[1]) for line in run([str(PREFIX)+'size','-A',obj]).splitlines()
               if line.startswith(('.text','.rodata')))
    return obj, size


def qemu(out, objects, roms):
    assembly = ['.text\n.global _start\n_start:\n jsr test_main\n move.l %d0,%d1\n moveq #1,%d0\n trap #0\n']
    for r in roms:
        assembly += [f'.section .rom_{r["name"]},"aw"\n.incbin "{WORKSPACE/r["path"]}"\n']
    assembly += ['.section .note.GNU-stack,"",@progbits\n']
    (out/'images.S').write_text(''.join(assembly))
    run(['m68k-linux-gnu-as','-m68000',out/'images.S','-o',out/'images.o'])
    # Mutations affect only these embedded, disposable copies. Never call ROM.
    (out/'test.c').write_text(r'''
#include <stdint.h>
uintptr_t find_raster_op(const uint16_t *);
static uintptr_t find(uintptr_t h) { return find_raster_op((const uint16_t *)h); }
int test_main(void) {
    uint16_t *h=(uint16_t *)0x5d5320;
    uint32_t *table=(uint32_t *)0x5f1546;
    uint16_t *mode=(uint16_t *)0x5d0ee6;
    uint16_t *raster=(uint16_t *)0x5cffac;
    uint32_t saved; uint16_t word, call[2]; uint32_t signature[2];
    if(find(0x5d5320)!=0x5cffac) return 1;
    if(find(0x426768)!=0x420c20) return 2;
    if(find(0x4d12d4)!=0) return 3;
    if(find(0)||find(0x426769)||find(0x800000)) return 4;
    word=h[0]; h[0]^=1; if(find((uintptr_t)h)) return 5; h[0]=word;
    saved=*(uint32_t *)(h+7); *(uint32_t *)(h+7)=0;
    if(find((uintptr_t)h)) return 6; *(uint32_t *)(h+7)=saved;
#ifndef FIXED
    saved=table[6];table[6]=0;
    if(find((uintptr_t)h)) return 7;table[6]=saved;
#endif
    saved=table[19];table[19]=1;
    if(find((uintptr_t)h)) return 8;table[19]=0x800000;
    if(find((uintptr_t)h)) return 9;table[19]=saved;
    word=raster[0];raster[0]^=1;
    if(find((uintptr_t)h)) return 10;raster[0]=word;
    /* A second matching candidate must cause ambiguity, not first-hit wins. */
    signature[0]=*(uint32_t *)(raster+16);signature[1]=*(uint32_t *)(raster+18);
    *(uint32_t *)(raster+16)=*(uint32_t *)raster;
    *(uint32_t *)(raster+18)=*(uint32_t *)(raster+2);
    call[0]=mode[16];call[1]=mode[17];mode[16]=0x6100;
    mode[17]=(uintptr_t)(raster+16)-(uintptr_t)(mode+17);
#ifndef FIXED
    if(find((uintptr_t)h)) return 11;
#endif
    mode[16]=call[0];mode[17]=call[1];
    *(uint32_t *)(raster+16)=signature[0];*(uint32_t *)(raster+18)=signature[1];
    /* If a populated export is removed, call following still finds the body. */
    table=(uint32_t *)0x44f15e;saved=table[19];table[19]=0;
    if(find(0x426768)!=0x420c20) return 12;table[19]=saved;
    return 0;
}
''')
    (out/'link.ld').write_text('ENTRY(_start)\nSECTIONS { . = 0x10000; .text : { *(.text*) } .data : { *(.data*) } .bss : { *(.bss*) }\n'
        + '\n'.join(f'.rom_{r["name"]} {r["base"]:#x} : {{ *(.rom_{r["name"]}) }}' for r in sorted(roms,key=lambda r:r['base']))+'\n}\n')
    for name, obj in objects.items():
        flags=['-DFIXED=1'] if name=='fixed-delta' else []
        run(['m68k-linux-gnu-gcc','-Os','-m68000','-ffreestanding','-fno-builtin',
             '-fno-pic','-fno-pie',*flags,'-c',out/'test.c','-o',out/'test.o'])
        elf=out/(name+'.elf')
        run(['m68k-linux-gnu-ld','-T',out/'link.ld',out/'images.o',out/'test.o',obj,'-o',elf])
        run(['qemu-m68k',elf])
        print(f'PASS {name}: actual native code, three ROMs and negative fixtures')


def mame(out, obj, roms, probe_script=None, entry="find_raster_op", probe_kind="rectangle"):
    run(['m68k-linux-gnu-ld','-Ttext=0x30000','-e',entry,obj,'-o',out/'probe.elf'])
    run(['m68k-linux-gnu-objcopy','-O','binary',out/'probe.elf',out/'probe.bin'])
    blob=(out/'probe.bin').read_bytes()
    for r in roms:
        folder=out/r['name'];folder.mkdir()
        neo=r['name']!='as3000';driver='asneo' if neo else 'asma3k'
        romdir=folder/'roms'/driver;romdir.mkdir(parents=True)
        if neo:
            fw=WORKSPACE/'Ghidra/Alphasmart Neo/SmartApplets'
            (romdir/'os3kneorom.os3kos').symlink_to(WORKSPACE/r['path'] if 'small_path' in r else fw/'os3kneorom.os3kos')
            (romdir/'smallos3kneorom.os3kos').symlink_to(WORKSPACE/r['small_path'] if 'small_path' in r else fw/'smallos3kneorom.os3kos')
            if r['base']==0x5c0000:
                system=(WORKSPACE/r['path']).read_bytes()
                small=(WORKSPACE/r['path']).parent/'SMALLOS3KNeoROM.OS3KOS'
                small=small.read_bytes()
                flash=bytearray(b'\xff'*0x400000)
                flash[:len(small)]=small
                flash[0x1c0000:0x200000]=system[:0x40000]
                flash[0x6000:0x6014]=system[0x40000:0x40014]
                nvram=folder/'nvram/asneo';nvram.mkdir(parents=True)
                (nvram/'flashnv').write_bytes(flash)
                cfg=folder/'cfg';cfg.mkdir()
                (cfg/'asneo.cfg').write_text('<mameconfig version="10"><system name="asneo"><input><port tag=":NOR_PROFILE" type="CONFIG" mask="1" defvalue="0" value="1" /></input></system></mameconfig>')
        else:
            (romdir/'os3krom.os3kos').symlink_to(WORKSPACE/r['path'])
            (romdir/'smallos3krom.os3kos').symlink_to(WORKSPACE/'mame/roms/asma3k/smallos3krom.os3kos')
        expected_vector,expected=PROFILES[r['name']] if r['name'] in PROFILES else (r['handler'],r['raster_export'])
        script=f'''local cpu=manager.machine.devices[':maincpu'];local m=cpu.spaces.program
local frame,stable,last,phase=0,0,nil,0
local blob={{{','.join(map(str,blob))}}}
emu.register_frame_done(function()
 local ok,err=pcall(function()
  frame=frame+1;assert(frame<1800,'deadline')
  if phase==0 then
   local v=m:read_u32(0x28);stable=v==last and stable+1 or 1;last=v
   if v~={expected_vector} or stable<3 then return end
   for i,b in ipairs(blob)do m:write_u8(0x30000+i-1,b)end
   m:write_u16(0x37f00,0x60fe);m:write_u32(0x38000,0x37f00);m:write_u32(0x38004,v)
   cpu.state.SR.value=0x2700;cpu.state.SP.value=0x38000;cpu.state.PC.value=0x30000;phase=1
  else
   local pc=cpu.state.PC.value;if pc~=0x37f00 and pc~=0x37f02 then return end
   assert(cpu.state.D0.value=={expected},'wrong result '..string.format('%x',cpu.state.D0.value))
   print('PASS live resolver {r['name']}');manager.machine:exit()
  end
 end)
 if not ok then print('FAIL '..tostring(err));manager.machine:exit()end
end)
'''
        if probe_script is not None:
            script=probe_script(blob,expected_vector,r['name'])
        (folder/'probe.lua').write_text(script)
        command=[WORKSPACE/'mame'/('neodiag' if neo else 'mame'),driver,
                 '-rompath',str(folder/'roms')+';'+str(WORKSPACE/'mame/roms'),
                 '-nvram_directory',folder/'nvram','-cfg_directory',folder/'cfg',
                 '-video','none','-sound','none','-nothrottle','-seconds_to_run','45',
                 '-autoboot_delay','0','-autoboot_script',folder/'probe.lua']
        log=run(command,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},timeout=120)
        marker=f'PASS live {"resolver" if probe_script is None else probe_kind} {r["name"]}'
        assert marker in log and 'FAIL ' not in log,log[-3000:]
        print(marker + ': original ROM, disposable session')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mame',action='store_true')
    args=parser.parse_args()
    roms=json.loads((REPO/'research/abi-audit/rom-inventory.json').read_text())
    for r in roms:assert hashlib.sha256((WORKSPACE/r['path']).read_bytes()).hexdigest()==r['sha256']
    with tempfile.TemporaryDirectory(prefix='rasterop-discovery-')as folder:
        out=Path(folder);objects={}
        for name,flags in [('bounded-8',[]),('bounded-6',['-DRASTER_SIGNATURE_WORDS=3']),('fixed-delta',['-DRASTER_FIXED_DELTA=1'])]:
            obj,size=compile_resolver(out,name,flags);objects[name]=obj
            print(f'{name}: {size} code bytes, zero data/BSS',flush=True)
        qemu(out,objects,roms)
        if args.mame:mame(out,objects['bounded-8'],roms)


if __name__=='__main__':main()
