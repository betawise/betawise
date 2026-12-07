"""Replay the unchanged bundled VM against Ubuntu's compiler, without CE."""
import gzip,hashlib,json,shlex,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=Path('/tmp/alphasmart-ubuntu-ci/root')
work=ROOT.parent/'vm-replay';work.mkdir(exist_ok=True)
row=json.loads((HERE.parent.parent/'interpreter-clean-probes.json').read_text())['results'][0]
raw=gzip.decompress((Path(row['cache'])/'request.json.gz').read_bytes());req=json.loads(raw)
for file in req['files']:
    target=work/file['filename'];assert target.is_relative_to(work)
    target.parent.mkdir(parents=True,exist_ok=True);target.write_text(file['contents'])
source=work/'vm.c';source.write_text(req['source'])
loader=ROOT/'usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2'
command=[str(loader),'--library-path',str(ROOT/'usr/lib/x86_64-linux-gnu'),str(ROOT/'usr/bin/m68k-linux-gnu-gcc-13'),'-wrapper',str(ROOT.parent/'run-subprogram'),'--sysroot='+str(ROOT)]
command+=shlex.split(req['options']['userArguments'])+['-S','vm.c','-o','vm.s','-v']
r=subprocess.run(command,cwd=work,text=True,capture_output=True)
report=dict(code=r.returncode,command=command,cwd=str(work),source_request_cache=row['cache'],request_sha256=hashlib.sha256(raw).hexdigest(),stdout=r.stdout,stderr=r.stderr)
for name in ['vm.s','ce.999r.final']:
    p=work/name
    if p.exists():report[name]=dict(path=str(p),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())
(HERE/'vm-results.json').write_text(json.dumps(report,indent=2)+'\n')
print('VM exit:',r.returncode);print(r.stderr[-2200:])
