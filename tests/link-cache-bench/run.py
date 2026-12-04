#!/usr/bin/env python3
"""Paired cold-output links of the once-compiled inputs; no saved order hints."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from inputs import experiment

HERE=Path(__file__).resolve().parent
m=experiment();BUILD=m.BUILD;WORK=m.WORK

def requests():
 rows=json.loads((m.ART/'on/sizes.json').read_text())
 result=[]
 for i,row in enumerate(rows):
  source=m.ART/'on'/row['image']
  report=json.loads(Path(str(source)+'.calls.json').read_text())
  request=dict(root=str(WORK),cwd=report['cwd'],invocation=report['invocation'],image=row['image'])
  path=BUILD/'requests'/f'{i:02}.json';path.parent.mkdir(exist_ok=True);path.write_text(json.dumps(request))
  result.append((i,row['image'],path))
 return result

def main():
 p=argparse.ArgumentParser();p.add_argument('--profile',action='store_true');a=p.parse_args()
 after=BUILD/'tools-after'
 if not after.exists():shutil.copytree(m.ROOT/'tools',after,ignore=shutil.ignore_patterns('__pycache__'))
 source_sha=m.verify()
 inputs={str(p):m.sha(p) for p in WORK.rglob('*') if p.is_file() and p.suffix in {'.o','.a'}}
 rows=[]
 for i,image,request in requests():
  if a.profile and not ('MicroPython/build/extra' in image or 'HelloWorld' in image or 'Terminal-Medium/' in image):continue
  pair={}
  for mode in (['before','after'] if i%2==0 else ['after','before']):
   target=BUILD/('profiles' if a.profile else 'paired')/f'{i:02}'/mode/'output.elf'
   if not Path(str(target)+'.bench.json').exists():
    tools=WORK/'tools' if mode=='before' else after
    command=[sys.executable,str(HERE/'worker.py'),str(tools),str(request),str(target)]
    if a.profile:command.append('--profile')
    env=m.environment('on');env['OS3K_LINK_CACHE']='0' if mode=='before' else '1'
    subprocess.run(command,check=True,env=env)
   pair[mode]=json.loads(Path(str(target)+'.bench.json').read_text())
  before,after_result=pair['before'],pair['after']
  for field in ['image_sha256','elf_sha256','selected','selected_sections','order_sha256','candidates']:
   assert before[field]==after_result[field],(image,field)
   if a.profile:
    for mode in ['before','after']:
     timed=json.loads((BUILD/'paired'/f'{i:02}'/mode/'output.elf.bench.json').read_text())
     assert pair[mode][field]==timed[field],(image,mode,field,'profile changed result')
  rows.append(dict(image=image,before=before['seconds'],after=after_result['seconds'],cache=after_result['cache']))
  print(image,round(before['seconds'],3),round(after_result['seconds'],3),'identical',flush=True)
 assert m.verify()==source_sha
 assert all(m.sha(Path(p))==sha for p,sha in inputs.items()), 'canonical inputs changed'
 (BUILD/('profiles-summary.json' if a.profile else 'paired-summary.json')).write_text(json.dumps(rows,indent=2)+'\n')
 print('TOTAL',sum(r['before']for r in rows),sum(r['after']for r in rows),flush=True)

if __name__=='__main__':main()
