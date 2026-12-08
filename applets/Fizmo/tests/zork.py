#!/usr/bin/env python3
"""Real Zork I r88 acceptance on disposable Neo RAM/flash; no vision oracle."""
from pathlib import Path
import sys, subprocess, tempfile, os, json, importlib.util, argparse, hashlib, shutil, struct
ROOT=Path(__file__).resolve().parents[4]
HERE=ROOT/'betawise/tests/mame/asneo'
sys.path.insert(0,str(HERE))
from check import prepare_session
spec=importlib.util.spec_from_file_location('repl',HERE/'check-repl.py');repl=importlib.util.module_from_spec(spec);spec.loader.exec_module(repl)
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('story',type=Path)
p.add_argument('--output',type=Path)
p.add_argument('--source',choices=['ram','rom'],default='ram')
p.add_argument('--verify-only',action='store_true')
args=p.parse_args()
data=args.story.read_bytes()
assert hashlib.sha256(data).hexdigest()=='158f1f63b1302591bbce30e1ec23b17909d2a66e39403ed14593a75280b1e7f9','Requires unmodified Zork I release 88, serial 840726'
out=(args.output or Path(tempfile.mkdtemp(prefix='neo-zork-'))).resolve()
if args.output and not args.verify_only:
 out.mkdir(parents=True,exist_ok=False)
else:
 out.mkdir(parents=True,exist_ok=True)
fw=ROOT/'Ghidra/Alphasmart Neo/SmartApplets';mame=ROOT/'mame/mame';app=ROOT/'betawise/applets/Fizmo'
s=repl.Scenario('fizmo');samples=[]
def check(name,*parts):s.check(name,contains=parts,region=[0,8,264,56])
def sample(name):
 samples.append(name)
 s.lua.append('probe(function() sample_memory('+json.dumps(name)+') end)')
def command(text,name,*parts):s.text(text+'\r');check(name,*parts);sample(name)
check('intro paging','[More]');s.key('Space')
check('room paging','small mailbox here.','[More]');s.key('Space')
check('initial room','>');sample('initial room')
command('open mailbox','open mailbox','leaflet')
command('take leaflet','take leaflet','Taken.')
command('inventory','inventory before save','You are carrying:','A leaflet')
command('save','save filename','save.qut')
command('','saved','Ok.')
command('drop leaflet','drop after save','Dropped.')
command('inventory','inventory after drop','empty-handed')
command('restore','restore filename','save.qut')
command('','restored','Ok.')
command('inventory','inventory after restore','You are carrying:','A leaflet')
s.text('inv');check('draft before switch','>inv');sample('before switch')
s.lua.append("probe(function() alpha_before=alpha_hits;kill_before=memory:read_u32(base()+symbols.neo_killfocus_count);focus_before=memory:read_u32(base()+symbols.neo_focus_count) end)")
def menu(key):
 s.key(key);s.lua.append('actions[#actions].menu=true')
menu('Applets');menu('Up');menu('Enter')
s.lua.append("probe(function() assert(alpha_hits>alpha_before,'AlphaWord was not dispatched');assert(memory:read_u32(base()+symbols.neo_killfocus_count)>kill_before,'no Fizmo focus loss') end)")
menu('Applets');menu('Down');menu('Enter')
s.lua.append("probe(function() assert(memory:read_u32(base()+symbols.neo_focus_count)>focus_before,'no Fizmo focus return') end)")
check('draft after switch','>inv');sample('after switch')
s.text('entory\r');check('inventory after switch','You are carrying:','A leaflet');sample('inventory after switch')
command('drop leaflet','drop after switch','Dropped.')
command('restore','restore after switch filename','save.qut')
command('','restored after switch','Ok.')
command('inventory','final inventory','You are carrying:','A leaflet')
def verify():
 from neo_reader import stable_read,bitmap
 for i,expect in enumerate(s.checks,1):
  reading,_=stable_read([out/f'checkpoint-{i:02d}.lcd.json'],region=expect['region'])
  for part in expect['contains']:assert part in reading.text,(expect['name'],part,reading.text)
  # Require the fresh command's response at the prompt, not stale text above it.
  if expect['name'].startswith('inventory') or expect['name']=='final inventory':
   tail=('You are empty-handed.\n\n>' if expect['name']=='inventory after drop'
         else '>inventory\nYou are carrying:\n  A leaflet\n\n>')
   assert reading.text.endswith(tail),(expect['name'],reading.text)
  if expect['name'].startswith('drop '):
   assert reading.text.endswith('>drop leaflet\nDropped.\n\n>'),reading.text
 before=next(i for i,e in enumerate(s.checks,1) if e['name']=='draft before switch')
 after=next(i for i,e in enumerate(s.checks,1) if e['name']=='draft after switch')
 assert bitmap(out/f'checkpoint-{before:02d}.lcd.json',(264,64))==bitmap(out/f'checkpoint-{after:02d}.lcd.json',(264,64)),'screen changed across switch'
 assert (out/'source-after.bin').read_bytes()==data,'source story was modified'
 ram=(out/'nvram/asneo/ramnv').read_bytes()
 assert struct.unpack_from('>HH',ram,0x5c72)==(6,56),'final prompt cursor geometry'
 measurements=[json.loads(line) for line in (out/'memory.jsonl').read_text().splitlines()]
 assert [m['phase'] for m in measurements]==samples
 if args.source=='ram':
  assert measurements[0]['source_address']!=measurements[-1]['source_address'],'RAM source did not move'
 assert all(m['dynamic_bytes']==11859 for m in measurements),'writable prefix size'
 assert measurements[-1]['stack_sp_peak']>0,'CPU SP tap did not observe the interpreter'
 assert all(m['rejected']==0 and 0<m['stack_peak']<8192 and 0<=m['stack_sp_peak']<8192 and m['used']<=m['peak'] for m in measurements)
 print(json.dumps(dict(source=args.source,checkpoints=len(s.checks),samples=measurements),indent=2),flush=True)
