#!/usr/bin/env python3
"""Deterministic native Neo acceptance for one cumulative optimizer stage."""
import argparse,json,subprocess,sys,time
from pathlib import Path
import run as experiment
HERE=experiment.HERE
p=argparse.ArgumentParser();p.add_argument('stage');a=p.parse_args()
root=Path('/tmp/alphasmart-rtl-stages')/a.stage
imagesroot=experiment.HERE/'build/fixed-order/on'
apps={'micropython':('applets/MicroPython/build/extra/MicroPython.OS3KApp',['terminal','interrupts']),
      'logo':('applets/UCBLogo/build/UCBLogo.OS3KApp',['logo','logo-graphics'])}
summary=[]
for name,(relative,cases)in apps.items():
 image=root/relative;deadline=time.monotonic()+1800
 while not image.with_suffix('.elf.complete.json').exists():
  if time.monotonic()>deadline:raise RuntimeError('image completion timeout')
  time.sleep(1)
 output=root/('accept-'+name)
 if output.exists() and not (output/'accepted.json').exists():
  index=1
  while (root/('accept-'+name+'-retry'+str(index))).exists():index+=1
  output=root/('accept-'+name+'-retry'+str(index))
 if not (output/'accepted.json').exists():
  images=[experiment.ROOT.parent/'Ghidra/Alphasmart Neo/SmartApplets/alphawordplus.os3kapp',
   imagesroot/'applets/HelloWorld/build/HelloWorld.OS3KApp',image,
   imagesroot/'fonts/build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.OS3KApp']
  if name=='logo':images.pop(1)
  command=[sys.executable,str(experiment.ROOT/'tests/mame/asneo/check-repl.py'),'--no-build','--variant','extra','--images',*map(str,images),'--case',*cases,'--output',str(output)]
  subprocess.run(command,cwd=experiment.ROOT,check=True)
  entry=dict(app=name,sha256=experiment.sha(image),cases={})
  for case in cases:
   where=output/case;log=(where/'mame.log').read_text();assert 'PASS Neo scenario completed'in log and 'FAIL'not in log
   entry['cases'][case]=len(json.loads((where/'results.json').read_text()))
  experiment.save(output/'accepted.json',entry)
 summary.append(json.loads((output/'accepted.json').read_text()))
experiment.save(root/'acceptance.json',summary)
