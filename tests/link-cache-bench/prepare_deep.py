#!/usr/bin/env python3
"""Freeze current production tools and build representative profiling inputs."""
import json
import subprocess
from pathlib import Path
from inputs import experiment

m=experiment();m.stage();env=m.environment('on')
for folder,flags in [('os3k',[]),('applets/HelloWorld',[]),('applets/MicroPython',['VARIANT=extra'])]:
 subprocess.run(['make','--no-print-directory','-j2','-C',str(m.WORK/folder),*flags],env=env,check=True)
 m.verify()
for name,relative in [('hello','applets/HelloWorld/build/HelloWorld.elf'),('extra','applets/MicroPython/build/extra/MicroPython.elf')]:
 report=json.loads(Path(str(m.WORK/relative)+'.calls.json').read_text())
 request=dict(root=str(m.WORK),cwd=report['cwd'],invocation=report['invocation'])
 (m.BUILD/(name+'-request.json')).write_text(json.dumps(request)+'\n')
print('Prepared current-production HelloWorld and Extra requests in',m.BUILD)
