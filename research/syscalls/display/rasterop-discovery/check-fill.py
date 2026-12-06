#!/usr/bin/env python3
"""Measure solid-fill alternatives and verify geometry with exact host bitmaps.

The DrawBitmap mock follows the documented bit packing. This checks the helper,
not physical LCD behavior or a new inversion/capture implementation.
"""
from pathlib import Path
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[3]
PREFIX=str(REPO/'toolchain/build/install/bin/m68k-elf-')
SOURCE=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
static uint8_t pixels[264*65];
static unsigned calls;
void fill_rectangle_bitmap(uint16_t,uint16_t,uint16_t,uint16_t,bool);
void DrawBitmap(uint16_t x,uint16_t y,uint16_t w,uint16_t h,const uint8_t *bits) {
 assert(w && w<=FILL_STRIP_WIDTH && h && h<=8 && x+w<=264 && y+h<=65);
 ++calls;
 for(unsigned j=0;j<h;++j)for(unsigned i=0;i<w;++i)
  pixels[(y+j)*264+x+i]=!!(bits[(j/8)*w+i] & (1u<<(j%8)));
}
static void check(unsigned x,unsigned y,unsigned w,unsigned h,bool black) {
 for(unsigned i=0;i<264*65;++i)pixels[i]=(i*17+i/264*13)%3==0;
 calls=0;fill_rectangle_bitmap(x,y,w,h,black);
 assert(calls==((w+FILL_STRIP_WIDTH-1)/FILL_STRIP_WIDTH)*((h+7)/8));
 for(unsigned j=0;j<65;++j)for(unsigned i=0;i<264;++i) {
  unsigned n=j*264+i;
  bool expected=(i>=x&&i<x+w&&j>=y&&j<y+h)?black:(n*17+n/264*13)%3==0;
  assert(pixels[n]==expected);
 }
}
int main(void) {
 const unsigned xs[]={0,1,31,32,131,132,263},ys[]={0,1,7,8,63,64};
 const unsigned ws[]={0,1,31,32,33,132,264},hs[]={0,1,7,8,9,64,65};
 for(unsigned a=0;a<7;++a)for(unsigned b=0;b<6;++b)
 for(unsigned c=0;c<7;++c)for(unsigned d=0;d<7;++d)
 if(xs[a]+ws[c]<=264 && ys[b]+hs[d]<=65)
  for(unsigned color=0;color<2;++color)check(xs[a],ys[b],ws[c],hs[d],color);
 return 0;
}
'''


def run(args):return subprocess.check_output(list(map(str,args)),stderr=subprocess.STDOUT,text=True)


def main():
 with tempfile.TemporaryDirectory(prefix='raster-fill-')as tmp:
  out=Path(tmp);(out/'test.c').write_text(SOURCE)
  for stack in [False, True]:
   for width in [1,8,32,132,264]:
    measure(out,width,stack)


def measure(out,width,stack):
    flags=[f'-DFILL_STRIP_WIDTH={width}']+(['-DFILL_STACK'] if stack else [])
    run(['cc','-O2','-Wall','-Wextra','-Werror',*flags,HERE/'fill.c',out/'test.c','-o',out/'test'])
    run([out/'test'])
    run([PREFIX+'gcc','-Os','-mno-os3k-relax','-ffunction-sections','-fdata-sections',
         '-Wall','-Wextra','-Werror',*flags,'-fstack-usage','-c',HERE/'fill.c','-o',out/'fill.o'])
    sizes={line.split()[0]:int(line.split()[1])for line in run([PREFIX+'size','-A',out/'fill.o']).splitlines()
           if line.startswith(('.text','.rodata','.data','.bss'))}
    text=sum(n for s,n in sizes.items()if s.startswith('.text'))
    data=sum(n for s,n in sizes.items()if s.startswith('.rodata'))
    writable=sum(n for s,n in sizes.items()if s.startswith(('.data','.bss')))
    assert writable==0
    print(f'PASS {"stack" if stack else "constant"} strip {width}: {text} code + {data} constants = {text+data} ROM bytes; '
          f'0 data/BSS; {((264+width-1)//width)*8} calls for 264x64; '
          f'compiler stack bound: {(out/"fill.su").read_text().split(chr(9))[-2]} bytes')


if __name__=='__main__':main()
