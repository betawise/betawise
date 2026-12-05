#!/usr/bin/env python3
"""Compare original native text fixture with a relocatable A-line observer.

Disposable RAM/files only. No LCD claims: all oracles are registers/raw buffers.
The fixture has firmware-specific SETUP addresses; the observer has none except
architectural vector 10 and stable public syscall opcodes.
"""
from pathlib import Path
import argparse,subprocess,sys,os,json,hashlib
here=Path(__file__).resolve().parent;repo=here.parents[2];root=repo.parent
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--persistent',action='store_true');p.add_argument('--rom',choices=['all','as3000','neo_3_15'],default='all');a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False,parents=True)
text=repo/'research/syscalls/text'
flags=['-m68000','-msoft-float','-msep-data','-fomit-frame-pointer','-fshort-enums','-fno-store-merging','-Os','-fno-builtin','-ffunction-sections','-fdata-sections',f'-I{repo/"os3k"}']
def run(args,**kw):subprocess.run(list(map(str,args)),check=True,**kw)
run(['m68k-linux-gnu-as','-m68000',here/('persistent.S' if a.persistent else 'observer.S'),'-o',out/'observer.o']);run(['m68k-linux-gnu-ld','-Ttext=0','-e','observer',out/'observer.o','-o',out/'observer.elf']);run(['m68k-linux-gnu-objcopy','-O','binary',out/'observer.elf',out/'observer.bin'])
obs=(out/'observer.bin').read_bytes();syms={z.split()[2]:int(z.split()[0],16)for z in subprocess.check_output(['m68k-linux-gnu-nm',out/'observer.elf'],text=True).splitlines()if len(z.split())==3}
run(['m68k-linux-gnu-gcc',*flags,'-c',repo/'os3k/syscall.c','-o',out/'stubs.o']);run(['m68k-linux-gnu-gcc',*flags,'-c',repo/'os3k/os3k_abi_bridge.c','-o',out/'bridge.o'])
roms=out/'roms/asneo';roms.mkdir(parents=True)
for name in ['os3kneorom.os3kos','smallos3kneorom.os3kos']:(roms/name).symlink_to(root/'Ghidra/Alphasmart Neo/SmartApplets'/name)
summary=[]
for r in json.loads((repo/'research/abi-audit/rom-inventory.json').read_text()):
 assert hashlib.sha256((root/r['path']).read_bytes()).hexdigest()==r['sha256']
 if r['name']=='neo_3_01' or a.rom!='all' and r['name']!=a.rom:continue
 neo=r['name']=='neo_3_15';parent=out/r['name'];parent.mkdir();code=0x70400 if neo else 0x36400;data=0x74000 if neo else 0x38000;observer=(0x50000 if neo else 0x28000) if a.persistent else (0x6e000 if neo else 0x34000);state=observer+syms['observer_state']
 run(['m68k-linux-gnu-gcc',*flags,*(['-DPROBE_NEO']if neo else []),f'-DPROBE_DATA={data}','-c',text/'typed-probe.c','-o',parent/'typed.o'])
 (parent/'link.ld').write_text(f'SECTIONS {{ . = {code}; .text : {{ *(.text*) *(.rodata*) }} . = ALIGN(4); .got : {{ _GLOBAL_OFFSET_TABLE_ = .; *(.got*) }} .data : {{ *(.data*) }} .bss : {{ *(.bss*) }} }}')
 run(['m68k-linux-gnu-ld','--gc-sections','-e','typed_probe','-u','typed_form_probe','-T',parent/'link.ld',parent/'typed.o',out/'stubs.o',out/'bridge.o','-o',parent/'typed.elf']);run(['m68k-linux-gnu-objcopy','-O','binary',parent/'typed.elf',parent/'typed.bin'])
 blob=(parent/'typed.bin').read_bytes();assert len(blob)<0x1c00
 symbols={z.split()[2]:int(z.split()[0],16)for z in subprocess.check_output(['m68k-linux-gnu-nm',parent/'typed.elf'],text=True).splitlines()if len(z.split())==3}
 for hooked in [False,True]:
  folder=parent/('hooked'if hooked else'baseline');folder.mkdir()
  script=(text/'probe.lua.in').read_text().replace('@NEO@',str(neo).lower()).replace('@TYPED_BYTES@',','.join(map(str,blob))).replace('@TYPED_CODE@',str(code))
  for key,value in symbols.items():script=script.replace('@'+key+'@',str(value))
  assert '@'not in script
  # Native typing and bound-buffer writes must not be mistaken for scanner calls.
  append=r"""
local bound_pointer
local raw_store=OBSERVER_ADDRESS+0x400
add(113,{1,0,0,0,0},function()file('abc');state()end,function()
 bound_pointer=cpu.state.D0.value;eq(bound_pointer,buffer)
end)
add(10000+raw_store,{},function()
 m:write_u16(raw_store,0x13fc);m:write_u16(raw_store+2,0x005a)
 m:write_u32(raw_store+4,bound_pointer+1);m:write_u16(raw_store+8,0x4e75)
end,function()assert(bytes(bound_pointer,3)=='aZc','direct buffer write failed')end)
add(179,{cursor,3,data+0x800,0,1,0,0,0,0,0},function()
 fill(cursor,44);m:write_u32(cursor,editor)
 if neo then m:write_u32(cursor+16,m:read_u32(0x5c68))end
end,function()eq(cpu.state.D0.value,3);assert(bytes(data+0x800,3)=='aZc')end)
""".replace('OBSERVER_ADDRESS',str(observer))
  script=script.replace('local frame,index,phase,failed=',append+'\nlocal frame,index,phase,failed=')
  prefix=f'''local observer_address,observer_data={observer},{state}
local observer_blob={{{','.join(map(str,obs))}}}
local hooked={str(hooked).lower()}
local old_vector,entries_before
local typed_seen,raw_seen,bound_seen=false,false,false
local evidence=assert(io.open({json.dumps(str(folder/'states.jsonl'))},'w'))
local function observe_install(m)
 old_vector=m:read_u32(0x28)
 if hooked then
  for i,v in ipairs(observer_blob)do m:write_u8(observer_address+i-1,v)end
  m:write_u32(observer_data,old_vector);m:write_u32(observer_data+28,1)
  m:write_u32(0x28,observer_address)
 end
end
local function observe_case(cpu,m,index,p)
 if hooked then
  local delta=m:read_u32(observer_data+4)-entries_before
  if p[1]==176 and p[2][2]==0x20 then
   assert(delta==0,'ordinary native typing unexpectedly entered scanner syscalls');typed_seen=true
   print('PASS COVERAGE native typing bypasses scanner syscalls')
  elseif p[1]==10000+observer_address+0x400 then
   assert(delta==0,'raw guest store unexpectedly entered scanner syscalls');raw_seen=true
   print('PASS COVERAGE bound-buffer guest store bypasses scanner syscalls')
  elseif p[1]==113 then
   assert(delta==0,'binding unexpectedly entered scanner syscalls');bound_seen=true
  end
 end
 local row={{case=index,registers={{}},raw={{}}}}
 for _,reg in ipairs({{'D0','D1','D2','D3','D4','D5','D6','D7','A0','A1','A2','A3','A4','A5','A6','SP','SR'}})do row.registers[reg]=cpu.state[reg].value end
 for _,span in ipairs({{{{{data},0xc00}},{{{0x1509c if neo else 0x4558},0x20200}}}})do
  local bytes={{}};for i=0,span[2]-1 do bytes[#bytes+1]=string.format('%02x',m:read_u8(span[1]+i))end;row.raw[#row.raw+1]=table.concat(bytes)
 end
 evidence:write('{{"case":'..index..',"registers":{{');local sep=''
 for _,reg in ipairs({{'D0','D1','D2','D3','D4','D5','D6','D7','A0','A1','A2','A3','A4','A5','A6','SP','SR'}})do evidence:write(sep..'"'..reg..'":'..row.registers[reg]);sep=','end
 evidence:write('}},"raw":["'..row.raw[1]..'","'..row.raw[2]..'"]}}\\n');evidence:flush()
end
local function observe_finish(m)
 if hooked then
  assert(typed_seen and raw_seen and bound_seen,'missing mutation coverage cases')
  assert(m:read_u32(observer_data+4)>0 and m:read_u32(observer_data+4)==m:read_u32(observer_data+8),'unbalanced entry/return')
  assert(m:read_u32(observer_data+12)==0,'observer still active')
  assert(m:read_u32(observer_data+24)>0 and m:read_u32(observer_data+24)<=m:read_u32(observer_data+4),'nested suppression missing')
  print('HOOK COUNTS',m:read_u32(observer_data+4),m:read_u32(observer_data+8),m:read_u32(observer_data+24))
  assert(m:read_u32(0x28)==observer_address);m:write_u32(0x28,old_vector)
 end
 assert(m:read_u32(0x28)==old_vector);evidence:close();print('PASS observer restored vector')
end
'''
  script=script.replace("index=index+1;if index>#cases then", "if index==0 then observe_install(m)end;index=index+1;if index>#cases then observe_finish(m);")
  script=script.replace("p[4]();print('PASS slot '", "p[4]();observe_case(cpu,m,index,p);print('PASS slot '")
  script=script.replace('local p=cases[index];if p[3]then', 'entries_before=hooked and m:read_u32(observer_data+4)or 0;local p=cases[index];if p[3]then')
  if a.persistent:
   prefix=prefix.replace('m:write_u32(observer_data+28,1)','m:write_u32(observer_data+16,1)')
   prefix='local nested_seen=false\n'+prefix
   begin=prefix.index(' if hooked then\n  local delta=')
   end=prefix.index(' local row=',begin)
   prefix=prefix[:begin]+""" if hooked then
  assert(m:read_u32(observer_data+4)==0,'persistent unbalanced depth')
  assert(m:read_u32(observer_data+12)==0,'persistent trace overflow')
  local n=m:read_u32(observer_data+8)
  if p[1]==176 then assert(n>=2,'widget call missed');typed_seen=true end
  if p[1]==10000+observer_address+0x400 then assert(n==0,'raw store observed');raw_seen=true end
  if p[1]==113 then assert(n==0,'bind observed');bound_seen=true end
  for j=0,n-1 do
   local e=observer_data+288+j*32
   if m:read_u32(e+8)>0 then nested_seen=true end
   print('PERSISTENT EVENT',index,m:read_u32(e),m:read_u32(e+4),m:read_u32(e+8))
  end
  m:write_u32(observer_data+8,0)
 end
"""+prefix[end:]
   begin=prefix.index('  assert(m:read_u32(observer_data+4)>0')
   end=prefix.index('  assert(m:read_u32(0x28)',begin)
   prefix=prefix[:begin]+"  assert(nested_seen,'nested persistent calls not exercised');assert(m:read_u32(observer_data+4)==0 and m:read_u32(observer_data+12)==0,'persistent state invalid')\n"+prefix[end:]
   # Observer trace occupies the old raw-store scratch; place fixture elsewhere.
   script=script.replace(str(observer)+'+0x400',str(observer)+'+0x5000')
   prefix=prefix.replace('observer_address+0x400','observer_address+0x5000')
  lua=folder/'probe.lua';lua.write_text(prefix+script)
  with (folder/'mame.log').open('w')as log:run([root/'mame'/('neodiag'if neo else'mame'),'asneo'if neo else'asma3k','-rompath',out/'roms'if neo else root/'mame/roms','-nvram_directory',folder/'nvram','-cfg_directory',folder/'cfg','-video','none','-sound','none','-nothrottle','-seconds_to_run','40','-autoboot_delay','0','-autoboot_script',lua],cwd=out,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},stdout=log,stderr=subprocess.STDOUT,timeout=120)
  log=(folder/'mame.log').read_text();assert 'PASS text probe' in log and 'FAIL text'not in log and 'LUA ERROR'not in log and 'PASS observer restored vector'in log,log[-2200:]
 baseline=[json.loads(x)for x in(parent/'baseline/states.jsonl').read_text().splitlines()];hooked=[json.loads(x)for x in(parent/'hooked/states.jsonl').read_text().splitlines()];assert baseline==hooked,r['name']+' hooked state differs'
 summary.append(dict(rom=r['name'],cases=len(baseline),persistent=a.persistent,equal_registers_and_raw_buffers=True));print('PASS transparent scanner observer',summary[-1],flush=True)
(out/'acceptance.json').write_text(json.dumps(summary,indent=2)+'\n')
