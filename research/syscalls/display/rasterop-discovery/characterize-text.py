#!/usr/bin/env python3
"""Raw native text behavior characterization on three original Neo versions.

All execution state is disposable. --output retains the compact observations
for analysis; without it, fixtures/results are automatically deleted.
"""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import tempfile

HERE=Path(__file__).resolve().parent
WORKSPACE=HERE.parents[4]
PROFILES={
 'neo_3_4':dict(buffer=0x8eb0,delta=0x6c,entry=0x10ae,cursor_font=0x5726,font=0x443e28,classifier=0x42ee5e),
 'neo_3_7':dict(buffer=0x108b4,delta=0x6c,entry=0x10ae,cursor_font=0x5726,font=0x447074,classifier=0x42f314),
 'neo_3_15':dict(buffer=0x1509c,delta=0x90,entry=0x10d2,cursor_font=0x5c68,font=0x44af8e,classifier=0x430d5c),
}

def load(name,file):
 spec=importlib.util.spec_from_file_location(name,HERE/file);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def execute(out,selected):
 discovery=load('discovery','check.py')
 records=[r for r in json.loads((HERE/'intermediate-roms.json').read_text()) if r['name']in PROFILES]
 latest=next(r for r in json.loads((WORKSPACE/'betawise/research/abi-audit/rom-inventory.json').read_text()) if r['name']=='neo_3_15')
 raw=(WORKSPACE/latest['path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==latest['sha256']
 # Reconstruct the reviewed A-line handler from its exact dispatcher signature.
 import re
 m,=list(re.finditer(rb'\x20\x6f\x00\x02\x30\x10\x02\x80\x00\x00\x07\xfc\x41\xf9',raw))
 latest=dict(latest,handler=latest['base']+m.start(),raster_export=latest['targets'][19]);records.append(latest)
 (out/'entry.s').write_text('.text\n.global probe\nprobe:\n rts\n')
 discovery.run(['m68k-linux-gnu-as','-m68000',out/'entry.s','-o',out/'entry.o'])
 for r in records:
  if selected and r['name']not in selected:continue
  raw=(WORKSPACE/r['path']).read_bytes()
  assert hashlib.sha256(raw).hexdigest()==r['sha256']
  profile=PROFILES[r['name']]
  # Seed each native file checker at its own reviewed buffer/record base.
  checker=bytes.fromhex('48e71f3a287c')+profile['entry'].to_bytes(4,'big')+bytes.fromhex('2a3c')+profile['buffer'].to_bytes(4,'big')
  assert checker in raw
  font=profile['font']-r['base'];assert raw[font:font+3]==bytes.fromhex('10060c')
  bitmap=int.from_bytes(raw[font+12:font+16],'big')-r['base']
  assert raw[bitmap+65*12:bitmap+66*12]==bytes.fromhex('f8444444f8000f0000000f00')
  def probe(blob,vector,label):
   s=(HERE/'characterize-text.lua.in').read_text()
   raw=(WORKSPACE/r['path']).read_bytes()
   headers=[m.start()for m in re.finditer(bytes.fromhex('c0ffeead'),raw)if raw[m.start()+24:m.start()+31]==b'System\0']
   header,=headers
   table=int.from_bytes(raw[vector-r['base']+14:vector-r['base']+18],'big')
   init=int.from_bytes(raw[table-r['base']+175*4:table-r['base']+175*4+4],'big')
   body=raw[init-r['base']:init-r['base']+0x600]
   deferred,=list(re.finditer(b'(?:'+bytes.fromhex('08050001')+b'|'+bytes.fromhex('083700010801')+b')'+bytes.fromhex('6600')+b'..'+bytes.fromhex('2f0c4eb9')+b'(.{4})',body,re.S))
   layout_init=int.from_bytes(deferred[1],'big')
   values=dict(PROFILES[label],init_target=init,layout_init=layout_init,name=label,handler=vector,repo=WORKSPACE/'betawise',output=out/(label+'.json'),system_header=r['base']+header,system_pointer=0xe0a if label=='neo_3_15' else 0xde6)
   for k,v in values.items():s=s.replace('@'+k.upper()+'@',str(v))
   assert '@'not in s;return s
  discovery.mame(out,out/'entry.o',[r],probe_script=probe,entry='probe',probe_kind='text')
  result=json.loads((out/(r['name']+'.json')).read_text())
  count=load('expectations','text-expectations.py').validate(result)
  for item in result.get('timings',[]):print('MEASURE '+r['name']+' '+str(item),flush=True)
  print('PASS '+r['name']+': '+str(count)+' exact expected results, including full LCD region/boundary checks',flush=True)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path);p.add_argument('--rom',action='append',choices=list(PROFILES));args=p.parse_args()
 if args.output:args.output.mkdir(parents=True,exist_ok=True);execute(args.output.resolve(),args.rom)
 else:
  with tempfile.TemporaryDirectory(prefix='neo-text-diff-')as tmp:execute(Path(tmp),args.rom)

if __name__=='__main__':main()
