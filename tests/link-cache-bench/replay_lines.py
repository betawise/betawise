#!/usr/bin/env python3
"""Replay exact captured cache misses; line ranks are inclusive diagnostics."""
import argparse,collections,hashlib,importlib,json,linecache,sys,time,types
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('tools');p.add_argument('capture');p.add_argument('output');p.add_argument('--cases',type=int,default=3);a=p.parse_args()
tools=Path(a.tools).resolve();sys.path.insert(0,str(tools))
import relative_calls as adapter,render_cache
capture=json.loads(Path(a.capture).read_text());records={key:json.loads(value)for key,value in capture['records'].items()}
selected=set(sorted(range(len(capture['cases'])),key=lambda i:capture['cases'][i]['spans']['render.unique']['cpu'],reverse=True)[:a.cases])
functions={'relative_calls':['_render_uncached','_substitute'],'a5_cleanup':['_transform','_function'],
 'post_cleanup':['transform','forward','fold_memory','remove_tst','_nodes'],
 'assembly_analysis':['context','register_dead','flags_dead'],'operand_folding':['candidate']}
codes=set()
def add(code):
 codes.add(code)
 for child in code.co_consts:
  if isinstance(child,types.CodeType):add(child)
for module,names in functions.items():
 obj=importlib.import_module(module)
 for name in names:
  fn=getattr(obj,name);fn=getattr(fn,'__wrapped__',fn);add(fn.__code__)
active={};samples=collections.defaultdict(lambda:[0,0]);calls=collections.Counter()
def trace(frame,event,arg):
 if frame.f_code not in codes:return None
 key=id(frame);now=time.process_time_ns()
 if event=='call':calls[(frame.f_code.co_filename,frame.f_code.co_name)]+=1;active[key]=(now,None)
 elif event in {'line','return'}:
  previous=active.get(key)
  if previous and previous[1]is not None:
   row=samples[(frame.f_code.co_filename,frame.f_code.co_name,previous[1])];row[0]+=now-previous[0];row[1]+=1
  if event=='return':active.pop(key,None)
  else:active[key]=(now,frame.f_lineno)
 return trace
rows=[]
with render_cache.scope():
 for i,case in enumerate(capture['cases']):
  record=records[case['record']];start=time.process_time()
  if i in selected:sys.settrace(trace)
  try:text=adapter._render_uncached(record,set(case['disabled']),set(case['rom']))
  finally:sys.settrace(None)
  reports=[obj.REPORTS.get(record['object'])for obj in (adapter.a5_cleanup,adapter.asm_liveness,adapter.post_cleanup)]
  assert hashlib.sha256(text.encode()).hexdigest()==case['text_sha256'],('text',i)
  assert hashlib.sha256(json.dumps(reports,sort_keys=True).encode()).hexdigest()==case['reports_sha256'],('reports',i)
  rows.append(dict(index=i,source=record['object'],cpu=time.process_time()-start,traced=i in selected))
lines=[dict(file=str(Path(f).relative_to(tools)),function=n,line=l,cpu=v[0]/1e9,hits=v[1],source=linecache.getline(f,l).strip())for(f,n,l),v in samples.items()]
Path(a.output).write_text(json.dumps(dict(cases=rows,lines=sorted(lines,key=lambda r:r['cpu'],reverse=True)),indent=2)+'\n')
print('Replayed',len(rows),'exact render cases; line-profiled',len(selected),'heavy cases',flush=True)
