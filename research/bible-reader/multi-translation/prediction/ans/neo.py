#!/usr/bin/env python3
"""Original-firmware Neo/MAME timing with disposable Flash/RAM and exact bytes."""
import argparse,json,os,shutil,struct,subprocess,time
from pathlib import Path
import measure as m
HERE=Path(__file__).resolve().parent;BUILD=HERE/'build';WS=m.old.m.ROOT.parent

def prepare(pair,variants,repeats,samples,cached=False):
 prior=m.PRED/'build'/(pair+'-full');folder=BUILD/(pair+'-full');p=json.loads((prior/'results.json').read_text())
 source=m.old.read_sequences((prior/'source.bin').read_bytes()[4:]);expected=m.old.read_sequences((prior/'expected.bin').read_bytes())
 a=m.old.full(pair.split('-')[0]);b=m.old.full(pair.split('-')[1]);union=sorted(set(a['words'])|set(b['words']));base=m.base_data(pair.split('-')[0],'full',union);dictionary=(prior/'dictionary.bin').read_bytes()
 corpus,_=m.old.read_corpus(m.old.m.APP/'upstream',pair.split('-')[1].lower());names={};idx=0
 for book in corpus:
  for ch in range(1,len(book['chapters'])+1):names[(book['name'],ch)]=idx;idx+=1
 chosen=[('Genesis1',names['Genesis',1]),('Psalm119',names['Psalm',119]),('John3',names['John',3]),('Psalm117',names['Psalm',117])]
 if samples:chosen=chosen[:samples]
 pool=m.Pool();cases=[]
 if cached:
  from compress_text import frequent_word_cache
  from collections import Counter
  frequencies=Counter(w for chapter in b['tokens'] for w in chapter)
  cache=frequent_word_cache(union,[frequencies[w] for w in union])
  (folder/'target-global-cache.bin').write_bytes(cache)
 expected_dir=folder/'neo-expected';expected_dir.mkdir(exist_ok=True)
 for variant in variants:
  archive=(folder/(variant+'.bin')).read_bytes();family,alphabet,nchap,ms=struct.unpack_from('>4I',archive,8);model=archive[64:64+ms];ix=64+ms;payload=ix+20*nchap
  for label,ch in chosen:
   off,size,actions,nt,capacity,raw=struct.unpack_from('>4I2H',archive,ix+20*ch);encoded=archive[payload+off:payload+off+size]
   desc=m.make_desc(pool,model,encoded,source[ch],expected[ch],actions,dictionary,len(union),base,ch)
   if cached:
    cacheoff=pool.add(cache);struct.pack_into('>I',pool.blob,desc+32,cacheoff)
   native=m.old.encode_native(''.join(union[i] for i in expected[ch]));ids=m.U16(expected[ch]);assert m.sha(native)==b['chapter_hashes'][ch]
   for mode,title in [(0,'conditional-native'),(1,'combined-native'),(2,'conditional-ids')]:
    path=expected_dir/(label+'-'+title+'.bin');path.write_bytes(ids if mode==2 else native)
    for repeat in range(repeats):
     cases.append(dict(name=f'{variant}-{label}-{title}-{repeat}',variant=variant,pair=pair,chapter=ch,sample=label,mode=mode|(4 if cached else 0),base_mode=mode,cached=cached,
         address=0x500000,size=0x500000+desc,block=0,window=0,cap=0,expected=str(path),raw_bytes=path.stat().st_size,repeat=repeat))
 assert len(pool.blob)<0x300000,len(pool.blob)
 return bytes(pool.blob),cases

