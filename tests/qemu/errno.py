#!/usr/bin/env python3
"""Check uncached SDK errno lookup with mock ROM getter residue."""
from pathlib import Path
import argparse
import os
import subprocess
import tempfile

REPO=Path(__file__).resolve().parents[2]
FLAGS=['-m68000','-msoft-float','-mno-strict-align','-msep-data',
       '-fomit-frame-pointer','-fshort-enums','-fno-store-merging','-Os',
       '-fno-builtin','-ffunction-sections','-fdata-sections','-I'+str(REPO/'os3k')]
SOURCE='''#include "os3k.h"
extern int cell1,cell2;
extern void *selected;
extern const unsigned short getter1[],getter2[];
extern int *__errno(void);
int test(void) {
 selected=(void*)getter1;
 if(&errno!=&cell1 || __errno()!=&cell1)return 1;
 errno=7;
 if(cell1!=7 || cell2!=0x55667788)return 2;
 selected=(void*)getter2;
 if(&errno!=&cell2 || __errno()!=&cell2)return 3;
 errno=23;
 if(cell2!=23 || cell1!=7)return 4;
 selected=(void*)getter1;
 errno=-1;
 if(cell1!=-1 || cell2!=23)return 5;
 return 0;
}
'''
ASM='''.text
.globl _start,_OS3K_errno
_start:
 lea _GLOBAL_OFFSET_TABLE_(%pc),%a5
 jsr test
 move.l %d0,%d1
 moveq #1,%d0
 trap #0
_OS3K_errno:
 movea.l selected,%a0
 moveq #0,%d0
 rts
.section .mockrom,"ax"
.globl getter1,getter2
getter1: .word 0x2039; .long cell1; .word 0x4e75
getter2: .word 0x2039; .long cell2; .word 0x4e75
.section .cells,"aw"
.globl cell1,cell2,selected
cell1: .long 0x11223344
cell2: .long 0x55667788
selected: .long getter1
'''
LDS='''ENTRY(_start)
SECTIONS {
 . = 0x11000; .cells : { *(.cells) }
 . = 0x20000; .text : { *(.text .text.*) } .rodata : { *(.rodata .rodata.*) }
 . = 0x24000; .got : { _GLOBAL_OFFSET_TABLE_ = .; *(.got.plt) *(.got .got.*) }
 .data : { *(.data .data.*) } .bss : { *(.bss .bss.*) *(COMMON) }
 . = 0x400000; .mockrom : { *(.mockrom) }
 /DISCARD/ : { *(.os3k.*) *(.note*) *(.comment) }
}
'''


def run(args):
 p=subprocess.run(list(map(str,args)),capture_output=True,text=True)
 if p.returncode:raise RuntimeError(str(args)+'\n'+p.stderr)


def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--elf-prefix',default=os.environ.get('CROSS_COMPILE',str(REPO/'toolchain/build/install/bin/m68k-elf-')))
 a=ap.parse_args()
 with tempfile.TemporaryDirectory(prefix='os3k-errno-qemu-') as tmp:
  out=Path(tmp);(out/'test.c').write_text(SOURCE);(out/'start.s').write_text(ASM);(out/'test.lds').write_text(LDS)
  for name,prefix in [('linux','m68k-linux-gnu-'),('elf',a.elf_prefix)]:
   run([prefix+'gcc',*FLAGS,'-c',REPO/'os3k/os3k_errno.c','-o',out/'stdlib.o'])
   run([prefix+'gcc',*FLAGS,'-c',out/'test.c','-o',out/'test.o'])
   run([prefix+'as','-m68000',out/'start.s','-o',out/'start.o'])
   run([prefix+'ld','--gc-sections','-static','-T',out/'test.lds',out/'start.o',out/'test.o',out/'stdlib.o','-o',out/'test.elf'])
   p=subprocess.run(['qemu-m68k','-cpu','m68000',str(out/'test.elf')],cwd=out,capture_output=True,text=True,timeout=20)
   assert p.returncode==0, (name,p.returncode,p.stderr)
   print('PASS SDK errno '+name+': uncached lookup follows changed getter')


if __name__=='__main__':main()
