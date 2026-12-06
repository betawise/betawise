#!/usr/bin/env python3
"""Run actual native cursor discovery on seven pinned images, plus negatives.

--mame also tests live vectors and native SetCursor RAM geometry in disposable
state. --sdk tests the production lookup. No saved sessions are modified.
"""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import struct
import tempfile

HERE=Path(__file__).resolve().parent
WORKSPACE=HERE.parents[4]
PREFIX=str(WORKSPACE/'betawise/toolchain/build/install/bin/m68k-elf-')
EXPECTED={'as3000':0,'neo_3_01':0x5712,'neo_3_2':0x5712,
          'neo_3_4':0x5726,'neo_3_7':0x5726,'neo_3_8_sc':0x579c,'neo_3_15':0x5c68}

def module(name,file):
 spec=importlib.util.spec_from_file_location(name,HERE/file);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def records():
 rs=json.loads((HERE/'intermediate-roms.json').read_text())+json.loads((WORKSPACE/'betawise/research/abi-audit/rom-inventory.json').read_text())
 for r in rs:
  b=(WORKSPACE/r['path']).read_bytes();assert hashlib.sha256(b).hexdigest()==r['sha256']
  if 'handler'not in r:
   import re
   m,=list(re.finditer(rb'\x20\x6f\x00\x02\x30\x10\x02\x80\x00\x00[\x03\x07]\xfc\x41\xf9(.{4})\xd1\xc0\x5c\x8f\x20\x50\x4e\xd0',b,re.S))
   r['handler']=r['base']+m.start();r['table']=int.from_bytes(m[1],'big');r['raster_export']=r['targets'][19]
  r['set_cursor']=struct.unpack_from('>I',b,r['table']-r['base']+4)[0]
 return rs

def qemu(out,r,obj,run):
 expected=EXPECTED[r['name']]
 (out/'image.s').write_text(f'.text\n.global _start\n_start:\n jsr test_main\n move.l %d0,%d1\n moveq #1,%d0\n trap #0\n.section .rom,"aw"\n.incbin "{WORKSPACE/r["path"]}"\n.section .note.GNU-stack,"",@progbits\n')
 run(['m68k-linux-gnu-as','-m68000',out/'image.s','-o',out/'image.o'])
 (out/'test.c').write_text(r'''
#include <stdint.h>
uintptr_t cursor_from_handler(const uint16_t *);
uintptr_t cursor_from_set_cursor(const uint16_t *);
int test_main(void) {
 uint16_t *handler=(uint16_t *)HANDLER,*fn=(uint16_t *)ENTRY;
 if(cursor_from_handler(handler)!=EXPECTED) return 1;
 if(cursor_from_set_cursor(fn)!=EXPECTED) return 2;
 if(cursor_from_handler(0)||cursor_from_set_cursor(0))return 3;
 if(cursor_from_handler((void *)1)||cursor_from_set_cursor((void *)0x800000))return 4;
#if EXPECTED
 uint16_t word; uint32_t value,x,y;
 uint32_t *table=(uint32_t *)TABLE;
 value=table[1];table[1]=0;if(cursor_from_handler(handler))return 5;table[1]=value;
 word=handler[6];handler[6]^=1;if(cursor_from_handler(handler))return 6;handler[6]=word;
 static const unsigned checks[]={0,1,2,5,7,9,34,46};
 for(unsigned i=0;i<sizeof checks/sizeof checks[0];++i) {
  unsigned at=checks[i];word=fn[at];fn[at]^=1;
  if(cursor_from_set_cursor(fn))return 7;fn[at]=word;
 }
 value=*(uint32_t *)(fn+3);x=*(uint32_t *)(fn+35);y=*(uint32_t *)(fn+47);
 *(uint32_t *)(fn+3)=0;if(cursor_from_set_cursor(fn))return 8;
 *(uint32_t *)(fn+3)=0x80000;if(cursor_from_set_cursor(fn))return 9;
 *(uint32_t *)(fn+3)=value|1;if(cursor_from_set_cursor(fn))return 10;
 *(uint32_t *)(fn+3)=value;
 *(uint32_t *)(fn+35)=x+2;if(cursor_from_set_cursor(fn))return 11;
 *(uint32_t *)(fn+35)=x;
 *(uint32_t *)(fn+47)=y+2;if(cursor_from_set_cursor(fn))return 12;
 *(uint32_t *)(fn+47)=y;
 /* A plausible unseen RAM address is derived, not checked against a table. */
 *(uint32_t *)(fn+3)=0x1234;*(uint32_t *)(fn+35)=0x123e;*(uint32_t *)(fn+47)=0x1240;
 if(cursor_from_handler(handler)!=0x1234)return 13;
 *(uint32_t *)(fn+3)=value;*(uint32_t *)(fn+35)=x;*(uint32_t *)(fn+47)=y;
#endif
 return 0;
}
''')
 run(['m68k-linux-gnu-gcc','-Os','-m68000','-ffreestanding','-fno-builtin','-fno-pic','-fno-pie',
      f'-DHANDLER={r["handler"]}',f'-DENTRY={r["set_cursor"]}',f'-DTABLE={r["table"]}',f'-DEXPECTED={expected}',
      '-c',out/'test.c','-o',out/'test.o'])
 (out/'link.ld').write_text(f'ENTRY(_start)\nSECTIONS {{ . = 0x10000; .text : {{ *(.text*) }} .data : {{ *(.data*) }} .bss : {{ *(.bss*) }} .rom {r["base"]:#x} : {{ *(.rom) }} }}\n')
 run(['m68k-linux-gnu-ld','-T',out/'link.ld',out/'image.o',out/'test.o',obj,'-o',out/'test.elf'])
 run(['qemu-m68k',out/'test.elf'])
 print(f"PASS QEMU {r['name']}: cursor {expected:#x}, actual native object and negative fixtures",flush=True)