LUA=r'''
local machine=manager.machine;local cpu=machine.devices[':maincpu'];local m=cpu.spaces.program
local ctrl=@CONTROL@;local output=@OUTPUT@;local entry=@ENTRY@
local tests={@CASES@};local phase,index,frame,startframe=0,0,0,0;local began,ended;local stable,last=0,nil
local f=assert(io.open('@BIN@','rb'));local blob=f:read('*a');f:close()
local tap=m:install_write_tap(ctrl+28,ctrl+31,'decode-phase',function(offset,data,mask)
 if mask~=0 then if data==1 then began=machine.time:as_double()elseif data==2 then ended=machine.time:as_double()end end
end)
local function dump(path,a,n)local t={};for i=0,n-1 do t[#t+1]=string.char(m:read_u8(a+i))end;local f=assert(io.open(path,'wb'));f:write(table.concat(t));f:close()end
emu.register_frame_done(function()
 assert(tap);frame=frame+1
 local ok,err=pcall(function()
 if phase==0 then
  -- No sleeps or scheduled keypresses: enter only after a valid firmware RAM
  -- stack and stable OS key-wait state, with the staged Flash resource visible.
  assert(frame<600,'bounded boot predicate timeout')
  local pc=cpu.state.PC.value;local sp=cpu.state.SP.value
  if frame%60==0 then local f=assert(io.open('@OUT@/boot-progress.json','w'));f:write(string.format('{"frame":%d,"pc":%d,"sp":%d,"v64":%d,"v68":%d,"resource":%d}',frame,pc,sp,m:read_u32(0x64),m:read_u32(0x68),m:read_u8(0x500000)));f:close()end
  local signature=tostring(m:read_u8(0x48be))..':'..tostring(sp)..':'..tostring(m:read_u32(sp))
  local ready=pc>=0x426400 and pc<0x426800 and sp>=0x20000 and sp<=0x80000 and m:read_u8(0x500000)==@FIRST@
  if ready and signature==last then stable=stable+1 else stable=0 end;last=signature
  if stable<3 then return end
  local f=assert(io.open('@OUT@/boot.json','w'));f:write(string.format('{"frame":%d,"pc":%d,"sp":%d,"vector64":%d,"vector68":%d}',frame,pc,sp,m:read_u32(0x64),m:read_u32(0x68)));f:close()
  for i=1,#blob do m:write_u8(0x40000+i-1,blob:byte(i))end
  for a=0x58000,@END@-1 do m:write_u8(a,0)end
  phase=1
 end
 if phase==1 then
  index=index+1;if index>#tests then print('PASS predictive Neo benchmark');machine:exit();return end
  local t=tests[index];for i,v in ipairs(t.args)do m:write_u32(ctrl+(i-1)*4,v)end
  m:write_u32(ctrl+28,0);began=nil;ended=nil
  for a=0x7b000,0x7efff do m:write_u8(a,0xa5)end
  m:write_u16(0x3f000,0x60fe);m:write_u32(0x7eff0,0x3f000)
  cpu.state.SR.value=0x2700;cpu.state.SP.value=0x7eff0;cpu.state.PC.value=entry
  startframe=frame;phase=2
 else
  assert(frame-startframe<3600,'60-second case timeout '..tests[index].name)
  if m:read_u32(ctrl+28)==2 and (cpu.state.PC.value==0x3f000 or cpu.state.PC.value==0x3f002)then
   assert(began and ended and ended>began,'missing instruction phase taps')
   local t=tests[index];local n=m:read_u32(ctrl+32);local error=m:read_u32(ctrl+36)
   assert(error==0,'decoder error '..error..' '..t.name);assert(n>0 and n<=65536,'output bound')
   dump('@OUT@/'..t.name..'.output.bin',output,n);dump('@OUT@/'..t.name..'.control.bin',ctrl,60)
   local low=0x7eff0;for a=0x7b000,0x7efef do if m:read_u8(a)~=0xa5 then low=a;break end end
   local f=assert(io.open('@OUT@/'..t.name..'.json','w'));f:write(string.format('{"seconds":%.9f,"bytes":%d,"decoder_struct_bytes":%d,"observed_stack_bytes":%d}',ended-began,n,m:read_u32(ctrl+48),0x7eff0-low));f:close()
   print('DONE '..t.name..' seconds='..(ended-began)..' bytes='..n);phase=1
  end
 end
 end)
 if not ok then print('FAIL '..tostring(err));machine:exit();phase=99 end
end)
'''

