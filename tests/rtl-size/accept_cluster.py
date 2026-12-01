#!/usr/bin/env python3
"""Acceptance of the selected controlled clustering images, never user flash."""
import argparse,importlib.util,json,subprocess,sys,time
from pathlib import Path
import run as experiment
p=argparse.ArgumentParser();p.add_argument('stage');a=p.parse_args()
root=Path('/tmp/alphasmart-rtl-stages')/a.stage
required=['applets/UCBLogo/build/UCBLogo.elf','applets/HelloWorld/build/HelloWorld.elf',
          *['applets/MicroPython/build/'+v+'/MicroPython.elf' for v in ['minimal','core','basic','extra']],
          'fonts/build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.elf']
deadline=time.monotonic()+1800
while not all(Path(str(root/name)+'.complete.json').exists() for name in required):
 if time.monotonic()>deadline:raise RuntimeError('build completion timeout')
 time.sleep(1)
font=root/'fonts/build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.OS3KApp'
firmware=experiment.ROOT.parent/'Ghidra/Alphasmart Neo/SmartApplets/alphawordplus.os3kapp'
hello=root/'applets/HelloWorld/build/HelloWorld.OS3KApp'
logo=root/'applets/UCBLogo/build/UCBLogo.OS3KApp'
summary={}
for variant in ['extra','core','basic','minimal']:
 out=root/('accept-full-'+variant)
 app=root/('applets/MicroPython/build/'+variant+'/MicroPython.OS3KApp')
 # Default canonical suite includes native editing, interrupts and Logo.
 images=[firmware,logo,app,font] if variant=='extra' else [firmware,hello,app,font]
 command=[sys.executable,str(experiment.ROOT/'tests/mame/asneo/check.py' if variant=='extra' else experiment.ROOT/'tests/mame/asneo/check-repl.py'),
   '--no-build','--variant',variant,'--images',*map(str,images),'--output',str(out)]
 if variant!='extra':command+=['--case','terminal','interrupts']
 subprocess.run(command,check=True,cwd=experiment.ROOT)
 cases={}
 for result in sorted(out.glob('*/results.json')):
  log=(result.parent/'mame.log').read_text();assert 'PASS Neo scenario completed'in log and 'FAIL'not in log
  cases[result.parent.name]=len(json.loads(result.read_text()))
 summary[variant]=dict(cases=cases,image_sha256=experiment.sha(app))
 experiment.save(root/'cluster-acceptance.json',summary)
# Execute every selected font at both QEMU placements against independent BDF.
spec=importlib.util.spec_from_file_location('font_acceptance',experiment.ROOT/'tests/fonts/check_minimal_fonts.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
module.ROOT=experiment.WORK;module.FONTS=experiment.WORK/'fonts';module.OUT=root/'accept-fonts'
fonts=[]
for image in sorted((root/'fonts').rglob('*.OS3KApp')):
 fonts.append(module.check(image))
summary['fonts']=fonts;experiment.save(root/'cluster-acceptance.json',summary)
spec=importlib.util.spec_from_file_location('hello_acceptance',experiment.ROOT/'tests/real-builds/accept.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
summary['hello']=module.hello(hello,font,root)
experiment.save(root/'cluster-acceptance.json',summary)
print('PASS selected clustering images',flush=True)
