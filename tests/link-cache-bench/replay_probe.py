#!/usr/bin/env python3
"""Measure small analysis prototypes on the exact captured render sequence."""
import argparse,hashlib,inspect,json,sys,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('tools');p.add_argument('capture');p.add_argument('output');p.add_argument('--prototype',action='store_true');a=p.parse_args()
sys.path.insert(0,str(Path(a.tools).resolve()))
import relative_calls as adapter,assembly_analysis as analysis,render_cache
if a.prototype:
 source=inspect.getsource(analysis.context.__wrapped__)
 source=source.replace('''        for j in range(entry + 1, end):
            scopes[j] = (entry + 1, end)''','''        scope = (entry + 1, end)
        for j in range(entry + 1, end):
            scopes[j] = scope''')
 namespace=vars(analysis).copy();exec(compile(source,'<shared-scope-tuples>','exec'),namespace);analysis.context=namespace['context']
 source=inspect.getsource(analysis.flags_dead);start=source.index('    for i, line in enumerate(lines):');end=source.index('    for index in query_lines:',start)
 block=source[start:end];source=source[:start]+'    if tokens:\n'+''.join('    '+line if line.strip()else line for line in block.splitlines(True))+source[end:]
 namespace=vars(analysis).copy();exec(compile(source,'<explicit-flags-queries>','exec'),namespace);analysis.flags_dead=namespace['flags_dead']
data=json.loads(Path(a.capture).read_text());records={k:json.loads(v)for k,v in data['records'].items()};cpu=0.
with render_cache.scope():
 for i,case in enumerate(data['cases']):
  record=records[case['record']];t=time.process_time();text=adapter._render_uncached(record,set(case['disabled']),set(case['rom']));cpu+=time.process_time()-t
  assert hashlib.sha256(text.encode()).hexdigest()==case['text_sha256'],('text',i)
  reports=[m.REPORTS.get(record['object'])for m in (adapter.a5_cleanup,adapter.asm_liveness,adapter.post_cleanup)]
  assert hashlib.sha256(json.dumps(reports,sort_keys=True).encode()).hexdigest()==case['reports_sha256'],('reports',i)
Path(a.output).write_text(json.dumps(dict(prototype=a.prototype,cpu=cpu,cases=len(data['cases'])))+'\n')
print('prototype',a.prototype,'CPU',cpu,'all hashes identical',flush=True)