def run(pair,variants,repeats,samples,out,cached=False):
 resources,cases=prepare(pair,variants,repeats,samples,cached);out.mkdir(parents=True,exist_ok=False)
 (out/'cases.json').write_text(json.dumps(cases,indent=2)+'\n');(out/'resources.bin').write_bytes(resources)
 for name in ['bench.bin','bench.elf','build-provenance.json','symbols.json']:shutil.copyfile(BUILD/name,out/name)
 shutil.copyfile(HERE/'native.c',out/'native.c')
 syms=json.loads((BUILD/'symbols.json').read_text());fw=WS/'Ghidra/Alphasmart Neo/SmartApplets'
 (out/'roms/asneo').mkdir(parents=True);(out/'nvram/asneo').mkdir(parents=True);(out/'cfg').mkdir()
 flash=bytearray(b'\xff'*0x400000);small=(fw/'smallos3kneorom.os3kos').read_bytes();flash[:len(small)]=small
 system=(fw/'os3kneorom.os3kos').read_bytes();source=0
 for pos in range(0x50,0x70,8):
  addr,size=struct.unpack_from('>II',system,pos)
  if not addr and not size:break
  size=(size+1023)&~1023;flash[addr-0x400000:addr-0x400000+size]=system[source:source+size];source+=size
 flash[0x100000:0x100000+len(resources)]=resources;(out/'nvram/asneo/flashnv').write_bytes(flash)
 for name in ['smallos3kneorom.os3kos','os3kneorom.os3kos']:(out/'roms/asneo'/name).symlink_to(fw/name)
 (out/'cfg/asneo.cfg').write_text('<mameconfig version="10"><system name="asneo"><input><port tag=":NOR_PROFILE" type="CONFIG" mask="1" defvalue="0" value="1" /></input></system></mameconfig>')
 rows=['{name='+json.dumps(c['name'])+',args={'+','.join(str(c[k]) for k in ['mode','address','size','block','window','cap'])+'}}' for c in cases]
 script=LUA
 for key,value in dict(CONTROL=syms['control'],OUTPUT=syms['output'],ENTRY=syms['benchmark'],END=syms['_end'],CASES=','.join(rows),BIN=out/'bench.bin',OUT=out,FIRST=resources[0]).items():script=script.replace('@'+key+'@',str(value))
 (out/'probe.lua').write_text(script)
 args=[WS/'mame/mame','asneo','-rompath',out/'roms','-nvram_directory',out/'nvram','-cfg_directory',out/'cfg','-video','none','-sound','none','-nothrottle','-seconds_to_run','1200','-autoboot_delay','0','-autoboot_script',out/'probe.lua']
 with (out/'mame.log').open('w') as log:
  subprocess.run(list(map(str,args)),cwd=out,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
 log=(out/'mame.log').read_text();assert 'PASS predictive Neo benchmark' in log and 'FAIL' not in log,log[-3000:]
 results=[]
 for c in cases:
  raw=(out/(c['name']+'.output.bin')).read_bytes();expected=Path(c['expected']).read_bytes();assert raw==expected,c['name']
  results.append(dict(**c,**json.loads((out/(c['name']+'.json')).read_text()),byte_exact=True,output_sha256=m.sha(raw)))
 (out/'results.json').write_text(json.dumps(results,indent=2)+'\n');print('PASS',len(results),'Neo cases',pair,flush=True)

if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--pair',choices=['KJV-NKJV','ESV-NASB'],required=True);ap.add_argument('--variant',nargs='+',choices=m.VARIANTS,default=m.VARIANTS);ap.add_argument('--repeats',type=int,default=3);ap.add_argument('--samples',type=int);ap.add_argument('--cached',action='store_true');ap.add_argument('--output',type=Path,required=True)
 args=ap.parse_args();run(args.pair,args.variant,args.repeats,args.samples,args.output.resolve(),args.cached)
