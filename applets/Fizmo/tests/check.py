#!/usr/bin/env python3
"""Native-key Fizmo smoke and heap measurement using exact LCD RAM glyphs."""
from pathlib import Path
import sys, subprocess, tempfile, os, json, importlib.util, argparse, shutil
ROOT=Path(__file__).resolve().parents[4]
HERE=ROOT/'betawise/tests/mame/asneo'
sys.path.insert(0,str(HERE))
from check import prepare_session
spec=importlib.util.spec_from_file_location('repl',HERE/'check-repl.py');repl=importlib.util.module_from_spec(spec);spec.loader.exec_module(repl)
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--size',type=int,default=84876)
parser.add_argument('--heap-kib',type=int,default=64)
parser.add_argument('--verify-only',type=Path)
parser.add_argument('--output',type=Path)
args=parser.parse_args()
out=(args.verify_only or args.output or Path(tempfile.mkdtemp(prefix='neo-fizmo-'))).resolve()
if args.output and not args.verify_only:
 out.mkdir(parents=True,exist_ok=False)
else:
 out.mkdir(parents=True,exist_ok=True)
fw=ROOT/'Ghidra/Alphasmart Neo/SmartApplets';mame=ROOT/'mame/mame'
app=ROOT/'betawise/applets/Fizmo'
s=repl.Scenario('fizmo')
s.lua.append('probe(function() assert(memory:read_u16(0x5c72)==54 and memory:read_u16(0x5c74)==56,"prompt cursor geometry") end)')
s.check('initial prompt',contains=['Fizmo ready.','Command>'],region=[0,8,264,56])
s.text('look\r');s.check('input and response',contains=['Accepted.','Command>'],region=[0,8,264,56])
s.text('s\r');s.check('save filename',contains=['save.qut'],region=[0,8,264,56])
s.text('\r');s.check('save state',contains=['Saved value 42','Command>'],region=[0,8,264,56])
s.text('r\r');s.check('restore filename',contains=['save.qut'],region=[0,8,264,56])
s.text('\r');s.check('restored state',contains=['Saved value 42','Command>'],region=[0,8,264,56])
s.lua.append('probe(function()\n'+'''
local a
for i=1,31 do local p=memory:read_u32(0xe0a+4*i)
 if p>=0x400000 and p<0x800000 and memory:read_u16(p+20)==0xff61 then a=memory:read_u32(0x355e+4*i) end
end
assert(a,'missing Fizmo RAM')
local found
for p=a,a+220000,2 do if memory:read_u32(p)==0x46495a4d then found=p;break end end
assert(found,'missing memory stats')
local used=memory:read_u32(found+4);local peak=memory:read_u32(found+8)
local rejected=memory:read_u32(found+16);local story=memory:read_u32(found+20)
assert(used>1024 and peak>=used and rejected==0,'heap accounting')
local f=assert(io.open(capture_directory..'/memory.json','w'))
f:write(string.format('{"used":%d,"peak":%d,"rejected":%d,"story_bytes":%d}',used,peak,rejected,story));f:close()
end)''')
def verify():
 from neo_reader import stable_read
 from screen_bitmap import compare
 for i,expected in enumerate(s.checks,1):
  path=out/f'checkpoint-{i:02d}.lcd.json'
  reading,_=stable_read([path],region=expected['region'])
  for part in expected['contains']:
   assert part in reading.text,(i,part,reading.text)
  compare([path],app/'tests/fixtures/status.png',out/f'status-{i}',region=[0,0,264,8])
 memory=json.loads((out/'memory.json').read_text())
 assert memory['rejected']==0 and memory['used']<=memory['peak']
 if not args.verify_only:assert memory['story_bytes']==args.size
 print('PASS six exact LCD checkpoints, status bitmaps and memory accounting')
 print(json.dumps(memory))

if args.verify_only:
 verify()
 sys.exit(0)
from story import story
fixture=out/'fixture.h'
fixture.write_text('static const unsigned char fixture_story[]={'+','.join(map(str,story(args.size)))+'};\n')
try:
 with (out/'build.log').open('w') as log:
  subprocess.run(['make','-C',str(app),'-j2','HEAP_KIB='+str(args.heap_kib),'TEST_STORY='+str(fixture)],stdout=log,stderr=subprocess.STDOUT,check=True)
 prepare_session(out,fw,'extra',mame,images=[fw/'alphawordplus.os3kapp',app/'build/Fizmo.OS3KApp',ROOT/'betawise/fonts/build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.OS3KApp'])
 harness="io.stdout:setvbuf('no')\n"+repl.bootstrap(s.checks,out)+(HERE/'NeoHarness.lua').read_text()+'\n'+'\n'.join(s.lua)+'\nfinish()\nrun()\n'
 (out/'run.lua').write_text(harness)
 print(out,flush=True)
 with (out/'mame.log').open('w') as log:
  r=subprocess.run([str(mame),'asneo','-rompath',str(out/'roms'),'-nvram_directory',str(out/'nvram'),'-cfg_directory',str(out/'cfg'),'-snapshot_directory',str(out/'snap'),'-video','none','-sound','none','-nothrottle','-autoboot_delay','0','-autoboot_script',str(out/'run.lua'),'-seconds_to_run','100', '-noreadconfig'],env=dict(os.environ,SDL_VIDEODRIVER='dummy'),stdout=log,stderr=subprocess.STDOUT,timeout=600, cwd=out.resolve())
 assert r.returncode==0 and 'PASS Neo scenario completed' in (out/'mame.log').read_text(),(out/'mame.log').read_text()[-3500:]
 verify()
 if not args.output:shutil.rmtree(out)
finally:
 with open('/tmp/fizmo-normal-build.log','w') as log:
  subprocess.run(['make','-C',str(app)],stdout=log,stderr=subprocess.STDOUT,check=True)
