#!/usr/bin/env python3
"""Compiler feasibility probes; these are not packaged-build/acceptance passes."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'rtl-corpus'))
from run import VERSIONS
sys.path.insert(0,str(HERE))
import godbolt_cc


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--versions',nargs='+',choices=VERSIONS,default=VERSIONS)
    ap.add_argument('--fetch',action='store_true')
    group=ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--fixture',type=Path,help='explicit staged VM probe JSON (cwd, env, args)')
    group.add_argument('--project',type=Path,help='existing clean remote-generated extra build tree')
    ap.add_argument('--report',type=Path,default=HERE/'interpreter-probes.json')
    args=ap.parse_args()
    args.report=args.report.resolve()
    if args.project:
        from interpreters import configure_mp,environment
        project=args.project.resolve();port=project/'applets/MicroPython'
        record=json.loads((port/'build/ce-extra/py/runtime.o.original.s.ce.json').read_text())
        flags=record['args'][:];skip=False;compiler_args=[]
        for flag in flags:
            if skip:skip=False;continue
            if flag in ('-MF','-MT','-MQ'):
                skip=True;continue
            if flag in ('-MD','-MMD','-MP'):continue
            if flag.endswith('.c'):flag=str(port/'upstream/py/vm.c')
            if flag.startswith('-fdump-rtl-final='):flag='-fdump-rtl-final='+str(project/'vm-probe.rtl')
            compiler_args.append(flag)
        compiler_args[compiler_args.index('-o')+1]=str(project/'vm-probe.s')
        fixture=dict(cwd=str(port),env=configure_mp(project,environment(project,project.name)),args=compiler_args,
                     generated_headers='clean extra headers remotely generated with GCC '+project.name,
                     header_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in sorted((port/'build/ce-extra/genhdr').glob('*.h'))})
        # Keep only backend configuration, never unrelated host environment.
        fixture['env']={k:v for k,v in fixture['env'].items() if k.startswith('CE_')}
        (project/'vm-probe.json').write_text(json.dumps(fixture,indent=2)+'\n')
    else:
        fixture=json.loads(args.fixture.read_text())
    # Fixed, staged source plus generated-header fixture. This only tests the
    # compiler frontend/backend; it does not claim a fresh MicroPython build.
    os.environ.update(fixture['env'],CE_FETCH=str(int(args.fetch)))
    os.chdir(fixture['cwd'])
    results=[]
    report=dict(status='running',kind='compile-feasibility-only',versions=args.versions,
                generated_headers=fixture.get('generated_headers','fixture copied from existing local extra build; not remotely regenerated'),
                header_sha256=fixture.get('header_sha256'),results=results)
    dest=args.report
    dest.write_text(json.dumps(report,indent=2)+'\n')
    for version in args.versions:
        os.environ['CE_VERSION']=version
        req,_,_=godbolt_cc.bundle(fixture['args'],Path(os.environ['CE_PROJECT_ROOT']))
        compiler='cm68kg'+version.replace('.','')+'0'
        key=hashlib.sha256(json.dumps([compiler,req],sort_keys=True).encode()).hexdigest()
        cache=Path(os.environ['CE_CACHE'])/compiler/key
        try:
            godbolt_cc.main(fixture['args'])
            status='compiled'
        except (ValueError,OSError,subprocess.SubprocessError) as error:
            status='compile-failed'
        if (cache/'response.json.gz').exists():
            response=json.loads(gzip.decompress((cache/'response.json.gz').read_bytes()))
            stderr='\n'.join(line['text']for line in response.get('stderr',[]))
            stderr=re.sub(r'\x1b\[[0-9;]*[mK]','',stderr)
            if 'internal compiler error:' in stderr:status='compiler-ice'
            record=dict(version=version,compiler=compiler,status=status,code=response['code'],
                        truncated=response.get('truncated',False),diagnostics=stderr,cache=str(cache),
                        request_sha256=hashlib.sha256(godbolt_cc.read_request(cache)).hexdigest())
        else:
            raise RuntimeError('no API response retained: '+str(cache))
        results.append(record);dest.write_text(json.dumps(report,indent=2)+'\n')
        print(version,status,flush=True)
    report['status']='complete';dest.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()
