#!/usr/bin/env python3
"""Calibrate scorer packing/native costs without a clock around every call."""
import argparse,ctypes,json,sys,time
from array import array
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('tools');p.add_argument('elf');p.add_argument('output');a=p.parse_args()
sys.path.insert(0,str(Path(a.tools).resolve()))
import full_search
model=full_search.Model.from_elf(Path(a.elf));orders=[list(range(len(model.sections))),model.graph_order()]
orders+=[orders[0][0:1]+orders[0][:0:-1]]
n=12000;result={}
with full_search.native_scope():
 scorer=full_search.Scorer(model)
 try:
  packed=[array('i',order)for order in orders];pointers=[scorer.order_type.from_buffer(v)for v in packed]
  expected=[scorer(order)for order in orders]
  t=time.process_time()
  for i in range(n):buf=array('i',orders[i%len(orders)])
  result['packing_cpu']=time.process_time()-t
  t=time.process_time();checksum=0
  for i in range(n):
   index=i%len(orders);value=scorer.function(pointers[index],len(orders[index]),*scorer.arguments)
   assert value==expected[index];checksum+=value
  result['prepacked_native_cpu']=time.process_time()-t
  t=time.process_time();control=0
  for i in range(n):
   index=i%len(orders);value=scorer(orders[index]);assert value==expected[index];control+=value
  result['full_cpu']=time.process_time()-t;assert control==checksum
 finally:scorer.close()
result.update(evaluations=n,sections=len(model.sections),call_rows=len(model.call_rows))
Path(a.output).write_text(json.dumps(result,indent=2)+'\n');print(result)
