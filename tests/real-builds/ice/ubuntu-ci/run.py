"""Run Ubuntu GCC privately using its own loader; save exact command/results."""
import hashlib,json,os,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=Path('/tmp/alphasmart-ubuntu-ci/root')
loader=ROOT/'usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2'
libs=ROOT/'usr/lib/x86_64-linux-gnu'
wrapper=ROOT.parent/'run-subprogram'
wrapper.write_text('#!/bin/sh\nexec '+str(loader)+' --library-path '+str(libs)+' "$@"\n');wrapper.chmod(0o755)
compiler=ROOT/'usr/bin/m68k-linux-gnu-gcc-13'
command=[str(loader),'--library-path',str(libs),str(compiler),'-wrapper',str(wrapper)]
report=dict(compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),cc1_sha256=hashlib.sha256((ROOT/'usr/libexec/gcc-cross/m68k-linux-gnu/13/cc1').read_bytes()).hexdigest(),results=[])
r=subprocess.run(command+['-v'],text=True,capture_output=True);report['version']=r.stderr
for name in ['gcc13-libcall','gcc16-char-call','packed-access']:
    source=HERE.parent/(name+'.c') if name!='packed-access' else HERE/(name+'.c')
    for flagset,flags in [('production',['-m68000','-msoft-float','-malign-int','-msep-data','-fomit-frame-pointer','-fno-store-merging','-Os']),('strict',['-m68000','-malign-int','-Os','-mstrict-align'])]:
        output=HERE/(name+'-'+flagset+'.s')
        args=command+flags+['-S',str(source),'-o',str(output),'-v']
        r=subprocess.run(args,text=True,capture_output=True)
        report['results'].append(dict(case=name,profile=flagset,command=args,code=r.returncode,stderr=r.stderr,assembly=output.name if output.exists()else None))
        print(name,flagset,r.returncode)
(HERE/'results.json').write_text(json.dumps(report,indent=2)+'\n')
print(report['version'])
