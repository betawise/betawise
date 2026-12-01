#!/usr/bin/env python3
"""Replay cached GCC13-16 differential cases without replacing past reports."""
import argparse,sys,json,hashlib,importlib.util
from collections import Counter
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('stage');p.add_argument('--review-only',action='store_true');a=p.parse_args()
HERE=Path(__file__).resolve().parent;corpus=HERE.parent/'rtl-corpus'
sys.path.insert(0,str(corpus));import executable as qualification
out=Path('/tmp/alphasmart-rtl-stages')/a.stage/'qemu-corpus'
for profile in qualification.PROFILES:
 for version in qualification.VERSIONS:
  for probe in (corpus/'probes').glob('*.c'):
   assert (corpus/'captures'/profile/version/probe.stem/'response.json.gz').exists()
# Preserve and verify the old frozen reader, then allow only additive group
# facts. New facts must also pass the independent architectural oracle below.
legacy_path=corpus/'baseline-reader.py'
spec=importlib.util.spec_from_file_location('pre_extensions',legacy_path)
legacy=importlib.util.module_from_spec(spec);spec.loader.exec_module(legacy)
old_hashes=json.loads((corpus/'expected-pre-extensions.json' if (corpus/'expected-pre-extensions.json').exists() else corpus/'expected.json').read_text())
expected={};growth=[]
for profile in qualification.PROFILES:
 for version in qualification.VERSIONS:
  for probe in sorted((corpus/'probes').glob('*.c')):
   cap=corpus/'captures'/profile/version/probe.stem
   dump=(cap/'final.rtl').read_text();raw=(cap/'original.s').read_text()
   old=qualification.analyze(legacy,dump,raw);new=qualification.analyze(qualification.rtl_hints,dump,raw)
   key=profile+'/'+version+'/'+probe.stem
   digest=lambda value:hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
   assert digest(old)==old_hashes[key],('legacy mismatch',key)
   assert old['clean']==new['clean'] and old['mapping']==new['mapping']
   assert old['stats']['rejected']==new['stats']['rejected']
   for line,facts in old['hints'].items():assert new['hints'][line]==facts,(key,line,'old facts changed')
   counts=Counter(new['mapping'].values())
   added=set(new['hints'])-set(old['hints'])
   assert all(counts[new['mapping'][line]]>1 and new['hints'][line]['group_size']==counts[new['mapping'][line]]for line in added)
   qualification.verify_capture(qualification.rtl_hints,dump,new,probe.stem)
   expected[key]=digest(new);growth.append(dict(case=key,added_group_instructions=len(added)))
out.mkdir(parents=True,exist_ok=True)
(out/'expected.json').write_text(json.dumps(expected,indent=2)+'\n')
(out/'expectation-review.json').write_text(json.dumps(growth,indent=2)+'\n')
if a.review_only:
 print('Reviewed',len(expected),'captures against legacy hashes and independent semantic checks',flush=True)
 raise SystemExit(0)
write=qualification.write_json
past=(corpus/'execution-results.json').resolve()
def preserved(path,value):
 if Path(path).resolve()==past:path=out/'published-results.json'
 write(path,value)
qualification.write_json=preserved
sys.argv=[str(corpus/'executable.py'),'--output',str(out),'--expected',str(out/'expected.json')]
qualification.main()
