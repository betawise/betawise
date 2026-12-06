#!/usr/bin/env python3
"""Exact rectangle tests and native size measurement; optional disposable MAME.

Host controller model tests protocol as well as pixels. --mame executes the
actual OS3K object on both pinned Neo ROMs and reads LCD save items, not ports.
"""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import random
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
WORKSPACE = REPO.parent
PREFIX = str(REPO/'toolchain/build/install/bin/m68k-elf-')

HOST = r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include "rectangle.h"
static uint8_t output[2392];
#if defined(RECT_CAPTURE) || defined(RECT_STIPPLE)
#define LAST_MODE 4
#define rectangle(x,y,w,h,mode) rectangle_pixels(x,y,w,h,mode,output+8)
#else
#define LAST_MODE 3
#endif
#ifdef RECT_INVERT_ONLY
#define FIRST_MODE 2
#define rectangle(x,y,w,h,mode) invert_rectangle(x,y,w,h)
#else
#define FIRST_MODE 0
#endif
struct controller { uint8_t ram[1188],page,col,saved,latch; unsigned pending,rmw; };
static struct controller lcd[2];
static unsigned accesses,writes;
void rect_command(uint16_t side,uint8_t v) {
 struct controller *c=&lcd[side]; ++accesses;
 if((v&0xf0)==0xb0) { c->page=v&15;c->pending=1; }
 else if((v&0xf0)==0x10) { assert(!c->rmw);c->col=(c->col&15)|((v&15)<<4);c->pending=1; }
 else if((v&0xf0)==0) { assert(!c->rmw);c->col=(c->col&240)|(v&15);c->pending=1; }
 else if(v==0xe0) { assert(!c->rmw);c->saved=c->col;c->rmw=1; }
 else if(v==0xee) { assert(c->rmw);c->col=c->saved;c->rmw=0;c->pending=1; }
 else assert(0);
}
uint8_t rect_read(uint16_t side) {
 struct controller *c=&lcd[side];uint8_t old=c->latch;++accesses;
 assert(c->page<9 && c->col<132);
 if(!c->pending && !c->rmw && c->col<131)++c->col;
 c->latch=c->ram[c->page*132+c->col];c->pending=0;return old;
}
void rect_write(uint16_t side,uint8_t v) {
 struct controller *c=&lcd[side];++accesses;++writes;
 assert(c->page<9 && c->col<132 && c->rmw && !c->pending);
 c->ram[c->page*132+c->col]=c->page==8?v&1:v;
 c->latch=v;c->pending=1;if(c->col<131)++c->col;
}
static uint8_t initial(unsigned side,unsigned index) {
 uint8_t v=(index*73+side*91+(index>>3)*17)^0xa6;
 return index>=1056?v&1:v;
}
static void check(unsigned x,unsigned y,unsigned w,unsigned h,unsigned mode) {
 for(unsigned s=0;s<2;++s) {
  memset(&lcd[s],0,sizeof lcd[s]);lcd[s].pending=1;
  for(unsigned i=0;i<1188;++i)lcd[s].ram[i]=initial(s,i);
 }
 memset(output,0xa7,sizeof output);accesses=writes=0;rectangle(x,y,w,h,mode);
 unsigned valid=x<=264 && y<=65 && w<=264-x && h<=65-y && mode<LAST_MODE;
 if(!valid || !w || !h)assert(!accesses);
#ifdef RECT_CAPTURE
 if(mode==3)assert(!writes);
#endif
 for(unsigned s=0;s<2;++s) {
  assert(!lcd[s].rmw);
  for(unsigned i=0;i<1188;++i) {
   uint8_t expected=initial(s,i);
   for(unsigned b=0;b<8;++b) {
    unsigned px=s*132+i%132,py=(i/132)*8+b;
    if(valid && py<65 && px>=x && px<x+w && py>=y && py<y+h) {
     if(mode==0)expected&=~(1u<<b);
     if(mode==1)expected|=1u<<b;
     if(mode==2)expected^=1u<<b;
#ifdef RECT_STIPPLE
     if(mode==3 && !((px-x+py-y)&1))expected&=~(1u<<b);
#endif
    }
   }
   assert(lcd[s].ram[i]==expected);
  }
 }
 for(unsigned i=0;i<sizeof output;++i) {
  uint8_t expected=0xa7;
#ifdef RECT_CAPTURE
  unsigned length=w*((h+7)/8);
  if(valid && mode==3 && i>=8 && i<8+length) {
   unsigned n=i-8,px=x+n%w,by=(n/w)*8;expected=0;
   for(unsigned bit=0;bit<8 && by+bit<h;++bit) {
    unsigned py=y+by+bit;
    if(initial(px/132,(py/8)*132+px%132)&(1u<<(py%8)))expected|=1u<<bit;
   }
  }
#endif
  assert(output[i]==expected);
 }
}
int main(void) {
 unsigned xs[]={0,1,131,132,263,264},ys[]={0,1,7,8,63,64,65};
 unsigned ws[]={0,1,2,132,264},hs[]={0,1,2,8,9,64,65};
 for(unsigned a=0;a<6;++a)for(unsigned b=0;b<7;++b)
 for(unsigned c=0;c<5;++c)for(unsigned d=0;d<7;++d)
 for(unsigned mode=FIRST_MODE;mode<LAST_MODE;++mode)
 if(xs[a]+ws[c]<=264 && ys[b]+hs[d]<=65)check(xs[a],ys[b],ws[c],hs[d],mode);
 uint32_t seed=12345;
 for(unsigned i=0;i<1000;++i) {
  seed=seed*1664525+1013904223;unsigned x=seed%264;
  seed=seed*1664525+1013904223;unsigned y=seed%65;
  seed=seed*1664525+1013904223;unsigned w=seed%(265-x);
  seed=seed*1664525+1013904223;unsigned h=seed%(66-y);
  for(unsigned mode=FIRST_MODE;mode<LAST_MODE;++mode)check(x,y,w,h,mode);
 }
#if RECT_CHECK_BOUNDS
 check(265,0,0,0,0);check(0,66,0,0,0);check(263,0,2,1,0);
 check(0,64,1,2,0);check(0,0,65535,1,0);check(0,0,1,65535,0);
 #ifndef RECT_INVERT_ONLY
 check(0,0,1,1,LAST_MODE);
 #ifdef RECT_CAPTURE
 accesses=0;rectangle_pixels(0,0,1,1,3,0);assert(!accesses);
 #endif
 #endif
#endif
 return 0;
}
'''


def run(args, **kwargs):
 p=subprocess.run(list(map(str,args)),capture_output=True,text=True,**kwargs)
 if p.returncode:raise RuntimeError(f'{args[0]} failed {p.returncode}\n{p.stdout}\n{p.stderr}')
 return p.stdout


def cases(modes=3):
 result=[(0,0,264,64),(0,0,264,65),(131,7,2,2),(132,1,132,62),
         (263,64,1,1),(0,0,0,64),(0,0,264,0)]
 for y in range(8):
  for h in [1,7,8,9]:result.append((130,y,5,h))
 rng=random.Random(12345)
 for _ in range(20):
  x=rng.randrange(264);y=rng.randrange(65)
  result.append((x,y,rng.randrange(265-x),rng.randrange(66-y)))
 return [(x,y,w,h,mode) for x,y,w,h in result for mode in range(modes)]


def verify_roms():
 profiles=json.loads((REPO/'research/abi-audit/rom-inventory.json').read_text())
 for r in profiles:
  raw=(WORKSPACE/r['path']).read_bytes()
  assert hashlib.sha256(raw).hexdigest()==r['sha256']
  if r['name'].startswith('neo'):
   offset=r['targets'][18]-r['base']+0x3e
   roll=0x436b if r['name']=='neo_3_01' else 0x48c1
   assert raw[offset:offset+10]==bytes.fromhex('42401039')+roll.to_bytes(4,'big')+bytes.fromhex('dc40')
 return profiles


def live(out,objects):
 # Share the discovery runner's disposable hash-pinned ROM staging.
 spec=importlib.util.spec_from_file_location('discovery',HERE/'check.py')
 discovery=importlib.util.module_from_spec(spec);spec.loader.exec_module(discovery)
 profiles=verify_roms()
 for name,obj in objects.items():
  invert_only=name.startswith("invert-")
  extra=name.startswith(("capture-","stipple-"))
  fixtures=[case for case in cases(4 if extra else 3) if not invert_only or case[4]==2]
  folder=out/name;folder.mkdir()
  def probe(blob,vector,label):return lua_probe(blob,vector,fixtures,name)
  discovery.mame(folder,obj,[r for r in profiles if r['name'].startswith('neo')],probe_script=probe,entry='rectangle_pixels' if extra else 'invert_rectangle' if invert_only else 'rectangle')
  print(f'PASS {name}: {len(fixtures)} exact live LCD cases per Neo ROM',flush=True)


def lua_probe(blob,vector,fixtures,name,label=None,firmware=False):
 # RAM expected bytes independently computed per pixel by Python.
 data=[]
 initial=[bytes(((i*73+s*91+(i>>3)*17)^0xa6)&(1 if i>=1056 else 255) for i in range(1188)) for s in range(2)]
 for x,y,w,h,mode in fixtures:
  expected=[bytearray(v) for v in initial]
  for yy in range(y,y+h):
   for xx in range(x,x+w):
    side=xx//132;index=(yy//8)*132+xx%132;mask=1<<(yy%8)
    if mode==0:expected[side][index]&=255^mask
    elif mode==1:expected[side][index]|=mask
    elif mode==2:expected[side][index]^=mask
    elif name.startswith('stipple-') and not ((xx-x+yy-y)&1):expected[side][index]&=255^mask
  captured=bytearray(b'\xa7'*2392)
  if name.startswith('capture-') and mode==3:
   for band in range((h+7)//8):
    for col in range(w):
     value=0;xx=x+col
     for bit in range(min(8,h-band*8)):
      yy=y+band*8+bit
      if initial[xx//132][(yy//8)*132+xx%132] & (1<<(yy%8)):value|=1<<bit
     captured[8+band*w+col]=value
  arguments=(x,y,w,h,0x34008,[5,6,2,1][mode]) if firmware else (x,y,w,h,mode)
  data.append('{capture="'+captured.hex()+'",args={'+','.join(map(str,arguments))+'},expected={'+','.join('"'+v.hex()+'"' for v in expected)+'}}')
 label=label or ('neo_3_01' if vector==0x5d5320 else 'neo_3_15')
 pointer_argument='' if firmware else 'm:write_u32(0x38018,0x34008)'
 return f'''
