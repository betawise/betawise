#!/usr/bin/env python3
"""One cold-output package invocation, with optional live CPU profiling."""
import argparse
from contextlib import nullcontext
import cProfile
import hashlib
import importlib
import json
import os
from pathlib import Path
import pstats
import resource
import subprocess
import sys
import threading
import time
from collections import Counter

p=argparse.ArgumentParser()
p.add_argument('tools');p.add_argument('request');p.add_argument('output');p.add_argument('--profile',action='store_true')
a=p.parse_args();request=json.loads(Path(a.request).read_text());output=Path(a.output).resolve()
output.parent.mkdir(parents=True,exist_ok=True)
# A resumed, interrupted worker must not accidentally supply a saved winner.
for artifact in output.parent.glob(output.stem+'.*'):
 if artifact.is_file():artifact.unlink()
tools=Path(a.tools).resolve()
os.chdir(request['cwd']);sys.path.insert(0,str(tools))
import relative_calls as adapter
adapter.ROOT=Path(request['root']);adapter.REGISTRY=adapter.ROOT/'.relative-calls'
args=list(request['invocation']);args[args.index('-o')+1]=str(output)
processes=Counter();seconds=Counter();samples=Counter();done=threading.Event();main=threading.get_ident()
if a.profile:
 old=subprocess.Popen
 class Observed(old):
  def __init__(self,args,*pos,**kw):
   self.label=Path(str(args[0])).name+(' '+str(args[1]) if len(args)>1 and str(args[0]).endswith('ar') else '')
   self.tick=time.perf_counter();self.recorded=False
   super().__init__(args,*pos,**kw);processes[self.label]+=1
  def wait(self,*pos,**kw):
   result=super().wait(*pos,**kw)
   if not self.recorded:
    seconds[self.label]+=time.perf_counter()-self.tick;self.recorded=True
   return result
 subprocess.Popen=Observed
 def sample():
  while not done.wait(.02):
   frame=sys._current_frames().get(main)
   stack=[]
   while frame:
    filename=frame.f_code.co_filename
    if Path(filename).parent == tools:stack.append(Path(filename).name+':'+frame.f_code.co_name)
    frame=frame.f_back
   samples[';'.join(reversed(stack))]+=1
 thread=threading.Thread(target=sample,daemon=True);thread.start()
prof=cProfile.Profile() if a.profile else None
cache=importlib.import_module('link_cache') if (tools/'link_cache.py').exists() else None
with cache.scope() if cache else nullcontext() as state:
 cpu_start=time.process_time();children_start=resource.getrusage(resource.RUSAGE_CHILDREN)
 start=time.perf_counter()
 if prof:prof.enable()
 result=adapter.package(args)
 if prof:prof.disable()
 elapsed=time.perf_counter()-start
 self_cpu=time.process_time()-cpu_start
 children_end=resource.getrusage(resource.RUSAGE_CHILDREN)
 child_cpu=(children_end.ru_utime+children_end.ru_stime)-(children_start.ru_utime+children_start.ru_stime)
 stats=dict(state.stats) if state else {}
done.set()
if a.profile:thread.join()
assert result==0,result
report=json.loads(Path(str(output)+'.calls.json').read_text())
selection=report.get('layout_selection',{})
summary=dict(seconds=elapsed,self_cpu_seconds=self_cpu,child_cpu_seconds=child_cpu,cpu_seconds=self_cpu+child_cpu,cache=stats,peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=='darwin' else 1024),elf_cache=report.get('elf_cache',{}),elf_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
 image_sha256=hashlib.sha256(output.with_suffix('.OS3KApp').read_bytes()).hexdigest(),
 selected=selection.get('selected'),selected_sections=selection.get('selected_sections'),
 order_sha256=report.get('original_search',{}).get('order_sha256'),
 candidates=[{k:v for k,v in row.items() if k!='seconds'}for row in selection.get('candidates',[])])
if prof:
 stats=pstats.Stats(prof)
 rows=[dict(file=Path(f).name,line=l,function=n,self_seconds=v[2],cumulative_seconds=v[3],calls=v[1]) for (f,l,n),v in stats.stats.items()]
 summary['profile']=dict(processes=dict(processes),process_seconds=dict(seconds),samples=samples.most_common(20),
  tools=sorted([dict(file=Path(f).name,line=l,function=n,self_seconds=v[2],cumulative_seconds=v[3],calls=v[1]) for (f,l,n),v in stats.stats.items() if Path(f).parent == tools],key=lambda r:r['cumulative_seconds'],reverse=True)[:40],
  self=sorted(rows,key=lambda r:r['self_seconds'],reverse=True)[:25],cumulative=sorted(rows,key=lambda r:r['cumulative_seconds'],reverse=True)[:25])
if prof:
 summary['profile']['call_graph']=[dict(file=f,line=l,function=n,calls=v[1],self_seconds=v[2],cumulative_seconds=v[3],
  callers=[dict(file=key[0],line=key[1],function=key[2],stats=value)for key,value in v[4].items()])
  for (f,l,n),v in stats.stats.items()]
Path(str(output)+'.bench.json').write_text(json.dumps(summary,indent=2)+'\n')
print(output.name,round(elapsed,3),stats if not prof else 'profile',flush=True)
