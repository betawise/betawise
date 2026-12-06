#!/usr/bin/env python3
"""Freeze a build cohort, then relink identical inputs for relaxation studies.

Python orchestrates measurements only; GCC/ld/stock objcopy build every image.
"""
import argparse
import hashlib
import json
import os
try:
    import resource
except ImportError:
    resource = None
import time
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'tests/toolchain'))
from image import validate


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def input_hashes(commands):
    result={}
    for command in commands.values():
        argv=command['argv'];output=argv.index('-o')+1
        for i,arg in enumerate(argv[1:],1):
            if i==output:continue
            path=Path(arg)
            if not path.is_absolute():path=Path(command['cwd'])/path
            if path.is_file():result[str(path.resolve())]=sha(path)
    return result


def freeze(work,prefix,resume=False):
    if work.exists() and (not resume or (work/'baseline.json').exists()):raise RuntimeError('Choose a fresh study directory, or resume an incomplete baseline')
    source=work/'source';source.mkdir(parents=True,exist_ok=resume)
    roots=['os3k/','fonts/','research/fonts/']+['applets/'+n+'/' for n in ['HelloWorld','DebugTool','FileManager','BibleWise','MicroPython','UCBLogo']]
    files=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    hashes={}
    for name in files:
        p=ROOT/name
        if not p.is_file() or not (any(name.startswith(r) for r in roots) or name in ['Makefile.common','toolchain/config.mk']):continue
        if '/upstream/' in name or '/softfloat/' in name:continue
        dst=source/name;dst.parent.mkdir(parents=True,exist_ok=True)
        if dst.exists() and sha(dst)!=sha(p):raise RuntimeError('Source changed during baseline capture: '+name)
        shutil.copy2(p,dst);hashes[name]=sha(p)
    for name in ['fonts/upstream','applets/BibleWise/upstream','applets/MicroPython/upstream','applets/UCBLogo/upstream','applets/UCBLogo/softfloat']:
        dst=source/name
        if not dst.exists():dst.symlink_to((ROOT/name).resolve(),target_is_directory=True)
    # Freeze version generation without changing the user's Git refs/worktree.
    meta=work/'metadata.git'
    if not meta.exists():subprocess.run(['git','init','--bare','-q',str(meta)],check=True)
    objects=Path(subprocess.check_output(['git','rev-parse','--git-path','objects'],cwd=ROOT,text=True).strip()).resolve()
    (meta/'objects/info/alternates').write_text(str(objects)+'\n')
    revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    (meta/'HEAD').write_text(revision+'\n')
    for line in subprocess.check_output(['git','for-each-ref','--format=%(refname) %(objectname)','refs/tags'],cwd=ROOT,text=True).splitlines():
        name,value=line.split();path=meta/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(value+'\n')
    frozen=work/'baseline-toolchain'
    if not frozen.exists():shutil.copytree(prefix,frozen,symlinks=True)
    subprocess.run(['git','--git-dir='+str(meta),'config','core.bare','false'],check=True)
    subprocess.run(['git','--git-dir='+str(meta),'config','core.worktree',str(source)],check=True)
    (source/'.git').write_text('gitdir: '+str(meta)+'\n')
    env={**os.environ,
         'SOURCE_DATE_EPOCH':subprocess.check_output(['git','show','-s','--format=%ct',revision],cwd=ROOT,text=True).strip(),
         'OS3K_TOOLCHAIN':str(frozen),'CROSS_COMPILE':str(frozen/'bin/m68k-elf-')}
    env.pop('GIT_DIR',None);env.pop('GIT_WORK_TREE',None)
    targets=[('os3k',[]),('fonts',[])]+[('applets/'+n,[]) for n in ['HelloWorld','DebugTool','FileManager','UCBLogo']]+[('applets/BibleWise',['VERSION=KJV'])]+[('applets/MicroPython',['VARIANT='+v]) for v in ['minimal','core','basic','extra']]
    commands={}
    with (work/'baseline-build.log').open('w') as log:
        for directory,flags in targets:
            result=subprocess.run(['make','--no-print-directory','-j2','-C',str(source/directory),*flags],env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            log.write(result.stdout);log.flush()
            if result.returncode:raise RuntimeError('Baseline build failed: '+directory+'; see '+str(work/'baseline-build.log'))
            dry=subprocess.run(['make','--no-print-directory','-n','-B','-C',str(source/directory),*flags],env=env,text=True,capture_output=True)
            if dry.returncode:raise RuntimeError('Cannot capture link command: '+directory+'\n'+dry.stderr[-2000:])
            for line in (result.stdout+'\n'+dry.stdout).splitlines():
                if not line.startswith(str(frozen/'bin/m68k-elf-ld')+' '):continue
                argv=shlex.split(line);out=Path(argv[argv.index('-o')+1]);cwd=source/directory
                if not (cwd/out).is_file():
                    matches=list(source.glob('**/'+str(out)))
                    if len(matches)!=1:raise RuntimeError('Ambiguous link output: '+str(out))
                    cwd=matches[0].parents[len(out.parts)-1]
                path=(cwd/out).resolve();relative=str(path.relative_to(source))
                commands[relative]=dict(cwd=str(cwd),argv=argv)
    (work/'commands.json').write_text(json.dumps(commands,indent=2))
    rows=[]
    for name,command in sorted(commands.items()):
        path=source/name
        if path.suffix!='.elf' or not path.with_suffix('.OS3KApp').is_file():continue
        row=dict(image=name,sha256=sha(path.with_suffix('.OS3KApp')),**validate(path));rows.append(row)
        for p in [path,path.with_suffix('.OS3KApp')]:
            dst=work/'artifacts/baseline'/p.relative_to(source);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
    assert len(rows)==28,len(rows)
    manifest=dict(revision=revision,source_sha256=hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest(),sources=hashes,
                  tools={name:sha(frozen/'bin'/('m68k-elf-'+name)) for name in ['gcc','as','ld','objcopy']},
                  input_sha256=input_hashes(commands),runtime=str(Path(subprocess.check_output([str(frozen/'bin/m68k-elf-gcc'),'-print-libgcc-file-name'],text=True).strip())),commands=commands,images=rows)
    (work/'baseline.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('PASS frozen baseline:',len(rows),'images;',manifest['source_sha256'],flush=True)


def relink(work,prefix,mode,runtime,compose,runtime_relax,resume=False,
           multistart=True,search_steps=None):
    manifest=json.loads((work/'baseline.json').read_text());source=work/'source';rows=[]
    for path,expected in manifest['input_sha256'].items():
        if sha(path)!=expected:raise RuntimeError('Frozen link input changed: '+path)
    destination=work/'artifacts'/mode
    inputs=dict(ld=sha(prefix/'bin/m68k-elf-ld'),runtime=sha(runtime),
                compose=compose,runtime_relax=runtime_relax,multistart=multistart,
                search_steps=search_steps,source=manifest['source_sha256'])
    guard=work/(mode+'.inputs.json')
    if resume:
        if not guard.is_file() or json.loads(guard.read_text())!=inputs:
            raise RuntimeError('Relink inputs/options changed; use a new mode')
    else:guard.write_text(json.dumps(inputs,indent=2)+'\n')
    for before in manifest['images']:
        name=before['image'];command=manifest['commands'][name];argv=command['argv'].copy()
        argv[0]=str(prefix/'bin/m68k-elf-ld')
        for i,arg in enumerate(argv):
            if Path(arg).name=='libgcc.a':argv[i]=str(runtime)
        output=destination/name;output.parent.mkdir(parents=True,exist_ok=True);argv[argv.index('-o')+1]=str(output)
        report=output.with_suffix('.sites.json')
        argv += ['--os3k-report','--os3k-report-sites='+str(report)]
        if not compose:argv += ['--os3k-no-compose']
        if not multistart:argv += ['--os3k-no-multistart']
        if search_steps is not None:argv += ['--os3k-search-steps='+str(search_steps)]
        if not runtime_relax:argv += ['--os3k-no-runtime-relax']
        complete=(output.is_file() and output.stat().st_size
                  and output.with_suffix('.OS3KApp').is_file() and report.is_file()
                  and output.with_suffix('.OS3KApp').stat().st_mtime_ns>=output.stat().st_mtime_ns)
        if not (resume and complete):
            start=time.perf_counter();usage=resource.getrusage(resource.RUSAGE_CHILDREN) if resource else None
            p=subprocess.run(argv,cwd=command['cwd'],text=True,capture_output=True)
            elapsed=time.perf_counter()-start;used=resource.getrusage(resource.RUSAGE_CHILDREN) if resource else None
            timing=dict(link_wall_seconds=elapsed,link_cpu_seconds=(used.ru_utime+used.ru_stime-usage.ru_utime-usage.ru_stime) if resource else None)
            output.with_suffix('.timing.json').write_text(json.dumps(timing)+'\n')
            output.with_suffix('.link.log').write_text(p.stdout+p.stderr)
            if p.returncode:raise RuntimeError('Relink failed: '+name+'\n'+p.stderr[-3000:])
            subprocess.run([str(work/'baseline-toolchain/bin/m68k-elf-objcopy'),'-O','binary',str(output),str(output.with_suffix('.OS3KApp'))],check=True)
        timing_path=output.with_suffix('.timing.json')
        timing=json.loads(timing_path.read_text()) if timing_path.is_file() else {}
        now=validate(output)
        sites=json.loads(report.read_text())
        rows.append(dict(image=name,sha256=sha(output.with_suffix('.OS3KApp')),**now,
                         rom_delta=now['rom']-before['rom'],ram_delta=now['ram']-before['ram'],sites=len(sites['sites']),**timing))
        print(mode,name,rows[-1]['rom_delta'],rows[-1]['ram_delta'],flush=True)
    (work/(mode+'.json')).write_text(json.dumps(dict(images=rows,runtime_sha256=sha(runtime)),indent=2)+'\n')
    print('PASS',mode,'ROM delta',sum(r['rom_delta'] for r in rows),'RAM delta',sum(r['ram_delta'] for r in rows),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['freeze','relink']);p.add_argument('--work',type=Path,required=True)
    p.add_argument('--prefix',type=Path,default=ROOT/'toolchain/build/install');p.add_argument('--mode',default='final');p.add_argument('--runtime',type=Path);p.add_argument('--no-compose',action='store_true');p.add_argument('--resume',action='store_true');p.add_argument('--no-runtime-relax',action='store_true');p.add_argument('--no-multistart',action='store_true');p.add_argument('--search-steps',type=int);a=p.parse_args()
    work=a.work.resolve();prefix=a.prefix.resolve()
    if a.stage=='freeze':freeze(work,prefix,a.resume)
    else:
        runtime=a.runtime.resolve() if a.runtime else Path(subprocess.check_output([str(prefix/'bin/m68k-elf-gcc'),'-print-libgcc-file-name'],text=True).strip())
        relink(work,prefix,a.mode,runtime,not a.no_compose,not a.no_runtime_relax,a.resume,
               not a.no_multistart,a.search_steps)

if __name__=='__main__':main()
