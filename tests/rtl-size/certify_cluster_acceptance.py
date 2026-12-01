#!/usr/bin/env python3
"""Attach completed acceptance only when every installed test image is identical."""
import argparse,json
from pathlib import Path
import run as experiment
p=argparse.ArgumentParser();p.add_argument('stage');p.add_argument('--from-stage',required=True);a=p.parse_args()
base=Path('/tmp/alphasmart-rtl-stages');source=base/a.from_stage;target=base/a.stage
summary=json.loads((source/'cluster-acceptance.json').read_text())
assert summary['hello']['passed'] and len(summary['fonts'])==19
checks={}
for manifest in sorted(source.glob('accept-full-*/*/manifest.json')):
 for entry in json.loads(manifest.read_text()):
  path=Path(entry['path'])
  assert experiment.sha(path)==entry['sha256'],path
  if path.suffix.lower()!='.os3kapp':continue
  if path.is_relative_to(source):
   relative=path.relative_to(source);destination=target/relative
   assert experiment.sha(path)==entry['sha256']==experiment.sha(destination),(manifest,path)
   checks[str(relative)]=entry['sha256']
  else:
   assert experiment.sha(path)==entry['sha256'],path
for font in summary['fonts']:
 relative=Path('fonts/build')/font['applet']/(font['applet']+'.OS3KApp')
 assert font['passed'] and all(p['passed']for p in font['placements'])
 assert experiment.sha(target/relative)==experiment.sha(source/relative)==font['sha256']
 checks[str(relative)]=font['sha256']
relative=Path('applets/HelloWorld/build/HelloWorld.OS3KApp')
assert experiment.sha(target/relative)==experiment.sha(source/relative)
checks[str(relative)]=experiment.sha(target/relative)
# The HelloWorld oracle also reads this RAM symbol from the checked ELF.
import sys
sys.path.insert(0,str(experiment.ROOT/'tools'))
from elf_reader import Image
assert Image((target/relative).with_suffix('.elf')).values['g_Display']==Image((source/relative).with_suffix('.elf')).values['g_Display']
summary['_certification']=dict(evidence_stage=a.from_stage,selected_stage=a.stage,
    image_sha256=checks,reason='Every installed test image and all font images are byte-identical to completed acceptance inputs. External image hashes and HelloWorld oracle RAM-symbol offsets also match.')
experiment.save(target/'cluster-acceptance.json',summary)
print('PASS accepted-image certification',len(checks),'images')
