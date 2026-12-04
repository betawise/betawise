#!/usr/bin/env python3
"""Alternate implementation order per image, recording wall and CPU totals."""
import argparse,json,subprocess,sys
from pathlib import Path
from inputs import experiment
from run import requests
p=argparse.ArgumentParser();p.add_argument('before');p.add_argument('after');a=p.parse_args()
m=experiment();b=m.BUILD;source=m.verify()
inputs={str(p):m.sha(p)for p in m.WORK.rglob('*')if p.is_file()and p.suffix in {'.o','.a'}}
rows=[];fields=['image_sha256','elf_sha256','selected','selected_sections','order_sha256','candidates']
for i,image,request in requests():
 pair={}
 for stage in ([a.before,a.after]if i%2==0 else[a.after,a.before]):
  out=b/'paired-stages'/f'{i:02}'/stage/'output.elf';summary=Path(str(out)+'.bench.json')
  if not summary.exists():
   subprocess.run([sys.executable,str(Path(__file__).with_name('worker.py')),str(b/'stages'/stage),str(request),str(out)],env=m.environment('on'),check=True)
  pair[stage]=json.loads(summary.read_text())
 for field in fields:assert pair[a.before][field]==pair[a.after][field],(image,field)
 rows.append(dict(image=image,before=pair[a.before],after=pair[a.after]))
 print(image,pair[a.before]['seconds'],pair[a.after]['seconds'],'identical',flush=True)
assert m.verify()==source
assert all(m.sha(Path(p))==sha for p,sha in inputs.items())
(b/'paired-stages.json').write_text(json.dumps(rows,indent=2)+'\n')
for metric in ['seconds','cpu_seconds']:
 print('TOTAL',metric,sum(r['before'][metric]for r in rows),sum(r['after'][metric]for r in rows),flush=True)