local cpu=manager.machine.devices[':maincpu'];local m=cpu.spaces.program
local lcd=dofile('{REPO}/tests/mame/asneo/NeoLCD.lua')
local blob={{{','.join(map(str,blob))}}}
local fixtures={{{','.join(data)}}}
local initial={{{','.join('"'+v.hex()+'"' for v in initial)}}}
local frame,stable,last,phase,index=0,0,nil,0,1
local table,oldmode
local function bytes(hex)return(hex:gsub('..',function(v)return string.char(tonumber(v,16))end))end
for s=1,2 do initial[s]=bytes(initial[s])end
local function start()
 -- Original boot has initialized the hardware. Own the LCD with interrupts
 -- masked and the cursor hidden through the ROM API before fixture drawing.
 for s=0,1 do
  local port=s==0 and 0x1008000 or 0x1000000
  for page=0,8 do
   m:write_u8(port,0xb0+page);m:write_u8(port,0x10);m:write_u8(port,0)
   for col=0,131 do m:write_u8(port+1,initial[s+1]:byte(page*132+col+1))end
  end
  m:write_u8(port,0x40+((index%2)*23)) -- Nonzero roll must not affect RAM geometry.
 end
 m:write_u32(0x38000,0x37f00)
 for i,v in ipairs(fixtures[index].args)do m:write_u32(0x38000+i*4,v)end
 {pointer_argument}
 for i=0,2391 do m:write_u8(0x34000+i,0xa7)end
 cpu.state.SP.value=0x38000;cpu.state.PC.value=0x30000;phase=2;stable=0;last=nil
