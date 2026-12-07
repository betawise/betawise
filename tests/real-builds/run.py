#!/usr/bin/env python3
"""Isolated Godbolt-backed HelloWorld and Terminal Medium production builds."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent/'rtl-corpus'))
from run import VERSIONS


def command(args, cwd, env, log):
    with Path(log).open('w') as stream:
        result = subprocess.run(list(map(str,args)), cwd=cwd, env=env, stdout=stream,
                                stderr=subprocess.STDOUT, timeout=300)
    if result.returncode:
        raise RuntimeError('command failed; see '+str(log))


def stage(path, version, source_root=None):
    source_root = Path(source_root) if source_root else ROOT
    path.mkdir(parents=True, exist_ok=True)
    for directory in ['tools', 'os3k']:
        shutil.copytree(source_root/directory, path/directory, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('build', '*.o', '*.a', '__pycache__'))
    for directory, names in {
        '': ['Makefile.common'], 'applets/HelloWorld': ['Makefile','HelloWorld.c'],
        'fonts': ['Makefile','FontApplet.c','fontgen.py','BetaWiseTerminalMedium.bdf'],
    }.items():
        (path/directory).mkdir(parents=True, exist_ok=True)
        for name in names:
            shutil.copyfile(source_root/directory/name, path/directory/name)
    (path/'os3k/build').mkdir(exist_ok=True)
    (path/'os3k/build/version.h').write_text(version)
    # Freeze the source repository's generated version instead of querying the
    # enclosing workspace's git repository from the disposable copy.
    makefile=path/'os3k/Makefile'
    makefile.write_text(makefile.read_text().replace('./versiongen.py >', 'cat '+str(path/'os3k/build/version.h')+' >'))
    bindir=path/'bin';bindir.mkdir(exist_ok=True)
    (bindir/'ce-gcc').write_text('#!/bin/sh\nexec '+shlex_quote(sys.executable)+' '+shlex_quote(str(HERE/'godbolt_cc.py'))+' "$@"\n')
    (bindir/'ce-gcc').chmod(0o755)
    for tool in ['ld','as','ar','objcopy','nm','readelf','objdump']:
        link=bindir/('ce-'+tool)
        if not link.exists(): link.symlink_to(shutil.which('m68k-linux-gnu-'+tool))


def shlex_quote(value):
    import shlex
    return shlex.quote(value)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--versions',nargs='+',choices=VERSIONS,default=VERSIONS)
    parser.add_argument('--fetch',action='store_true')
    parser.add_argument('--build-only',action='store_true')
    parser.add_argument('--accept-only',action='store_true')
    args=parser.parse_args()
    if args.build_only and args.accept_only:parser.error('choose one stage selector')
    results=[]
    source_bundles=None
    frozen=HERE/'cache/source-version.h'
    if not frozen.exists():
        frozen.parent.mkdir(parents=True,exist_ok=True)
        frozen.write_text(subprocess.check_output([sys.executable,str(ROOT/'os3k/versiongen.py')],cwd=ROOT,text=True))
    version_header=frozen.read_text()
    gate_hash=hashlib.sha256((ROOT/'tools/compiler_driver.py').read_bytes()).hexdigest()
    report=dict(status='running',versions=args.versions,build_only=args.build_only,accept_only=args.accept_only,
                gate_sha256=gate_hash,version_header=version_header,optimization_eligibility_changed=False,results=results)
    (HERE/'results.json').write_text(json.dumps(report,indent=2)+'\n')
    for version in args.versions:
        path=(HERE/'build'/version).resolve()
        if not args.accept_only:stage(path,version_header)
        env=os.environ.copy()
        env.update(CE_VERSION=version, CE_PROJECT_ROOT=str(path), CE_CACHE=str(HERE/'cache'),
                   CE_FETCH=str(int(args.fetch)), CROSS_COMPILE=str(path/'bin/ce-'))
        # Build the exact production SDK members used by HelloWorld. Unused
        # archive members/compiler-rt are excluded, never replaced by local C.
        members='OBJ=build/os3k_console.o build/os3k.o build/os3k_display.o build/syscall.o build/crt0.o'
        target='build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.OS3KApp'
        if not args.accept_only:
            command(['make','-j2','-C',path/'os3k',members], path, env, path/'sdk-build.log')
            command(['make','-C',path/'applets/HelloWorld'], path, env, path/'hello-build.log')
            command(['make','-C',path/'fonts',target], path, env, path/'font-build.log')
        images=[path/'applets/HelloWorld/build/HelloWorld.OS3KApp',path/'fonts'/target]
        row=dict(version=version, images=[dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size)for p in images])
        records=[json.loads(p.read_text()) for p in (path/'.relative-calls').glob('*.json')]
        assert records and all(r.get('rtl_stats')==dict(version=version+'.0',status='unqualified-version') for r in records)
        assert not any('rtl' in site for record in records for site in record['sites'])
        assert (path/'tools/compiler_driver.py').read_bytes()==(ROOT/'tools/compiler_driver.py').read_bytes()
        invocations=sorted(path.rglob('*.ce.json'))
        assert len(invocations)==6, ('missing/extra remote compilations',invocations)
        row['remote_compilations']=[json.loads(p.read_text()) for p in invocations]
        bundles={}
        for capture in row['remote_compilations']:
            assert capture['compiler']=='cm68kg'+version.replace('.','')+'0'
            source=next(Path(arg).name for arg in capture['args'] if arg.endswith('.c'))
            request=Path(capture['cache'])/'request.json'
            bundles[source]=hashlib.sha256(request.read_bytes()).hexdigest()
        if source_bundles is None:source_bundles=bundles
        assert bundles==source_bundles, 'source/header/flag drift between compiler versions'
        row['source_bundle_sha256']=bundles
        row['build_source_sha256']={str(p.relative_to(path)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [path/'Makefile.common',path/'os3k/crt0.S',path/'os3k/os3k.lds',
                      path/'fonts/Makefile',path/'applets/HelloWorld/Makefile',*sorted((path/'tools').glob('*.py'))]}
        row['rtl_eligibility']='unqualified-version; no RTL facts consumed'
        row['package_reports']=[json.loads(p.with_suffix('.elf.package.json').read_text()) for p in images]
        if not args.build_only:
            # Avoid the current runner's module name shadowing the RTL runner
            # while importing the acceptance implementation.
            from accept import font,hello
            print(version,'accepting font and Neo HelloWorld...',flush=True)
            row['font_acceptance']=font(images[1],path)
            row['hello_acceptance']=hello(images[0],images[1],path)
        row['status']='passed'
        results.append(row)
        (HERE/'results.json').write_text(json.dumps(report,indent=2)+'\n')
        print(version,'PASS',[(p.name,p.stat().st_size)for p in images],flush=True)
    assert hashlib.sha256((ROOT/'tools/compiler_driver.py').read_bytes()).hexdigest()==gate_hash
    report['status']='passed'
    report['source_sha256']={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
        for p in [HERE/'run.py',HERE/'godbolt_cc.py',HERE/'accept.py',HERE/'HelloAcceptance.lua',
                  ROOT/'tests/fonts/check_minimal_fonts.py',ROOT/'tests/mame/asneo/neo_reader.py',ROOT/'tests/mame/asneo/NeoLCD.lua']}
    (HERE/'results.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    main()
