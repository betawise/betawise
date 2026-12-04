#!/usr/bin/env python3
"""Compile current repository-flag probes and execute original-ROM ABI boundaries."""
from pathlib import Path
import json
import shlex
import subprocess
import sys
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / 'syscalls/file'))
from rom_probe import run

def prepare(rom, folder, script):
    neo = rom['name'] != 'as3000'
    base, result = (0x60000, 0x74000) if neo else (0x20000, 0x38000)
    makefile = folder / 'flags.mk'
    makefile.write_text(f"include {REPO}/Makefile.common\n.PHONY: probe_flags\nprobe_flags:\n\t@printf '%s\\n' '$(CFLAGS)'\n")
    flags = shlex.split(subprocess.check_output(['make', '-s', '-f', str(makefile), 'probe_flags'], text=True, cwd=REPO))
    # fno-builtin forces actual ROM calls instead of GCC builtin substitutions.
    flags += ['-fno-builtin', '-Wall', '-Wextra', '-Werror', f'-DRESULT={result}']
    assert all(f in flags for f in ('-m68000','-msoft-float','-mno-strict-align','-msep-data','-fomit-frame-pointer','-fshort-enums','-fno-store-merging','-Os'))
    print('FLAGS', rom['name'], ' '.join(flags), flush=True)
    asm = f'''.text
.globl observe_args
observe_args:
'''
    for i in range(6):
        asm += f' move.l {4+i*4}(%sp),%d0\n move.l %d0,{result+0x100+i*4}\n'
    asm += f''' rts
.globl callback_owned_entry
callback_owned_entry:
 move.l %a5,{result+26*4}
 move.l 4(%sp),{result+27*4}
 move.l %a5,-(%sp)
 lea _GLOBAL_OFFSET_TABLE_,%a5
 move.l 8(%sp),-(%sp)
 jsr callback_owned
 addq.l #4,%sp
 move.l (%sp)+,%a5
 rts
.section .note.GNU-stack,"",@progbits
'''
    (folder / 'entry.S').write_text(asm)
    objects = []
    for name, source in [('probe', HERE/'boundaries.c'), ('bridge', REPO/'os3k/os3k_abi_bridge.c'), ('stubs', REPO/'os3k/syscall.c')]:
        obj = folder / (name+'.o')
        subprocess.run([sys.executable,str(REPO/'tools/relative_calls.py'),'cc',*flags,'-c',str(source),'-o',str(obj)],check=True,cwd=REPO)
        objects.append(obj)
    subprocess.run(['m68k-linux-gnu-gcc','-m68000','-c',str(folder/'entry.S'),'-o',str(folder/'entry.o')],check=True)
    objects.append(folder/'entry.o')
    (folder/'link.ld').write_text(f'SECTIONS {{ . = {base}; .text : {{ *(.text*) *(.rodata*) }} .got : {{ _GLOBAL_OFFSET_TABLE_ = .; *(.got*) }} .data : {{ *(.data*) }} .bss : {{ *(.bss*) *(COMMON) }} }}')
    subprocess.run(['m68k-linux-gnu-ld','-T',str(folder/'link.ld'),*map(str,objects),'-o',str(folder/'probe.elf')],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    subprocess.run(['m68k-linux-gnu-objcopy','-O','binary',str(folder/'probe.elf'),str(folder/'probe.bin')],check=True)
    symbols={r.split()[2]:int(r.split()[0],16) for r in subprocess.check_output(['m68k-linux-gnu-nm',str(folder/'probe.elf')],text=True).splitlines() if len(r.split())==3}
    assembly=subprocess.check_output(['m68k-linux-gnu-objdump','-d',str(folder/'probe.elf')],text=True)
    owner=assembly.split('<callback_owned>:')[1].split('<start_plain>:')[0]
    assert '%a5@' in owner or '(%a5)' in owner, 'global callback must actually dereference through A5'
    blob=(folder/'probe.bin').read_bytes()
    assert len(blob)<0x10000
    prefix='local symbols={'+','.join(f'{k}={v}' for k,v in symbols.items() if k in ('compiler_s4','compiler_s8','compiler_s6','compiler_scalar_pointer','compiled_aggregate','start_plain','start_owned','owner_cookie','_GLOBAL_OFFSET_TABLE_','_OS3K_MarkupGetText','MarkupGetText'))+'}\n'
    prefix+=f'local imagebase={base}\nlocal blob={{'+','.join(map(str,blob))+'}\n'
    return prefix+script

if __name__ == '__main__':
    print(subprocess.check_output(['m68k-linux-gnu-gcc','--version'],text=True).splitlines()[0],flush=True)
    run('boundaries', 'PASS ABI boundaries complete', prepare, HERE/'boundaries.lua')
