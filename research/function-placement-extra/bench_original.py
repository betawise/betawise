"""Checked original-search replay with fresh internally built baseline."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import profile_original as rebuild
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path)
p.add_argument('--forbid-layout-hints',action='store_true')
p.add_argument('--mode',choices=['objects','full'],default='full');args=p.parse_args()
source=args.source.resolve();output=args.output.resolve();output.parent.mkdir(parents=True,exist_ok=True)
record=json.loads(Path(str(source)+'.calls.json').read_text());invocation=record['invocation'].copy();invocation[invocation.index('-o')+1]=str(output)
os.chdir(record['cwd'])
os.environ.update(OS3K_OPTIMIZE=args.mode,OS3K_INTERNAL_ORDERS='1',OS3K_LAYOUT_SOLVER='1',OS3K_PACKAGE_SOLVER='1',OS3K_PC_ISLANDS='1')
os.environ.pop('OS3K_ORDER_SEED',None);os.environ.pop('ORDER_ASM_CACHE',None)
if args.forbid_layout_hints:os.environ['OS3K_ORDER_SEED']=str(output.parent/'must-not-be-read.json')
inputs={str(Path(arg).resolve()):hashlib.sha256(Path(arg).read_bytes()).hexdigest() for arg in invocation if arg.endswith(('.o','.a','.lds')) and Path(arg).is_file()}
# Retained Extra objects use the zero-terminated SDK; metadata identifies it.
def delta(values,got):
 floor=0 if '__os3k_fixups_end' in values or values.get('__os3k_direct_entry',0) else 4
 return max(got,floor)-max(values['__os3k_got_size'],floor)
rebuild.order_solver.got_storage_delta=delta
# Current bounded packager also supports the frozen legacy test SDK in replay.
import image_package,struct
if 'LONG(0)' in (rebuild.adapter.ROOT/'os3k/os3k.lds').read_text():
 original_packager=image_package.package_image
 # Load an isolated source copy to retain the legacy terminator in this replay.
 text=Path(image_package.__file__).read_text().replace('for offset in offsets))','for offset in [*offsets,0]))')
 namespace=dict(__name__='legacy_replay');exec(compile(text,str(image_package.__file__),'exec'),namespace)
 image_package.package_image=namespace['package_image']
profile=rebuild.install_profile();start=time.perf_counter();status=rebuild.adapter.package(invocation)
assert status==0,status
assert all(hashlib.sha256(Path(path).read_bytes()).hexdigest()==sha for path,sha in inputs.items())
report=json.loads(Path(str(output)+'.calls.json').read_text())
summary=dict(wall_seconds=time.perf_counter()-start,profile=profile,sizes=rebuild.pc_islands.sizes(rebuild.adapter.Image(output)),image_sha256=hashlib.sha256(output.with_suffix('.OS3KApp').read_bytes()).hexdigest(),fast_layout=report['fast_layout'],original_search=report.get('original_search'),inputs=inputs,tools={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(rebuild.adapter.__file__).parent.glob('*') if p.suffix in {'.py','.c'}})
output.with_suffix('.summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps({key:value for key,value in summary.items() if key not in ['profile','fast_layout','tools','inputs']},indent=2))
