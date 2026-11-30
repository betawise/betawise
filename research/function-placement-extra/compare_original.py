"""Freeze an existing build and compare objects/full/full in fresh processes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('source',type=Path,help='existing object-mode ELF with .calls.json and compiler records')
parser.add_argument('output',type=Path,help='fresh comparison directory')
parser.add_argument('--sdk',type=Path,default=ROOT,help='matching SDK root containing os3k/')
args=parser.parse_args()
OUT=args.output.resolve()
FROZEN=OUT/'frozen'
if FROZEN.exists():raise SystemExit('Preserve results; use a fresh output directory')
FROZEN.mkdir(parents=True)
shutil.copytree(ROOT/'tools',FROZEN/'tools',ignore=shutil.ignore_patterns('__pycache__'))
(FROZEN/'sdk/os3k').mkdir(parents=True)
for name in ['os3k.lds','fixups.py']:
 shutil.copy2(args.sdk/'os3k'/name,FROZEN/'sdk/os3k'/name)
source=args.source.resolve()
record=json.loads(Path(str(source)+'.calls.json').read_text());argv=record['invocation'].copy()
for index,arg in enumerate(argv):
 path=Path(record['cwd'])/arg
 if arg.endswith(('.o','.a')) and path.is_file():
  target=FROZEN/'inputs'/str(index)/path.name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target);argv[index]=str(target)
argv[argv.index('-T')+1]=str(FROZEN/'sdk/os3k/os3k.lds')
record['invocation']=argv
frozen_source=FROZEN/'MicroPython.elf';shutil.copy2(source,frozen_source)
Path(str(frozen_source)+'.calls.json').write_text(json.dumps(record)+'\n')
GUARD='''import builtins,runpy,sys
original=builtins.__import__
def guarded(name,*args,**kwargs):
    if name.split(".")[0]=="numpy":raise AssertionError("NumPy imported")
    return original(name,*args,**kwargs)
builtins.__import__=guarded
script=sys.argv.pop(1);sys.argv[0]=script
runpy.run_path(script,run_name="__main__")
assert "numpy" not in sys.modules
'''
rows=[]
for name,mode in [('objects','objects'),('full','full'),('repeat','full')]:
 folder=OUT/name;folder.mkdir(parents=True)
 output=folder/'MicroPython.elf'
 env=dict(os.environ,SECTION_ORDER_TOOLS=str(FROZEN/'tools'),SECTION_ORDER_SDK=str(FROZEN/'sdk'))
 env.pop('OS3K_ORDER_SEED',None);env.pop('ORDER_ASM_CACHE',None)
 cmd=[sys.executable,'-c',GUARD,str(HERE/'bench_original.py'),str(frozen_source),str(output),'--mode',mode]
 if mode=='full':cmd+=['--forbid-layout-hints']
 print('Building',name,flush=True)
 with (folder/'build.log').open('w') as log:subprocess.run(cmd,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
 row=json.loads(output.with_suffix('.summary.json').read_text());row['case']=name
 assert row['fast_layout']['accepted']
 if mode=='full':
  assert row['original_search']['proposals']==66000
  assert row['original_search']['algorithm']=='original-three-restart'
  assert not row['fast_layout']['pc_islands']['PIC_retry']
 rows.append(row);(OUT/'results.json').write_text(json.dumps(rows,indent=2)+'\n')
 print(name,row['sizes'],round(row['wall_seconds'],3),round(row['profile']['package']['inclusive_cpu_seconds'],3),flush=True)
assert rows[1]['image_sha256']==rows[2]['image_sha256']
assert rows[1]['original_search']['runs']==rows[2]['original_search']['runs']
assert all(row['inputs']==rows[0]['inputs'] and row['tools']==rows[0]['tools'] for row in rows)
print('PASS matching inputs/tools, no NumPy/layout hints, deterministic repeat',flush=True)
print('Measured savings:',rows[1]['original_search']['savings'],flush=True)
