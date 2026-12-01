#!/usr/bin/env python3
"""Accept the newly relinked MicroPython extra image with the local Neo oracle."""
import argparse,json,subprocess,sys,time
from pathlib import Path
import run as experiment
HERE=experiment.HERE;DEST=HERE/'build/fixed-order'
p=argparse.ArgumentParser();p.add_argument('mode',choices=['off','on']);a=p.parse_args()
image=DEST/a.mode/'applets/MicroPython/build/extra/MicroPython.OS3KApp'
completion=image.with_suffix('.elf.time.json');deadline=time.monotonic()+1800
while not completion.exists():
 if time.monotonic()>deadline:raise RuntimeError('relink completion timeout')
 time.sleep(1)
output=HERE/'build'/('accept-fixed-order-'+a.mode+'-micropython')
images=[experiment.ROOT.parent/'Ghidra/Alphasmart Neo/SmartApplets/alphawordplus.os3kapp',
 experiment.ART/a.mode/'applets/HelloWorld/build/HelloWorld.OS3KApp',image,
 experiment.ART/a.mode/'fonts/build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.OS3KApp']
command=[sys.executable,str(experiment.ROOT/'tests/mame/asneo/check-repl.py'),'--no-build','--variant','extra','--images',*map(str,images),'--case','terminal','interrupts','--output',str(output)]
print('Accepting',a.mode,experiment.sha(image),flush=True)
subprocess.run(command,cwd=experiment.ROOT,check=True)
summary=dict(mode=a.mode,image_sha256=experiment.sha(image),cases={})
for case in ['terminal','interrupts']:
 path=output/case;log=(path/'mame.log').read_text();assert 'PASS Neo scenario completed'in log and 'FAIL'not in log
 results=json.loads((path/'results.json').read_text());summary['cases'][case]=len(results)
experiment.save(DEST/('accept-'+a.mode+'.json'),summary)
