#!/usr/bin/env python3
"""Run GtkSourceView-verified fast-check cases in the real 68k editor under MAME."""
import argparse,hashlib,importlib.util,json,os,struct,subprocess,sys
from pathlib import Path
from PIL import Image,ImageChops
from screen_bitmap import compare
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3];SUPPORT=HERE/'editor-fuzz'
p=argparse.ArgumentParser();p.add_argument('--app-source',type=Path);p.add_argument('--expect-error',type=int);p.add_argument('--cases',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--history',choices=['inline','journal','hybrid'],default='journal');p.add_argument('--limit',type=int);p.add_argument('--carry-history',action='store_true');p.add_argument('--terminal',action='store_true');p.add_argument('--offset',type=int,default=0);p.add_argument('--verify-only',action='store_true');p.add_argument('--allow-prefix',action='store_true');p.add_argument('--sdk-lib',type=Path,required=True);p.add_argument('--font-image',type=Path,required=True);a=p.parse_args();out=a.output.resolve()
if a.expect_error is not None and not a.app_source:p.error('--expect-error requires an explicit isolated --app-source')
if a.allow_prefix and not a.verify_only:p.error('--allow-prefix requires --verify-only')
if a.offset<0 or a.limit is not None and a.limit<1:p.error('offset/limit bounds')
if not a.verify_only: subprocess.run([sys.executable,str(HERE/'check-cowriter.py'),'--output',str(out),'--history',a.history,'--fuzz-build','--profile','--prepare-only','--sdk-lib',str(a.sdk_lib.resolve()),'--font-image',str(a.font_image.resolve())]+(['--app-source',str(a.app_source.resolve())] if a.app_source else []),check=True)
source=json.loads(a.cases.read_text());cases=source['cases'][a.offset:][:a.limit];assert cases
if not a.verify_only:(out/'cases.json').write_text(json.dumps({**source,'cases':cases}))
spec=importlib.util.spec_from_file_location('fontgen',ROOT/'betawise/fonts/fontgen.py');fg=importlib.util.module_from_spec(spec);spec.loader.exec_module(fg)
glyphs=fg.load(ROOT/('betawise/fonts/BetaWiseTerminalMedium.bdf' if a.terminal else 'betawise/fonts/build/bdf/BetaWiseSans/BetaWiseSans-Small-Regular.bdf'),'iso8859-1',0x3f)
def final_selection(case):
 history=[];current=0;selected=False
 for step in case['steps']:
  kind=step['kind']
  if kind==0:history=[];current=0;selected=False
  elif kind in (1,2,5):history=history[:current]+[kind==5];current+=1;selected=False
  elif kind==3 and current:current-=1;selected=history[current]
  elif kind==4 and current<len(history):current+=1;selected=False
 return selected
eligible=[i for i,c in enumerate(cases,1) if not final_selection(c)]
assert eligible,'no cursor-free unselected screen samples available'
requested={1,2,3,len(cases)//2+1,len(cases)}
chosen={min(eligible,key=lambda i:abs(i-target)) for target in requested}
samples=sorted(chosen) if not a.verify_only else sorted(int(p.name.split('-')[1].split('.')[0]) for p in out.glob('screen-*.lcd.json') if int(p.name.split('-')[1].split('.')[0])<=len(cases))
if not a.verify_only:
 for i,c in enumerate(cases,1):
  packet=bytearray()
  for s in c['steps']:
   text=s['text'].encode('ascii');payload=s['payload'].encode('ascii');caret=s['caret'];px=sum(glyphs[ord(ch)].width for ch in s['text'][:caret]);assert px<264
   packet+=struct.pack('>BHHBBHH',s['kind'],s['pos'],int(a.carry_history) if s['kind']==0 else s['n'],len(payload),len(text),caret,px)+payload+text
  assert len(packet)<2048; (out/f'batch-{i}.bin').write_bytes(packet)
  if i in samples:
   image=Image.new('1',(264,65));x=0
   for ch in c['steps'][-1]['text']:
    glyph=glyphs[ord(ch)];image.paste(glyph,(x,0));x+=glyph.width
   ImageChops.invert(image.convert('L')).save(out/f'expected-{i}.png')
 symbols={r.split()[2]:int(r.split()[0],16)&0x7fffffff for r in subprocess.check_output(['m68k-linux-gnu-nm',str(out/'CoWriterBetaWise.elf')],text=True).splitlines() if len(r.split())==3}
 config=dict(directory=str(out),lcd_module=str(HERE/'NeoLCD.lua'),count=len(cases),batch_offset=symbols['FuzzTestBatch'],probe_offset=symbols['g_probe'],fuzz_offset=symbols['g_fuzz'],got_size=symbols['__os3k_got_size'])
 script='\n'.join('local '+k+'='+json.dumps(v) for k,v in config.items())+'\nlocal sample_cases={'+','.join('['+str(i)+']=true' for i in samples)+'}\n'+(SUPPORT/'FuzzHarness.lua').read_text();(out/'fuzz.lua').write_text(script)
 with (out/'mame.log').open('w') as log:
  subprocess.run([str(ROOT/'mame/mame'),'asneo','-rompath',str(out/'roms'),'-nvram_directory',str(out/'nvram'),'-cfg_directory',str(out/'cfg'),'-video','none','-sound','none','-nothrottle','-seconds_to_run','15000','-autoboot_delay','0','-autoboot_script',str(out/'fuzz.lua'), '-noreadconfig'],stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},timeout=7200,check=True, cwd=out.resolve())
log=(out/'mame.log').read_text()
if a.expect_error is not None:
 failed=struct.unpack('>IIII',(out/'failure-fuzz.bin').read_bytes())
 reports=[json.loads(line) for line in (out/'steps.jsonl').read_text().splitlines()]
 assert failed[1]==a.expect_error and reports[-1]['error']==a.expect_error and 'FAIL ' in log
 c=cases[reports[-1]['case']-1];step=c['steps'][failed[0]]
 result=dict(expected_error=a.expect_error,case=reports[-1]['case'],step=failed[0],expected=step,actual_caret=failed[2],actual_length=failed[3],source=str(a.app_source))
 (out/'mutation-acceptance.json').write_text(json.dumps(result,indent=2)+'\n');print('PASS expected mutant rejection',result,flush=True);sys.exit(0)
assert (a.allow_prefix or f'PASS guest fuzz {len(cases)}' in log) and 'FAIL ' not in log,log[-2000:]
reports=[json.loads(line) for line in (out/'steps.jsonl').read_text().splitlines()]
assert len(reports)>=len(cases)
for i,c in enumerate(cases):
 assert reports[i]['case']==i+1 and reports[i]['error']==0 and reports[i]['steps']==len(c['steps']),reports[i]
# Host validation of every final file, independent of the guest test decoder.
with (out/'records.bin').open('rb') as f:
 for i,c in enumerate(cases,1):
  index,n=struct.unpack('>II',f.read(8));assert index==i;ed=f.read(94);raw=f.read(n);assert len(raw)==n
  assert bool(int.from_bytes(ed[54:56],'big'))==final_selection(c),(i,'selection state')
  u=lambda off:int.from_bytes(ed[off:off+4],'big');gs,ge,cp=u(40),u(44),u(36);assert 0<=gs<ge<=n;assert set(raw[gs:ge])=={0xa7};raw=raw[:gs]+raw[ge:];cp=cp if cp<=gs else max(gs,cp-(ge-gs))
  text=bytearray();pos=flags=0;caret=None;node=None
  while pos<len(raw):
   if caret is None and pos>=cp:caret=len(text)
   ch=raw[pos]
   if ch==0xbf:
    size=raw[pos+1];assert size>=4 and raw[pos+size-2:pos+size]==bytes([size,0xbf])
    if a.history in ('inline','hybrid') and raw[pos+2] in (ord('N'),ord('E')):
     identity=raw[pos+3:pos+11];assert size==13
     if raw[pos+2]==ord('N'):assert node is None;node=identity
     else:assert node==identity;node=None
    pos+=size
   elif ch in (0xb1,0xb2):
    assert raw[pos+2]==ch;flags=flags|raw[pos+1] if ch==0xb1 else flags&~raw[pos+1];pos+=3
   else:
    if ch==0xb0:assert raw[pos+2]==ch;ch=raw[pos+1];pos+=3
    else:pos+=1
    if not flags&1 and ch!=0x8f:text.append(32 if ch==0x81 else ch)
  assert raw[-61:-58]==bytes([0xbf,61,ord('R')])
  if a.history=='hybrid':
   root=struct.unpack('>14I',raw[-58:-2]);assert root[1]==1085
   used=0;unused=False
   for slot in range(16):
    packet=raw[-1085+slot*64:-1085+(slot+1)*64];assert len(packet)==64 and packet[0]==191
    if packet[2]==ord('T'):
     assert not unused and packet[1]==49 and packet[47:52]==bytes([49,191,191,15,ord('P')]) and packet[-2:]==bytes([15,191]);used+=1
    else:assert packet[2]==ord('P') and packet[1]==64 and packet[-2:]==bytes([64,191]);unused=True
   assert used==root[6]
  assert int.from_bytes(raw[-22:-18],'big')==len(text)
  assert node is None;assert text.decode('ascii')==c['steps'][-1]['text'],i;assert (len(text) if caret is None else caret)==c['steps'][-1]['caret'],i
 if not a.allow_prefix: assert not f.read(1)
for i in samples:compare([out/f'screen-{i}.lcd.json'],out/f'expected-{i}.png',out/f'comparison-{i}',screen_size=(264,65))
summary=dict(offset=a.offset,prefix=a.allow_prefix,carry_history=a.carry_history,terminal=a.terminal,seed=source['seed'],sequences=len(cases),operations=sum(len(c['steps']) for c in cases),bitmaps=len(samples),history=a.history,case_sha256=hashlib.sha256(a.cases.read_bytes()).hexdigest())
(out/'acceptance.json').write_text(json.dumps(summary,indent=2)+'\n');print('PASS',summary,flush=True)
