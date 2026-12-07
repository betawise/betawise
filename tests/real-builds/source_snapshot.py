"""Freeze build inputs once so unrelated workspace edits cannot skew a matrix."""
import fcntl
import hashlib
import json
from pathlib import Path
import shutil

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
IGNORE=shutil.ignore_patterns('.git','build','build-*','*.o','*.a','*.elf','*.OS3KApp','__pycache__','vm-probe*','os3k-grouped.lds')


def snapshot(seed=None):
    parent=HERE/'build-interpreters';parent.mkdir(exist_ok=True)
    dest=parent/'source-snapshot'
    with (parent/'source.lock').open('w')as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if dest.exists():return dest
        source=Path(seed).resolve() if seed else ROOT
        temporary=parent/'source-snapshot.tmp';temporary.mkdir(exist_ok=True)
        for name in ['tools','os3k','fonts','applets/HelloWorld','applets/UCBLogo','applets/MicroPython']:
            shutil.copytree(source/name,temporary/name,dirs_exist_ok=True,ignore=IGNORE)
        shutil.copyfile(source/'Makefile.common',temporary/'Makefile.common')
        compatibility=temporary/'applets/UCBLogo/ce_stdio.h'
        if not compatibility.exists():shutil.copyfile(HERE/'logo_stdio_compat.h',compatibility)
        # A staged SDK already has a frozen-header recipe. Restore the source
        # spelling so builder.stage can point it at each version's own header.
        makefile=temporary/'os3k/Makefile'
        makefile.write_text(makefile.read_text().replace('cat '+str(source/'os3k/build/version.h')+' >','./versiongen.py >'))
        manifest={p.relative_to(temporary).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in sorted(temporary.rglob('*')) if p.is_file()}
        (HERE/'interpreter-source-manifest.json').write_text(json.dumps(dict(seed=str(source),files=manifest),indent=2)+'\n')
        temporary.rename(dest)
    return dest


def verify(project):
    """Compare authored inputs, allowing only documented staging substitutions."""
    frozen=snapshot()
    manifest=json.loads((HERE/'interpreter-source-manifest.json').read_text())['files']
    differences=[]
    for name,expected in manifest.items():
        actual=Path(project)/name
        if not actual.is_file():differences.append(name+' (missing)');continue
        data=actual.read_bytes()
        if name=='os3k/Makefile':
            data=data.replace(('cat '+str(Path(project).resolve()/'os3k/build/version.h')+' >').encode(),b'./versiongen.py >')
        if name=='applets/MicroPython/upstream/py/makeqstrdefs.py':
            # The concurrency limit affects the host API client count only.
            expected=hashlib.sha256((frozen/name).read_text().replace('cpus = multiprocessing.cpu_count()','cpus = min(2, multiprocessing.cpu_count())').encode()).hexdigest()
        if hashlib.sha256(data).hexdigest()!=expected:differences.append(name)
    if differences:raise ValueError('staged sources differ from frozen inputs: '+str(differences[:20]))
    return hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()