end
emu.register_frame_done(function()
 local ok,err=pcall(function()
  frame=frame+1;assert(frame<3600,'deadline')
  if phase==0 then
   local v=m:read_u32(0x28);stable=v==last and stable+1 or 1;last=v
   if v~={vector} or stable<3 then return end
   for i,b in ipairs(blob)do m:write_u8(0x30000+i-1,b)end
   m:write_u16(0x37f00,0x60fe)
   -- Hide cursor through SetCursorMode, observe return; no pixel erasure.
   local handler=m:read_u32(0x28);table=m:read_u32(handler+14)
   m:write_u32(0x38000,0x37f00);m:write_u32(0x38004,0x37e00)
   cpu.state.SR.value=0x2700;cpu.state.SP.value=0x38000;cpu.state.PC.value=m:read_u32(table+28)
   phase=3;stable=0;last=nil;return
  end
  local pc=cpu.state.PC.value;if pc~=0x37f00 and pc~=0x37f02 then return end
  local sample=lcd.refresh();stable=sample==last and stable+1 or 1;last=sample
  if stable<3 then return end
  if phase==3 then
   oldmode=m:read_u8(0x37e00)
   m:write_u32(0x38000,0x37f00);m:write_u32(0x38004,0x0c)
   cpu.state.SP.value=0x38000;cpu.state.PC.value=m:read_u32(table+24)
   phase=1;stable=0;last=nil;return
  end
  if phase==1 then start();return end
  if phase==4 then
   print('PASS live rectangle {label}')
   print('PASS rectangle {name} {label} '..#fixtures..' cases, three identical samples')
   manager.machine:exit();return
  end
  for s=1,2 do assert(lcd.cache[s].ram==bytes(fixtures[index].expected[s]),'RAM mismatch case '..index..' side '..s)end
  local captured=bytes(fixtures[index].capture)
  for i=1,#captured do assert(m:read_u8(0x34000+i-1)==captured:byte(i),'capture/canary mismatch '..index..' byte '..i)end
  index=index+1
  if index>#fixtures then
   m:write_u32(0x38000,0x37f00);m:write_u32(0x38004,oldmode)
   cpu.state.SP.value=0x38000;cpu.state.PC.value=m:read_u32(table+24)
   phase=4;stable=0;last=nil;return
  end
  start()
 end)
 if not ok then print('FAIL '..tostring(err));manager.machine:exit()end
end)
'''


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--mame',action='store_true');parser.add_argument('--invert-only',action='store_true');parser.add_argument('--extra-only',action='store_true');args=parser.parse_args()
 verify_roms()
 with tempfile.TemporaryDirectory(prefix='neo-rect-')as tmp:
  out=Path(tmp);(out/'host.c').write_text(HOST);objects={}
  variants=['invert'] if args.invert_only else ['capture','stipple'] if args.extra_only else ['base','invert','capture','stipple']
  for variant in variants:
   invert_only=variant=='invert'
   for checked in [False,True]:
    name=('' if variant=='base' else variant+'-')+('checked' if checked else 'unchecked')
    flags=[f'-DRECT_CHECK_BOUNDS={int(checked)}']+([] if variant=='base' else ['-DRECT_'+('INVERT_ONLY' if invert_only else variant.upper())])
    run(['cc','-O2','-Wall','-Wextra','-Werror','-DRECT_TEST',*flags,'-I',HERE,HERE/'rectangle.c',out/'host.c','-o',out/'host'])
    run([out/'host']);obj=out/(name+'.o')
    run([PREFIX+'gcc','-Os','-mno-os3k-relax','-ffunction-sections','-fdata-sections','-fstack-usage',
         '-Wall','-Wextra','-Werror',*flags,'-c',HERE/'rectangle.c','-o',obj])
    assert not run([PREFIX+'nm','-u',obj]).strip(), 'unmeasured helper dependency'
    sections={a[0]:int(a[1]) for line in run([PREFIX+'size','-A',obj]).splitlines() if (a:=line.split()) and a[0].startswith(('.text','.rodata','.data','.bss'))}
    assert sum(n for s,n in sections.items() if s.startswith(('.data','.bss')))==0
    size=sum(sections.values());objects[name]=obj
    print(f'PASS {name}: host pixels/protocol; {size} native ROM bytes; zero data/BSS; '+(out/(name+'.su')).read_text().strip(),flush=True)
  if args.mame:live(out,objects)

if __name__=='__main__':main()