def lua_probe(blob,handler,name):
 return f'''
local cpu=manager.machine.devices[':maincpu'];local m=cpu.spaces.program
local neo={'false' if name=='as3000' else 'true'}
local lcd=neo and dofile('{WORKSPACE}/betawise/tests/mame/asneo/NeoLCD.lua')
local frame,stable,last,phase=0,0,nil,0
local code,stop,stack=0x30000,0x37f00,0x38000
local found,oldmode
local table=m:read_u32({handler}+14)
local blob={{{','.join(map(str,blob))}}}
local function call(target,args)
 m:write_u32(stack,stop);for i,v in ipairs(args)do m:write_u32(stack+i*4,v)end
 cpu.state.SR.value=0x2700;cpu.state.SP.value=stack;cpu.state.PC.value=target
 stable=0;last=nil
end
emu.register_frame_done(function()
 local ok,err=pcall(function()
  frame=frame+1;assert(frame<1800,'deadline')
  if phase==0 then
   local ready=m:read_u32(0x28)=={handler}
   if neo then ready=ready and m:read_u32({EXPECTED[name]})>=0x400000 and m:read_u32({EXPECTED[name]})<0x800000 end
   stable=ready and stable+1 or 0;if stable<3 then return end
   for i,b in ipairs(blob)do m:write_u8(code+i-1,b)end;m:write_u16(stop,0x60fe)
   call(code,{{{handler}}});phase=1;return
  end
  local pc=cpu.state.PC.value;if pc~=stop and pc~=stop+2 then return end
  assert(cpu.state.SP.value==stack+4,'wrong stack')
  -- Sample LCD only after native SetCursor has returned in hide mode.
  local sample=(neo and phase==3) and lcd.refresh() or tostring(cpu.state.D0.value)
  stable=sample==last and stable+1 or 1;last=sample;if stable<3 then return end
  if phase==1 then
   found=cpu.state.D0.value;assert(found=={EXPECTED[name]},'wrong cursor')
   if not neo then print('PASS live cursor {name}');manager.machine:exit();return end
   call(m:read_u32(table+28),{{0x37e00}});phase=2
  elseif phase==2 then
   oldmode=m:read_u8(0x37e00)
   call(m:read_u32(table+4),{{2,3,12}});phase=3
  elseif phase==3 then
   local entry=m:read_u32(table+4);assert(m:read_u16(entry+24)==0x26bc,'unknown system font load')
   local font=m:read_u32(entry+26);local height=m:read_u8(font);local width=m:read_u8(font+1)
   assert(m:read_u16(found+10)==m:read_u16(found+8)+2*width,'x field')
   assert(m:read_u16(found+12)==m:read_u16(found+6)+height,'y field')
   call(m:read_u32(table+24),{{oldmode}});phase=4
  else
   print('PASS live cursor {name}');manager.machine:exit()
  end
 end)
 if not ok then print('FAIL cursor {name} '..tostring(err));manager.machine:exit()end
end)
'''

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--mame',action='store_true');parser.add_argument('--small',action='store_true');parser.add_argument('--sdk',action='store_true');args=parser.parse_args()
 discovery=module('discovery','check.py');run=discovery.run;rs=records()
 with tempfile.TemporaryDirectory(prefix='neo-cursor-resolver-')as tmp:
  out=Path(tmp);obj=out/'cursor.o'
  run([PREFIX+'gcc','-Os','-mno-os3k-relax','-ffunction-sections','-fdata-sections','-Wall','-Wextra','-Werror','-c',HERE/'cursor-resolver.c','-o',obj])
  assert not run([PREFIX+'nm','-u',obj]).strip()
  for entry in ['cursor_from_set_cursor','cursor_from_handler']:
   run(['m68k-linux-gnu-ld','--gc-sections','-Ttext=0x30000','-e',entry,obj,'-o',out/'size.elf'])
   sections={a[0]:int(a[1])for l in run([PREFIX+'size','-A',out/'size.elf']).splitlines()if(a:=l.split())and a[0].startswith(('.text','.rodata','.data','.bss'))}
   assert not sum(v for k,v in sections.items()if k.startswith(('.data','.bss')))
   print(f'{entry}: {sum(sections.values())} ROM bytes; zero data/BSS',flush=True)
  for r in rs:qemu(out,r,obj,run)
  if args.sdk:
   source=WORKSPACE/'betawise/os3k/syscall.c'
   run([PREFIX+'gcc','-Os','-mno-os3k-relax','-c',source,'-o',out/'sdk.o'])
   entry='_OS3K_GetBitmapCursorAddress'
   run(['m68k-linux-gnu-ld','--gc-sections','-r','-e',entry,out/'sdk.o','-o',out/'sdk-cursor.o'])
   run(['m68k-linux-gnu-objcopy','-O','binary',out/'sdk-cursor.o',out/'sdk.bin'])
   assert (out/'sdk.bin').read_bytes()==bytes.fromhex('207800282068000e20680004202800064e75')
   folder=out/'sdk-live';folder.mkdir()
   discovery.mame(folder,out/'sdk-cursor.o',[r for r in rs if r['name']!='as3000'],probe_script=lua_probe,entry=entry,probe_kind='cursor')
   print('PASS SDK: 18 exact instruction bytes, six live Neo versions',flush=True)
  if args.small:
   small=out/'small.o'
   run(['m68k-linux-gnu-as','-m68000',HERE/'cursor-small.S','-o',small])
   print(run(['m68k-linux-gnu-size','-A',small]),flush=True)
   # Reuse the full live geometry test with each no-argument vector entry.
   # These variants require Neo dispatch; the checked one rejects AS3000.
   run(['m68k-linux-gnu-ld','--gc-sections','-r','-e','cursor_small_live',small,'-o',out/'tiny.o'])
   folder=out/'small-live';folder.mkdir()
   discovery.mame(folder,out/'tiny.o',[r for r in rs if r['name']!='as3000'],probe_script=lua_probe,entry='cursor_small_live',probe_kind='cursor')
   # Generic runner enters at 30000; discard unused entry sections.
   run(['m68k-linux-gnu-ld','--gc-sections','-r','-e','cursor_small_checked_live',small,'-o',out/'checked.o'])
   folder=out/'checked-live';folder.mkdir()
   discovery.mame(folder,out/'checked.o',rs,probe_script=lua_probe,entry='cursor_small_checked_live',probe_kind='cursor')
  if args.mame:
   # Entry stub comes first, so the generic runner can enter at 30000.
   (out/'entry.s').write_text('.text\n.global probe_cursor\nprobe_cursor:\n jmp cursor_from_handler\n')
   run(['m68k-linux-gnu-as','-m68000',out/'entry.s','-o',out/'entry.o'])
   run(['m68k-linux-gnu-ld','-r',out/'entry.o',obj,'-o',out/'probe.o'])
   folder=out/'live';folder.mkdir()
   discovery.mame(folder,out/'probe.o',rs,probe_script=lua_probe,entry='probe_cursor',probe_kind='cursor')

if __name__=='__main__':main()
