"""Compare every original NumPy proposal/score/decision with the native port."""
import argparse
from array import array
import collections
import hashlib
import json
from pathlib import Path
import struct
import sys
import time
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import full_search
import numpy as np
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('elf',type=Path,help='checked ordinary-placement ELF with its .map')
parser.add_argument('output',type=Path,help='fresh validation output directory')
parser.add_argument('--historical',action='store_true',help='also require the recorded historical Extra winner')
args=parser.parse_args()
BASE=args.elf.resolve()
OUT=args.output.resolve();OUT.mkdir(parents=True,exist_ok=False)
original=(HERE/'experiment.py').read_text().split('# Deterministic stochastic local search;',1)[0]
original=original.replace("P = ROOT / 'applets/MicroPython/build/extra/MicroPython.elf'",f'P = pathlib.Path({str(BASE)!r})')
# The retained script was later corrected/rescored; reconstruct its original
# ranking rule, documented in README.md, before validating the original run.
original=original.replace('rom=oldrom+packing+delta_calls-4*removed','rom=oldrom+packing+delta_calls-8*removed')
ns={'__file__':str(HERE/'experiment.py')};exec(compile(original,str(HERE/'experiment.py'),'exec'),ns)
model=full_search.Model.from_elf(BASE)
assert model.sections==ns['sections']
assert model.calls==ns['calls']
assert model.hard==[tuple(row[:4]) for row in ns['hard']]
assert model.original_slots==ns['original_slots'] and model.other_slots==ns['other_slots']
# Verify distribution buffering across mixed random/scalar/vector operations.
a=full_search.PCG64();b=np.random.default_rng(20261129)
for index in range(20000):
 if index%3==0:assert a.random()==b.random(),index
 elif index%3==1:assert a.integer(1,1418)==b.integers(1,1418),index
 else:assert [a.integer(0,17),a.integer(0,17)]==b.integers(0,17,size=2).tolist(),index
print('PASS model extraction and 20,000 mixed RNG operations',flush=True)
N=len(model.sections);adj=[collections.Counter() for _ in range(N)]
for a,b in zip(ns['aa'],ns['bb']):
 if a!=b:adj[a][int(b)]+=1;adj[b][int(a)]+=1
for a,b,*_ in ns['hard']:
 if a!=b:adj[a][b]+=100;adj[b][a]+=100
remaining=set(range(1,N));graph=[0]
while remaining:
 near=collections.Counter()
 for a in graph[-8:]:
  for b,w in adj[a].items():
   if b in remaining:near[b]+=w
 b=min(remaining,key=lambda x:(-near[x],-sum(adj[x].values()),x))
 graph.append(b);remaining.remove(b)
assert graph==model.graph_order()
def digest():
 h=hashlib.sha256()
 def update(run,step,proposal,value,accepted,score,best):
  packed=array('i',proposal)
  if sys.byteorder!='little':packed.byteswap()
  h.update(packed.tobytes());h.update(struct.pack('<iiq?qq',run,step,value,accepted,score,best))
 return h,update
reference_hash,record=digest();rng=np.random.default_rng(20261129)
best=list(range(N));bestscore=ns['evaluate'](best);summaries=[];started=time.perf_counter()
for run,start in enumerate([list(range(N)),graph,list(range(N))]):
 order=start.copy();score=ns['evaluate'](order)
 for step in range(22000):
  proposal=order.copy()
  if rng.random()<.7:
   a=int(rng.integers(1,N));b=int(rng.integers(1,N))
   if rng.random()<.5 and adj[order[a]]:
    peer=int(rng.choice(list(adj[order[a]])));b=max(1,order.index(peer))
   proposal.insert(b,proposal.pop(a))
  else:
   a,b=sorted(rng.integers(1,N,size=2));proposal[a:b+1]=reversed(proposal[a:b+1])
  value=ns['evaluate'](proposal);temp=max(1,80*(1-step/22000))
  accepted=value<score or (value-score<1000 and rng.random()<np.exp(min(0,(score-value)/temp)))
  if accepted:order,score=proposal,value
  if score<bestscore:best,bestscore=order.copy(),score
  record(run,step,proposal,value,accepted,score,bestscore)
 summaries.append(dict(run=run,score=int(score),best_score=int(bestscore)))
 print('Reference run',run,'complete',flush=True)
reference_seconds=time.perf_counter()-started
native_hash,record_native=digest();scorer=full_search.Scorer(model)
try:
 for order in [list(range(N)),graph,best]:assert scorer(order)==ns['evaluate'](order)==model.score(order)
 native_best,native_report=full_search.search(model,scorer,record_native)
finally:scorer.close()
assert native_hash.hexdigest()==reference_hash.hexdigest(),(native_hash.hexdigest(),reference_hash.hexdigest())
assert native_best==best and native_report['runs']==summaries
saved=json.loads((HERE/'original-port/historical-order.json').read_text())
historical_equal=[(s['start'],s['name']) for s in saved]==[(model.sections[index]['start'],model.sections[index]['name']) for index in best]
if args.historical:assert historical_equal
report=dict(model_sections=N,reference_seconds=reference_seconds,native_seconds=native_report['search_seconds'],trace_sha256=native_hash.hexdigest(),runs=summaries,all_66000_proposals_scores_decisions_equal=True,historical_winner_equal=historical_equal)
(OUT/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
(OUT/'winner.json').write_text(json.dumps([model.sections[index] for index in best],indent=2)+'\n')
print('PASS',json.dumps(report),flush=True)
