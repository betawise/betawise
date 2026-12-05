#!/usr/bin/env python3
"""Disposable original AlphaWord key replay; RAM-only coverage oracle, no UI claims.
The observer is address independent. Fixture discovery uses Neo 3.15 test offsets.
"""
from pathlib import Path
import argparse,subprocess,json,os,shutil,hashlib
here=Path(__file__).resolve().parent;repo=here.parents[2];root=repo.parent
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--base',type=Path,required=True);p.add_argument('--baseline',action='store_true');p.add_argument('--compare-to',type=Path);p.add_argument('--scenario',choices=['typing','replace','spell','thesaurus'],required=True);a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
for name in ('roms','nvram','cfg'):
 if (a.base/name).exists():shutil.copytree(a.base/name,out/name,symlinks=True)
flash=bytearray((out/'nvram/asneo/flashnv').read_bytes());flash[0x70000:]=b'\xff'*(len(flash)-0x70000);pos=0x70000
vendor=root/'Ghidra/Alphasmart Neo/SmartApplets'
inventory={r['path']:r['sha256']for r in json.loads((repo/'research/abi-audit/vendor-image-inventory.json').read_text())}
for name in ('alphawordplus.os3kapp','spellcheck_small_usa.os3kapp','thesaurus_small_usa.os3kapp'):
 b=(vendor/name).read_bytes();assert hashlib.sha256(b).hexdigest()==inventory[str((vendor/name).relative_to(root))];flash[pos:pos+len(b)]=b;pos+=len(b)
# Use a renamed disposable fixture applet solely to reserve observer RAM.
# It cannot match AlphaWord's CoWriter name lookup.
b=bytearray((a.base/'artifacts/CoWriterBetaWise.OS3KApp').read_bytes())
b[8:12]=(0x8000).to_bytes(4,'big');b[20:22]=(0xa1ef).to_bytes(2,'big')
b[24:60]=b'Persistent Observer Fixture'.ljust(36,b'\0')
flash[pos:pos+len(b)]=b
(out/'nvram/asneo/flashnv').write_bytes(flash)
for cmd in ([ 'm68k-linux-gnu-as','-m68000',here/'persistent.S','-o',out/'observer.o'],['m68k-linux-gnu-ld','-Ttext=0','-e','observer',out/'observer.o','-o',out/'observer.elf'],['m68k-linux-gnu-objcopy','-O','binary',out/'observer.elf',out/'observer.bin']):subprocess.run(list(map(str,cmd)),check=True)
syms={s.split()[2]:int(s.split()[0],16)for s in subprocess.check_output(['m68k-linux-gnu-nm',out/'observer.elf'],text=True).splitlines()if len(s.split())==3}
def typing(s):return ['Space' if c==' ' else c.upper() for c in s]
scenarios={
 'typing': [('type',typing('cat dog'),'cat dog'),('backspace',['Backspace'],'cat do'),('selection delete',[['Left Ctrl','A'],'Backspace'],''),('type again',typing('happy'),'happy'),('copy paste',[['Left Ctrl','A'],['Left Ctrl','C'],'End','Space',['Left Ctrl','V']],'happy happy'),('cut',[['Left Ctrl','A'],['Left Ctrl','X']],''),('paste',[['Left Ctrl','V']],'happy happy')],
 'replace':[('seed',typing('cat cat'),'cat cat'),('replace one',['Home',['Left Ctrl','Find'],'Clear File']+typing('cat')+['Tab']+typing('dog')+['Enter','R','Escape'],'dog cat')],
 'spell':[('seed',typing('runn'),'runn'),('spell edit',['Home','Spell Check','E','Clear File']+typing('running')+['Enter','Escape'],'running')],
 'thesaurus':[('seed',typing('happy'),'happy'),('thesaurus replace',['Home',['Left Ctrl','T'],'Enter','Enter','Down','Enter','Enter'],'ecstatic')]}
config={'blob':list((out/'observer.bin').read_bytes()),'state_offset':syms['observer_state'],'events_offset':syms['observer_events'],'hooked':not a.baseline,'steps':scenarios[a.scenario],'output':str(out)}
def lua(x):
 if x is None:return 'false'
 if isinstance(x,bool):return str(x).lower()
 if isinstance(x,(int,float)):return str(x)
 if isinstance(x,str):return json.dumps(x)
 return '{'+','.join(lua(v)for v in x)+'}'
script='\n'.join('local '+k+'='+lua(v)for k,v in config.items())+'\n'+(here/'ui.lua').read_text();(out/'run.lua').write_text(script)
with (out/'mame.log').open('w')as log:subprocess.run([str(root/'mame/neodiag'),'asneo','-rompath',str(out/'roms'),'-nvram_directory',str(out/'nvram'),'-cfg_directory',str(out/'cfg'),'-video','none','-sound','none','-nothrottle','-seconds_to_run','180','-autoboot_delay','0','-autoboot_script',str(out/'run.lua')],stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},timeout=240,check=True)
log=(out/'mame.log').read_text();assert 'PASS persistent UI coverage'in log and 'FAIL'not in log and 'LUA ERROR'not in log,log[-4000:]
rows=[json.loads(s)for s in(out/'coverage.jsonl').read_text().splitlines()]
stack=[]
for r in rows:
 if r['kind']=='entry':
  assert r['depth']==len(stack);stack.append(r['opcode'])
 elif r['kind']=='return':
  assert stack and stack.pop()==r['opcode'];assert r['depth']==len(stack)
 elif r['kind']=='checkpoint':assert not stack
assert not stack
checkpoints=[r for r in rows if r['kind']=='checkpoint']
assert len(checkpoints)==len(scenarios[a.scenario])
for r,(_,_,expected) in zip(checkpoints,scenarios[a.scenario]):assert r['text']==expected
if not a.baseline:
 ops={r['opcode']for r in rows if r['kind']=='return'and r['step']==len(checkpoints)}
 assert 0xa2c0 in ops,'widget wrapper not exercised'
 if a.scenario!='typing':assert {0xa2d0,0xa2d4}<=ops,'replacement scanner wrappers not exercised'
if a.compare_to:
 for i in range(1,len(checkpoints)+1):
  name=f'checkpoint-{i}.bin'
  assert (out/name).read_bytes()==(a.compare_to/name).read_bytes(),f'native descriptor/file mismatch: {name}'
result=dict(scenario=a.scenario,hooked=not a.baseline,checkpoints=len(checkpoints),exact_native_parity=bool(a.compare_to),unbracketed_changes=0)
(out/'acceptance.json').write_text(json.dumps(result,indent=2)+'\n')
print(log[-2500:]);print('PASS',result)