if args.verify_only:verify();sys.exit(0)
fixture=out/'fixture.h'
fixture.write_text('static const unsigned char fixture_story[]={'+','.join(map(str,data))+'};\n')
try:
 with (out/'build.log').open('w') as log:
  subprocess.run(['make','-C',str(app),'-j2','TEST_STORY='+str(fixture),'TEST_ROM='+('1' if args.source=='rom' else '')],stdout=log,stderr=subprocess.STDOUT,check=True)
 nm=ROOT/'betawise/toolchain/build/install/bin/m68k-elf-nm'
 symbols={}
 for line in subprocess.check_output([str(nm),str(app/'build/Fizmo.elf')],text=True).splitlines():
  v=line.split()
  if len(v)==3:symbols[v[2]]=int(v[0],16)&0x7fffffff
 prepare_session(out,fw,'extra',mame,images=[fw/'alphawordplus.os3kapp',app/'build/Fizmo.OS3KApp',ROOT/'betawise/fonts/build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.OS3KApp'])
 common=(HERE/'NeoHarness.lua').read_text().replace("local ready=applet=='logo'", "local ready=item.menu or applet=='logo'")
 helpers='''
local symbols=SYMBOLS
local alpha_hits,alpha_before,kill_before,focus_before=0,0,0,0
local alpha_tap,stack_tap
local stack_sp_peak=0
local stack_low,stack_top,stack_bottom,stack_pending,stack_observed_end
local function arm_stack(end_address)
 if stack_tap then stack_tap:remove() end
 stack_observed_end=end_address
 stack_tap=memory:install_write_tap(stack_low,end_address,'fizmo-stack-sp',function()
  local sp=cpu.state.SP.value
  if sp<=stack_top and sp>=stack_low then
   stack_sp_peak=math.max(stack_sp_peak,stack_top-sp)
   if sp<stack_bottom then print('FAIL private stack overflow',stack_top-sp);machine:exit() end
   if sp-1<stack_observed_end then stack_pending=math.min(stack_pending or sp-1,sp-1) end
  end
 end)
end
-- Observe every newly reached depth, then remove shallower addresses from the
-- hook on the next frame. Save's byte writes must not pay a Lua callback for
-- every push at a depth already observed. The below-stack guard remains armed.
emu.register_frame_done(function()
 if stack_pending then local limit=stack_pending;stack_pending=nil;arm_stack(limit) end
end)
local function base()
 for i=1,31 do local p=memory:read_u32(0xe0a+4*i)
  if p>=0x400000 and p<0x800000 and memory:read_u16(p+20)==0xff61 then return memory:read_u32(0x355e+4*i),i end
 end
 error('missing Fizmo RAM')
end
local function sample_memory(phase)
 local a,ai=base();local p=a+symbols.neo_memory
 if not stack_tap then
  stack_bottom=a+symbols.guest_stack;stack_top=stack_bottom+8192;stack_low=a-32768
  arm_stack(stack_top-1)
 end
 local folder=memory:read_u32(0xfd2+8*ai);local count=memory:read_u8(0xfd6+8*ai)
 assert(count<=127 and (count==0 or (folder>=0x1000 and folder+72*count<0x80000)),'native file table')
 local capacity,reserved,source_address,source_size=0,0,0,0
 for j=0,count-1 do local record=folder+72*j
  capacity=capacity+memory:read_u32(record+12)
  reserved=reserved+math.max(memory:read_u32(record+4),memory:read_u32(record+16))
  if memory:read_u16(record+70)==0x5a33 then
   source_address=memory:read_u32(record);source_size=memory:read_u32(record+4)
  end
 end
 if SOURCE_ROM then
  assert(source_size==0,'unexpected RAM story copy')
  for i=1,31 do local h=memory:read_u32(0xe0a+4*i)
   if h>=0x400000 and h<0x800000 and memory:read_u16(h+20)==0xff61 then
    source_address=h+symbols.fixture_story;source_size=84876
   end
  end
  assert(source_address>=0x400000 and source_address+source_size<0x800000,'ROM source record')
 else assert(source_size==84876 and source_address+source_size<0x80000,'source record') end
 if phase=='final inventory' then
  local f=assert(io.open(capture_directory..'/source-after.bin','wb'));local bytes={}
  for j=0,source_size-1 do bytes[#bytes+1]=string.char(memory:read_u8(source_address+j)) end
  f:write(table.concat(bytes));f:close()
 end
 assert(memory:read_u32(p)==0x46495a4d,'memory marker')
 assert(memory:read_u16(0x5c72)<264 and memory:read_u16(0x5c74)<=56,'cursor geometry')
 local f=assert(io.open(capture_directory..'/memory.jsonl','a'))
 f:write(string.format('{"phase":%q,"used":%d,"peak":%d,"dynamic_bytes":%d,"applet_ram":%d,"rejected":%d,"stack_peak":%d,"stack_sp_peak":%d,"focus":%d,"killfocus":%d,"file_capacity":%d,"file_reserved":%d,"source_address":%d}\\n',phase,memory:read_u32(p+4),memory:read_u32(p+8),memory:read_u32(a+symbols.vm_dynamic_bytes),symbols.__os3k_ram_size,memory:read_u32(p+16),memory:read_u32(a+symbols.neo_stack_peak),stack_sp_peak,memory:read_u32(a+symbols.neo_focus_count),memory:read_u32(a+symbols.neo_killfocus_count),capacity,reserved,source_address));f:close()
 if not alpha_tap then
  for i=1,31 do local h=memory:read_u32(0xe0a+4*i)
   if h>=0x400000 and h<0x800000 and memory:read_u16(h+20)==0xa000 then
    local entry=h+memory:read_u32(h+0x84)
    alpha_tap=memory:install_read_tap(entry,entry+1,'zork-alphaword-dispatch',function() alpha_hits=alpha_hits+1 end)
   end
  end
 end
end
'''.replace('SYMBOLS',repl.lua(symbols)).replace('SOURCE_ROM','true' if args.source=='rom' else 'false')
 (out/'run.lua').write_text("io.stdout:setvbuf('no')\n"+repl.bootstrap(s.checks,out)+common+'\n'+helpers+'\n'+'\n'.join(s.lua)+'\nfinish()\nrun()\n')
 (out/'checks.json').write_text(json.dumps(s.checks))
 print(out,flush=True)
 with (out/'mame.log').open('w') as log:
  result=subprocess.run([str(mame),'asneo','-rompath',str(out/'roms'),'-nvram_directory',str(out/'nvram'),'-cfg_directory',str(out/'cfg'),'-snapshot_directory',str(out/'snap'),'-video','none','-sound','none','-nothrottle','-autoboot_delay','0','-autoboot_script',str(out/'run.lua'),'-seconds_to_run','300', '-noreadconfig'],env=dict(os.environ,SDL_VIDEODRIVER='dummy'),stdout=log,stderr=subprocess.STDOUT,timeout=900, cwd=out.resolve())
 assert result.returncode==0 and 'PASS Neo scenario completed' in (out/'mame.log').read_text(),(out/'mame.log').read_text()[-4000:]
 verify()
 if not args.output:shutil.rmtree(out)
finally:
 with open('/tmp/fizmo-normal-build.log','w') as log:subprocess.run(['make','-C',str(app)],stdout=log,stderr=subprocess.STDOUT,check=True)
