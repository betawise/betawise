#!/usr/bin/env python3
"""Stage interpreter build feasibility checks without touching saved builds."""
import importlib.util
import hashlib
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
spec=importlib.util.spec_from_file_location('real_builder',HERE/'run.py')
builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)


def environment(project,version):
    env=os.environ.copy()
    env.update(CE_VERSION=version,CE_PROJECT_ROOT=str(project),CE_CACHE=str(HERE/'cache-interpreters'),
               CE_FETCH='0',CROSS_COMPILE=str(project/'bin/ce-'),
               CE_HEADER_ROOTS=json.dumps(['os3k','applets/UCBLogo']))
    return env


def stage(version):
    from source_snapshot import snapshot
    source=snapshot()
    project=(HERE/'build-interpreters'/version).resolve()
    builder.stage(project,(HERE/'cache/source-version.h').read_text(),source_root=source)
    for name in ['UCBLogo','MicroPython']:
        shutil.copytree(source/'applets'/name,project/'applets'/name,dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('.git','build','build-*','*.o','*.a','*.elf','*.OS3KApp','__pycache__'))
    # Limit only host preprocessing concurrency, not target optimization or
    # generated content, so MicroPython cannot spawn one API client per CPU.
    qstr=project/'applets/MicroPython/upstream/py/makeqstrdefs.py'
    text=qstr.read_text().replace('cpus = multiprocessing.cpu_count()', 'cpus = min(2, multiprocessing.cpu_count())')
    qstr.write_text(text)
    # prepare.py only reads the pinned revision; retain an absolute reference
    # to the existing submodule metadata, never create or modify that metadata.
    gitdir=subprocess.check_output(['git','-C',ROOT/'applets/UCBLogo/upstream','rev-parse','--absolute-git-dir'],text=True).strip()
    (project/'applets/UCBLogo/upstream/.git').write_text('gitdir: '+gitdir+'\n')
    for tool in ['size','strip']:
        link=project/'bin'/('ce-'+tool)
        if not link.exists():link.symlink_to(shutil.which('m68k-linux-gnu-'+tool))
    (project/'.ce-profile.json').write_text(json.dumps(dict(language_standards={'applets/UCBLogo':'gnu17'}),indent=2)+'\n')
    env=environment(project,version)
    shutil.copyfile(source/'applets/UCBLogo/ce_stdio.h',project/'applets/UCBLogo/ce_stdio.h')
    return project,env


# Retained providers from production discovery maps. Only source selection uses
# those maps; every selected C member is rebuilt remotely for the chosen GCC.
LOGO_MEMBERS = 'adddf3 ashldi3 clzdi2 clzsi2 comparedf2 crt0 divdf3 divsi3 fixdfsi fixunsdfsi floatsidf floatunsidf fp_mode lshrdi3 modsi3 muldf3 muldi3 mulsi3 os3k os3k_abi_bridge os3k_console os3k_display os3k_display_gfx os3k_stdlib setjmp subdf3 syscall udivsi3 umodsi3'.split()
MP_MEMBERS = 'addsf3 ashldi3 clzsi2 comparesf2 crt0 divsf3 divsi3 extendsfdf2 fixsfsi fixunssfsi floatsisf floatunsisf fp_mode lshrdi3 modsi3 muldi3 mulsf3 mulsi3 os3k os3k_abi_bridge os3k_console os3k_display os3k_stdlib setjmp subsf3 syscall truncdfsf2 udivsi3 umodsi3'.split()


def configure_mp(project, env):
    port=project/'applets/MicroPython';upstream=port/'upstream'
    env=dict(env, MICROPY_GIT_TAG='v1.29.0',MICROPY_GIT_HASH='0fd6c57',SOURCE_DATE_EPOCH='1795996800')
    roots=['os3k',*[(upstream/x).relative_to(project).as_posix() for x in
          ['py','extmod','shared','lib/libm','lib/uzlib','lib/re1.5','lib/crypto-algorithms','lib/utils']],
          (port/'build/ce-extra/genhdr').relative_to(project).as_posix(),
          *[x.relative_to(project).as_posix() for x in sorted(port.glob('*.h'))]]
    env.update(CE_HEADER_ROOTS=json.dumps(roots), CE_EMBED_C_ROOTS=json.dumps([
        (upstream/x).relative_to(project).as_posix() for x in ['lib/uzlib','lib/re1.5','lib/crypto-algorithms']]))
    return env


def execute(command, project, env, log):
    if log.exists():
        archive=project/'logs';archive.mkdir(exist_ok=True)
        log.rename(archive/(log.stem+'.'+str(time.time_ns())+log.suffix))
    with log.open('w') as stream:
        result=subprocess.run(list(map(str,command)),cwd=project,env=env,
                              stdout=stream,stderr=subprocess.STDOUT,timeout=14400)
    if result.returncode:raise RuntimeError('command failed; see '+str(log))


