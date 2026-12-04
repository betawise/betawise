#!/usr/bin/env python3
"""Measure cumulative implementations on identical once-compiled inputs."""
import argparse
import ast
import json
from pathlib import Path
import subprocess
import sys
from inputs import experiment
from run import requests

m=experiment();b=m.BUILD
p=argparse.ArgumentParser();p.add_argument('stage');p.add_argument('--reference',default='0-baseline');a=p.parse_args()
tools=m.WORK/'tools' if a.stage=='0-baseline' else b/'stages'/a.stage
if a.stage!='0-baseline':
 for name in ['chain_layout.py','search_score.c']:
  assert (tools/name).read_bytes()==(m.WORK/'tools'/name).read_bytes(),name
 def policy(folder):
  nodes=ast.parse((folder/'full_search.py').read_text()).body
  return [ast.dump(n,include_attributes=False)for n in nodes if isinstance(n,(ast.ClassDef,ast.FunctionDef))and n.name in {'PCG64','Model','search'}]
 assert policy(tools)==policy(m.WORK/'tools'),'search policy changed'
source=m.verify();inputs={str(p):m.sha(p)for p in m.WORK.rglob('*')if p.is_file()and p.suffix in {'.o','.a'}}
rows=[]
fields=['image_sha256','elf_sha256','selected','selected_sections','order_sha256','candidates']
for i,image,request in requests():
 target=b/'measurements'/a.stage/f'{i:02}'/'output.elf'
 result=Path(str(target)+'.bench.json')
 if not result.exists():
  env=m.environment('on');env['OS3K_LINK_CACHE']='1'
  subprocess.run([sys.executable,str(Path(__file__).with_name('worker.py')),str(tools),str(request),str(target)],env=env,check=True)
 r=json.loads(result.read_text())
 if a.stage!=a.reference:
  old=json.loads((b/'measurements'/a.reference/f'{i:02}'/'output.elf.bench.json').read_text())
  for field in fields:assert old[field]==r[field],(a.stage,image,field)
 rows.append(dict(image=image,**r))
 print(a.stage,image,round(r['seconds'],3),'identical' if a.stage!=a.reference else 'baseline',flush=True)
assert m.verify()==source
assert all(m.sha(Path(p))==sha for p,sha in inputs.items())
(b/(a.stage+'.json')).write_text(json.dumps(rows,indent=2)+'\n')
print('TOTAL',a.stage,sum(r['seconds']for r in rows),flush=True)
