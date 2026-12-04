#!/usr/bin/env python3
"""Isolated, output-checked lookup and search bookkeeping prototypes."""
import argparse,bisect,importlib.util,inspect,json,sys,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('tools');p.add_argument('elf');p.add_argument('output');p.add_argument('--parts',action='store_true');a=p.parse_args()
sys.path.insert(0,str(Path(a.tools).resolve()))
import full_search,chain_layout
from elf_reader import Image,R_68K_PC16,R_68K_GOT16O
elf=Path(a.elf);image=Image(elf);state=json.loads(Path(str(elf)+'.order.json').read_text())
intervals=[(g['start'],g['end'],g['id'])for g in state['groups']if g['end']>g['start']]
queries=[v for r in image.relocations if r.kind in {R_68K_PC16,R_68K_GOT16O}for v in (r.offset,r.target)]
queries+= [v for lo,hi,_ in intervals for v in [lo-1,lo,hi-1,hi]]
old=lambda address:next((key for lo,hi,key in intervals if lo<=address<hi),None)
ordered=sorted(intervals);starts=[x[0]for x in ordered]
assert all(first[1]<=second[0]for first,second in zip(ordered,ordered[1:])),'overlaps require original-order fallback'
def new(address):
 i=bisect.bisect_right(starts,address)-1
 return ordered[i][2]if i>=0 and address<ordered[i][1]else None
expected=[old(v)for v in queries];assert [new(v)for v in queries]==expected
lookup={}
for name,fn in [('linear',old),('indexed',new)]:
 start=time.process_time()
 for _ in range(3):assert [fn(v)for v in queries]==expected
 lookup[name]=time.process_time()-start

model=full_search.Model.from_elf(elf)
# Prototype the same candidates and exact rational ordering, not a new method.
source=inspect.getsource(chain_layout)
source=source.replace('positions={key:i for i,key in enumerate(order)}','''if positions is None:
                positions={key:i for i,key in enumerate(order)}''')
source=source.replace('for _ in range(rounds):\n        changed=False','positions=None\n    for _ in range(rounds):\n        changed=False')
source=source.replace('order,score=best,best_score;accepted+=1;changed=True','order,score=best,best_score;accepted+=1;changed=True;positions=None')
source=source.replace('''        def distance(order):''','''        members=set(chains[a]) | set(chains[b])
        local_calls=[c for c in model.calls if c['a'] in members and c['b'] in members]
        local_hard=[row for row in model.hard if row[0] in members and row[1] in members]
        def distance(order):''')
source=source.replace("for c in model.calls if c['a'] in pos and c['b'] in pos",'for c in local_calls')
source=source.replace('for a,b,off,toff in model.hard if a in pos and b in pos','for a,b,off,toff in local_hard')
class Ratio:
 __slots__=('numerator','denominator')
 def __init__(self,numerator,denominator):self.numerator=numerator;self.denominator=denominator
 def __neg__(self):return Ratio(-self.numerator,self.denominator)
 def __eq__(self,other):return self.numerator*other.denominator==other.numerator*self.denominator
 def __lt__(self,other):return self.numerator*other.denominator<other.numerator*self.denominator
namespace={};exec(compile(source,'<bookkeeping-prototype>','exec'),namespace);namespace['Fraction']=Ratio
results={}
with full_search.native_scope():
 for name,cluster,refine in [('baseline',chain_layout.cluster,chain_layout.refine),('prototype',namespace['cluster'],namespace['refine'])]:
  t=time.process_time();order,report=cluster(model);cluster_cpu=time.process_time()-t
  scorer=full_search.Scorer(model,ram_first=True)
  try:
   t=time.process_time();refined,refinement=refine(model,order,scorer);refine_cpu=time.process_time()-t
  finally:scorer.close()
  results[name]=dict(cluster_cpu=cluster_cpu,refine_cpu=refine_cpu,order=order,refined=refined,cluster_report=report,refine_report=refinement)
for field in ['order','refined','cluster_report','refine_report']:assert results['baseline'][field]==results['prototype'][field],field
parts={}
if a.parts:
 for name in ['baseline','local-edges','ratio','both']:
  text=inspect.getsource(chain_layout)
  if name in ['local-edges','both']:
   text=text.replace('        def distance(order):',"        members=set(chains[a]) | set(chains[b])\n        local_calls=[c for c in model.calls if c['a'] in members and c['b'] in members]\n        local_hard=[row for row in model.hard if row[0] in members and row[1] in members]\n        def distance(order):")
   text=text.replace("for c in model.calls if c['a'] in pos and c['b'] in pos",'for c in local_calls').replace('for a,b,off,toff in model.hard if a in pos and b in pos','for a,b,off,toff in local_hard')
  ns={};exec(compile(text,'<cluster-part>','exec'),ns)
  if name in ['ratio','both']:ns['Fraction']=Ratio
  start=time.process_time();order,report=ns['cluster'](model);parts[name]=time.process_time()-start
  assert order==results['baseline']['order'] and report==results['baseline']['cluster_report']
Path(a.output).write_text(json.dumps(dict(lookup=lookup,intervals=len(intervals),queries=len(queries),search=results,parts=parts),indent=2)+'\n')
print('lookup',lookup,'search',[(name,r['cluster_cpu'],r['refine_cpu'])for name,r in results.items()],flush=True)