def build_app(project, env, app):
    members=LOGO_MEMBERS if app=='UCBLogo' else MP_MEMBERS
    objects=[('build/' if (project/'os3k'/(name+'.c')).exists() or name in ['crt0','setjmp']
              else 'compiler-rt/build/')+name+'.o' for name in members]
    sdk_env=dict(env,CE_HEADER_ROOTS=json.dumps(['os3k']))
    sdk_env.pop('CE_EMBED_C_ROOTS',None)
    member_stamp=project/'os3k/build/ce-archive-members.json'
    selection=json.dumps(objects,indent=2)+'\n'
    if not member_stamp.exists() or member_stamp.read_text()!=selection:
        (project/'os3k/build/libos3k.a').unlink(missing_ok=True)
    execute(['make','-j2','-C',project/'os3k','OBJ='+' '.join(objects)],project,sdk_env,project/(app+'-sdk.log'))
    member_stamp.write_text(selection)
    port=project/'applets'/app
    if app=='UCBLogo':
        language=project/'.ce-profile.json'
        stamp=port/'build/ce-language-profile.json';stamp.parent.mkdir(exist_ok=True)
        if not stamp.exists() or stamp.read_bytes()!=language.read_bytes():
            for old in (port/'build').glob('*.o'):old.unlink()
            stamp.write_bytes(language.read_bytes())
        (port/'ce-profile.mk').write_text('$(filter-out build/applet.o build/softmath.o,$(PORT_OBJ)): CPPFLAGS += -include ce_stdio.h\n')
        command=['make','-j2','-C',port,'-f','Makefile','-f','ce-profile.mk']
    else:
        env=configure_mp(project,env)
        command=['make','-j2','-C',port,'VARIANT=extra','BUILD=build/ce-extra','variant']
    execute(command,project,env,project/(app+'-build.log'))
    return port/('build/UCBLogo.OS3KApp' if app=='UCBLogo' else 'build/ce-extra/MicroPython.OS3KApp')


class AcceptanceFailure(RuntimeError):
    def __init__(self,artifacts,image,checks,failures):
        super().__init__('local acceptance failed: '+str(artifacts))
        self.artifacts=artifacts;self.image=image;self.checks=checks;self.failures=failures


def acceptance(project,version,app,image):
    fw=ROOT.parent/'Ghidra/Alphasmart Neo/SmartApplets'
    font=HERE/'build'/version/'fonts/build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.OS3KApp'
    images=[fw/'alphawordplus.os3kapp']
    if app=='MicroPython':
        # Menu position 3 is the canonical MicroPython scenario. The already
        # accepted Hello image occupies position 2; it is not exercised here.
        images.append(HERE/'build'/version/'applets/HelloWorld/build/HelloWorld.OS3KApp')
    images += [image,font]
    baseline=json.loads((HERE/'results.json').read_text())
    prior=next(row for row in baseline['results'] if row['version']==version)
    if prior['status']!='passed':raise ValueError('Hello/font prerequisites have not passed for GCC '+version)
    companions=[font]+([images[1]] if app=='MicroPython' else [])
    expected={Path(row['path']).name:row['sha256'] for row in prior['images']}
    for companion in companions:
        if hashlib.sha256(companion.read_bytes()).hexdigest()!=expected[companion.name]:
            raise ValueError('accepted companion image changed: '+str(companion))
    cases=['logo','logo-graphics','logo-workspace'] if app=='UCBLogo' else ['backspace','editing','terminal','history','completion','interrupts','modes']
    parent=project/('accept-'+app);parent.mkdir(exist_ok=True)
    out=Path(tempfile.mkdtemp(prefix='run-',dir=parent))
    immutable=out/'images';immutable.mkdir()
    staged=[]
    for source in images:
        dest=immutable/source.name;shutil.copyfile(source,dest);staged.append(dest)
    checks={};failures=[]
    for case in cases:
        try:
            execute([sys.executable,ROOT/'tests/mame/asneo/check-repl.py','--no-build','--variant','extra',
                     '--case',case,'--output',out,'--images',*staged],project,os.environ.copy(),out/(case+'-acceptance.log'))
            checks[case]=json.loads((out/case/'results.json').read_text())
        except (RuntimeError,subprocess.SubprocessError) as error:
            failures.append(dict(case=case,error=str(error),artifacts=str(out/case)))
    if failures:raise AcceptanceFailure(out,immutable/image.name,checks,failures)
    return checks,out,immutable/image.name


def audit(project,version,app):
    import hashlib
    from godbolt_cc import read_request
    captures=[]
    for path in sorted(project.rglob('*.ce.json')):
        relative=path.relative_to(project)
        if relative.parts[0] not in ['os3k','applets'] or 'build' not in relative.parts:continue
        record=json.loads(path.read_text())
        assert record['compiler']=='cm68kg'+version.replace('.','')+'0',path
        request=json.loads(read_request(Path(record['cache'])))
        key=hashlib.sha256(json.dumps([record['compiler'],request],sort_keys=True).encode()).hexdigest()
        assert key==record['request_sha256'],path
        captures.append(dict(output=path.relative_to(project).as_posix(),compiler=record['compiler'],
                             request_sha256=key,assembly_sha256=record['assembly_sha256'],cache=record['cache']))
    assert captures
    dest=project/(app+'-remote-compilations.json')
    dest.write_text(json.dumps(captures,indent=2)+'\n')
    return dict(path=str(dest),sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),units=len(captures))


