#!/usr/bin/env python3
"""Diagnostic nested CPU spans and exact unique-render replay inputs."""
import argparse,functools,hashlib,importlib,json,os,runpy,sys,time
from collections import defaultdict
from pathlib import Path

p=argparse.ArgumentParser();p.add_argument('tools');p.add_argument('request');p.add_argument('output');a=p.parse_args()
tools=Path(a.tools).resolve();output=Path(a.output).resolve();request=json.loads(Path(a.request).read_text())
os.chdir(request['cwd']);sys.path.insert(0,str(tools))
import relative_calls as adapter
stack=[];totals=defaultdict(lambda:dict(calls=0,cpu=0.,exclusive_cpu=0.,wall=0.));cases=[];records={};case=None

def measure(label, fn):
 @functools.wraps(fn)
 def wrapped(*args,**kwargs):
  global case
  parent=case
  is_render=label=='render.unique'
  if is_render:
   record,disabled,*rest=args;rom=rest[0]if rest else kwargs.get('rom_labels',())
   raw=json.dumps(record,sort_keys=True,separators=(',',':'));key=hashlib.sha256(raw.encode()).hexdigest();records.setdefault(key,raw)
   labels={s['label']for s in record['sites']}
   case=dict(record=key,disabled=sorted(labels.intersection(disabled)),rom=sorted(labels.intersection(rom)),spans={})
  frame=dict(cpu=time.process_time(),wall=time.perf_counter(),child=0.)
  stack.append(frame)
  try:return_value=fn(*args,**kwargs)
  finally:
   cpu=time.process_time()-frame['cpu'];wall=time.perf_counter()-frame['wall'];stack.pop()
   if stack:stack[-1]['child']+=cpu
   row=totals[label];row['calls']+=1;row['cpu']+=cpu;row['wall']+=wall;row['exclusive_cpu']+=cpu-frame['child']
   if case is not None:
    sub=case['spans'].setdefault(label,dict(calls=0,cpu=0.,exclusive_cpu=0.))
    sub['calls']+=1;sub['cpu']+=cpu;sub['exclusive_cpu']+=cpu-frame['child']
  if is_render:
   reports=[m.REPORTS.get(record['object'])for m in (adapter.a5_cleanup,adapter.asm_liveness,adapter.post_cleanup)]
   case['text_sha256']=hashlib.sha256(return_value.encode()).hexdigest()
   case['reports_sha256']=hashlib.sha256(json.dumps(reports,sort_keys=True).encode()).hexdigest();cases.append(case);case=parent
  return return_value
 for name in ('cache_clear','cache_info','cache_parameters'):
  if hasattr(fn,name):setattr(wrapped,name,getattr(fn,name))
 return wrapped

specs={
 'relative_calls':{'package':'package','_render_uncached':'render.unique','_substitute':'render.tokens','compile_record':'assembly.compile','cleanup_stats':'reports.live'},
 'a5_cleanup':{'transform':'a5.total','_function':'a5.proof'},
 'asm_liveness':{'transform':'scratch.total'},
 'post_cleanup':{'transform':'post.total','forward':'post.forward','fold_memory':'post.fold','remove_tst':'post.tst','nodes':'post.nodes'},
 'assembly_analysis':{'context':'analysis.context','register_dead':'proof.register','flags_dead':'proof.flags'},
 'operand_folding':{'candidate':'fold.candidate'},
 'object_order':{'describe':'providers.describe','resolution_providers':'providers.map'},
 'got_addends':{'mark':'got.mark','repair':'got.repair'},
 'full_search':{'search':'search.original'},
 'chain_layout':{'candidates':'search.cluster-refine'},
 'link_cache':{'members':'archive.members'},
 'pc_islands':{'plan':'islands.plan'},
}
for module,functions in specs.items():
 obj=importlib.import_module(module)
 for name,label in functions.items():setattr(obj,name,measure(label,getattr(obj,name)))
# Package imports repair under an alias.
import image_package,got_addends
image_package.repair_got_addends=got_addends.repair
# Split the existing ctypes scorer call without changing its inputs or result.
from array import array
import ctypes,full_search

def split_score(self, order):
 t0=time.process_time_ns()
 packed=array('i',order)
 t1=time.process_time_ns()
 kind=self.order_type if len(packed)==len(self.model.sections) else ctypes.c_int32*len(packed)
 pointer=kind.from_buffer(packed)
 t2=time.process_time_ns()
 value=self.function(pointer,len(order),*self.arguments)
 t3=time.process_time_ns()
 for label,delta in [('score.pack',t1-t0),('score.pointer',t2-t1),('score.native',t3-t2)]:
  row=totals[label];row['calls']+=1;row['cpu']+=delta/1e9;row['exclusive_cpu']+=delta/1e9
 return value
full_search.Scorer.__call__=split_score
summary=output.with_suffix('.deep.json');summary.parent.mkdir(parents=True,exist_ok=True)
sys.argv=[str(Path(__file__).with_name('worker.py')),str(tools),str(Path(a.request).resolve()),str(output)]
# request was relative to the original CWD; use its serialized absolute path.
request_path=output.with_suffix('.request.json');request_path.write_text(json.dumps(request));sys.argv[2]=str(request_path)
runpy.run_path(str(Path(__file__).with_name('worker.py')),run_name='__main__')
summary.write_text(json.dumps(dict(spans=totals,records=records,cases=cases),indent=2)+'\n')
print('Saved',len(cases),'unique render invocations; diagnostic CPU spans only',flush=True)
