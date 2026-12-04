#!/usr/bin/env python3
"""Compare cold ELF decoding and unique-render variants on frozen real inputs."""
import argparse,hashlib,json,sys,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('tools');p.add_argument('inputs');p.add_argument('output');a=p.parse_args()
sys.path.insert(0,str(Path(a.tools).resolve()))
import elf_reader,relative_calls as adapter,rtl_hints,a5_cleanup,asm_liveness,post_cleanup,render_cache
root=Path(a.inputs);manifest=json.loads((root/'manifest.json').read_text())

def canonical(image):
 symbol=lambda s:(s.key,s.name,s.value,s.section,s.kind)
 return dict(sections=dict(image.sections),header=dict(image.header),headers=[dict(s)for s in image.section_headers],
  symbols=[symbol(s)for s in image.symbols],all_symbols=[symbol(s)for s in image.all_symbols],values=dict(image.values),
  groups=[(target,[(r.offset,r.kind,symbol(r.symbol),r.addend)for r in group])for target,group in image.relocation_groups])

def sha(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
elfs=[];render=[]
for row in manifest:
 if row['kind']!='elf':continue
 data=Path(row['file']).read_bytes();start=time.perf_counter()
 for _ in range(3):image=elf_reader.Image.from_bytes(data)
 elapsed=time.perf_counter()-start
 elfs.append(dict(source=row['source'],seconds=elapsed,hash=sha(canonical(image))))
records_path=root/'records.json'
if not records_path.exists():
 records=[]
 for row in manifest:
  if row['kind']!='asm':continue
  source,_=rtl_hints.strip_debug(Path(row['file']).read_text())
  record=adapter.make_record(source,Path(row['source'].removesuffix('.original.s')))
  record.update(input_sha256=hashlib.sha256(source.encode()).hexdigest(),asm_allowed=['%a0','%a1'])
  records.append(record)
 records_path.write_text(json.dumps(records))
records=json.loads(records_path.read_text())
with render_cache.scope():
 for record in records:
  labels=[s['label']for s in record['sites']]
  variants=[(set(labels),set()),(set(),set()),(set(labels[::2]),set(labels[1::2]))]
  start=time.perf_counter();checks=[]
  for disabled,rom in variants:
   text=adapter._render_uncached(record,disabled,rom)
   reports=[table.get(record['object'])for table in (a5_cleanup.REPORTS,asm_liveness.REPORTS,post_cleanup.REPORTS)]
   checks.append(sha([text,reports]))
  elapsed=time.perf_counter()-start
  render.append(dict(source=record['object'],seconds=elapsed,sites=len(labels),hashes=checks))
Path(a.output).write_text(json.dumps(dict(elf=elfs,render=render),indent=2)+'\n')
print('ELF',sum(r['seconds']for r in elfs),'RENDER',sum(r['seconds']for r in render),flush=True)