def matrix():
    import argparse, hashlib
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from threading import RLock
    parser=argparse.ArgumentParser(description='Opt-in Godbolt interpreter builds and local deterministic acceptance')
    parser.add_argument('--versions',nargs='+',choices=builder.VERSIONS,default=builder.VERSIONS)
    parser.add_argument('--apps',nargs='+',choices=['UCBLogo','MicroPython'],default=['UCBLogo','MicroPython'])
    parser.add_argument('--fetch',action='store_true')
    parser.add_argument('--jobs',type=int,choices=[1,2],default=1,help='parallel compiler versions; each uses at most two compile clients')
    parser.add_argument('--accept-only',action='store_true')
    parser.add_argument('--resume',action='store_true',help='rebuild the existing staged source snapshot without copying it again')
    parser.add_argument('--retry-blocked',action='store_true',help='attempt clean builds even for saved VM compiler ICEs')
    parser.add_argument('--report',type=Path,default=HERE/'interpreter-results.json')
    args=parser.parse_args()
    probes=HERE/'interpreter-clean-probes.json'
    if not probes.exists():probes=HERE/'interpreter-probes.json'
    blocked={row['version'] for row in json.loads(probes.read_text())['results'] if row['status']=='compiler-ice'} if probes.exists() else set()
    gate=(ROOT/'tools/compiler_driver.py').read_bytes()
    report=dict(status='running',optimization_eligibility_changed=False,gate_sha256=hashlib.sha256(gate).hexdigest(),results=[])
    report_lock=RLock()
    def save():
        with report_lock:
            report['results'].sort(key=lambda r:(builder.VERSIONS.index(r['version']),r['app']))
            args.report.write_text(json.dumps(report,indent=2)+'\n')
    save()
    def run_version(version):
        locks=HERE/'build-interpreters';locks.mkdir(exist_ok=True)
        with (locks/(version+'.lock')).open('w') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            if args.accept_only or (args.resume and (HERE/'build-interpreters'/version/'bin/ce-gcc').exists()):
                project=(HERE/'build-interpreters'/version).resolve()
                env=environment(project,version)
            else:
                project,env=stage(version)
            from source_snapshot import verify
            source_hash=verify(project)
            env['CE_FETCH']=str(int(args.fetch))
            for app in args.apps:
                row=dict(version=version,app=app,status='running',source_snapshot_sha256=source_hash)
                with report_lock:report['results'].append(row);save()
                try:
                    if app=='MicroPython' and version in blocked and not args.retry_blocked:
                        row.update(status='blocked-compiler-ice',evidence=probes.name,acceptance='not run')
                    else:
                        image=project/'applets'/app/('build/UCBLogo.OS3KApp' if app=='UCBLogo' else 'build/ce-extra/MicroPython.OS3KApp')
                        if not args.accept_only:image=build_app(project,env,app)
                        records=[json.loads(p.read_text()) for p in (project/'.relative-calls').glob('*.json')]
                        assert records and all(r.get('rtl_stats')==dict(version=version+'.0',status='unqualified-version') for r in records)
                        assert not any('rtl' in site for r in records for site in r['sites'])
                        assert (project/'tools/compiler_driver.py').read_bytes()==gate==(ROOT/'tools/compiler_driver.py').read_bytes()
                        row['remote_compilations']=audit(project,version,app)
                        checks,artifacts,accepted_image=acceptance(project,version,app,image)
                        row.update(image=str(accepted_image),build_image=str(image),bytes=accepted_image.stat().st_size,
                                   sha256=hashlib.sha256(accepted_image.read_bytes()).hexdigest(),acceptance_artifacts=str(artifacts),
                                   optimization_records=len(records),acceptance=checks,status='passed')
                except (RuntimeError,OSError,ValueError,AssertionError,subprocess.SubprocessError) as error:
                    row.update(status='failed',error=str(error))
                    if isinstance(error,AcceptanceFailure):
                        row.update(image=str(error.image),sha256=hashlib.sha256(error.image.read_bytes()).hexdigest(),
                                   bytes=error.image.stat().st_size,acceptance_artifacts=str(error.artifacts),
                                   partial_acceptance=error.checks,acceptance_failures=error.failures)
                print(version,app,row['status'],flush=True);save()
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures={pool.submit(run_version,version):version for version in args.versions}
        for future in as_completed(futures):
            try:future.result()
            except Exception as error:
                with report_lock:
                    report['results'].append(dict(version=futures[future],app='stage',status='failed',error=str(error)))
                    save()
    failed=any(row['status']=='failed' for row in report['results'])
    blocked=any(row['status']=='blocked-compiler-ice' for row in report['results'])
    report['status']='complete-with-failures' if failed else 'complete-with-compiler-blockers' if blocked else 'complete'
    save()
    return int(failed or blocked)


if __name__=='__main__':sys.exit(matrix())
