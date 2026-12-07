#!/usr/bin/env python3
"""Audit completed interpreter reports without running builds or acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import sys

from godbolt_cc import read_request
import interpreters

HERE=Path(__file__).resolve().parent


def source_profile(project,app):
    members=set(interpreters.LOGO_MEMBERS if app=='UCBLogo' else interpreters.MP_MEMBERS)
    profile={}
    for path in sorted(project.rglob('*.ce.json')):
        relative=path.relative_to(project)
        if relative.parts[0]=='os3k':
            if path.name.split('.o.')[0] not in members:continue
        elif relative.parts[:2]!=('applets',app):continue
        record=json.loads(path.read_text());req=json.loads(read_request(Path(record['cache'])))
        flags=[flag for flag in shlex.split(req['options']['userArguments']) if not flag.startswith('-fdump-')]
        # Generated headers are separately preserved in each exact request. The
        # cross-version source comparison covers authored files and C payloads;
        # compiler-dependent preprocessing is part of the selected compiler.
        authored=[item for item in req['files'] if not any(part=='build' or part.startswith('build-') for part in Path(item['filename']).parts)
                  and (relative.parts[0]!='os3k' or item['filename'].startswith('os3k/'))]
        payload=dict(source=req['source'],flags=flags,files=authored)
        profile[relative.as_posix()]=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
    return profile


def failed_evidence(project,row):
    app=row['app'];root=project/('accept-'+app)
    runs=[p for p in root.glob('run-*') if (p/'images').is_dir()]
    if not runs:return row
    run=Path(row['acceptance_artifacts']) if row.get('acceptance_artifacts') else max(runs,key=lambda p:p.stat().st_mtime)
    image=run/'images'/(app+'.OS3KApp')
    if image.exists():row.update(image=str(image),sha256=hashlib.sha256(image.read_bytes()).hexdigest(),bytes=image.stat().st_size)
    row['acceptance_artifacts']=str(run)
    cases=['logo','logo-graphics','logo-workspace'] if app=='UCBLogo' else ['backspace','editing','terminal','history','completion','interrupts','modes']
    checks={};failures=[];not_run=[]
    for case in cases:
        path=run/case
        if (path/'results.json').exists():checks[case]=json.loads((path/'results.json').read_text())
        elif (path/'mame.log').exists():
            log=(path/'mame.log').read_text()
            failures.append(dict(case=case,artifacts=str(path),diagnostic='\n'.join(log.splitlines()[-16:])))
        else:not_run.append(case)
    extra=HERE/'micropython-additional-cases.json'
    if app=='MicroPython' and extra.exists():
        for item in json.loads(extra.read_text())['results']:
            if item['version']==row['version'] and item['status']=='passed':
                if item['case'] in checks:continue
                manifest=json.loads((Path(item['artifacts'])/'manifest.json').read_text())
                tested=next(record['sha256'] for record in manifest if Path(record['path']).name==app+'.OS3KApp')
                if tested!=row.get('sha256'):continue
                checks[item['case']]=item['checks']
                if item['case'] in not_run:not_run.remove(item['case'])
    row.update(partial_acceptance=checks,acceptance_failures=failures,not_run_cases=not_run)
    return row


def audit_oracle(row,baselines):
    root=Path(row['acceptance_artifacts'])
    for case in row['acceptance']:
        path=root/case
        manifest=json.loads((path/'manifest.json').read_text())
        oracle={Path(item['path']).name:item['sha256'] for item in manifest if Path(item['path']).name in ['NeoHarness.lua','NeoLCD.lua','neo_reader.py','check.py']}
        oracle['checks.json']=hashlib.sha256((path/'checks.json').read_bytes()).hexdigest()
        if case not in baselines:baselines[case]=oracle
        assert baselines[case]==oracle,('oracle drift',row['version'],case)
    return hashlib.sha256(json.dumps(baselines,sort_keys=True).encode()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs',type=Path,nargs='+',required=True,help='reports in chronological order; last attempt wins')
    parser.add_argument('--output',type=Path,default=HERE/'interpreter-results.json')
    args=parser.parse_args()
    gate=hashlib.sha256((interpreters.ROOT/'tools/compiler_driver.py').read_bytes()).hexdigest()
    rows={};attempts=[]
    for path in args.inputs:
        report=json.loads(path.read_text());assert report['gate_sha256']==gate,path
        for row in report['results']:
            attempts.append(dict(report=str(path),version=row['version'],app=row['app'],status=row['status']))
            rows[row['version'],row['app']]=dict(row)
    probes=json.loads((HERE/'interpreter-clean-probes.json').read_text())
    for row in probes['results']:
        if row['status']=='compiler-ice':
            rows.setdefault((row['version'],'MicroPython'),dict(version=row['version'],app='MicroPython',status='blocked-compiler-ice',evidence='interpreter-clean-probes.json',acceptance='not run'))
    result=[];baselines={};profiles={};oracles={};sessions=assertions=images=0
    partial_sessions=partial_assertions=0
    verified={};capture_audits={}
    for version in interpreters.builder.VERSIONS:
        project=HERE/'build-interpreters'/version
        for app in ['UCBLogo','MicroPython']:
            row=rows.get((version,app),dict(version=version,app=app,status='not-run'))
            if row['status']=='passed':
                from source_snapshot import verify
                if version not in verified:verified[version]=verify(project)
                row['source_snapshot_sha256']=verified[version]
                image=Path(row['image']);assert hashlib.sha256(image.read_bytes()).hexdigest()==row['sha256'],image
                records=[json.loads(p.read_text()) for p in (project/'.relative-calls').glob('*.json')]
                assert records and all(r.get('rtl_stats')==dict(version=version+'.0',status='unqualified-version') for r in records),version
                assert not any('rtl' in site for r in records for site in r['sites']),version
                if version not in capture_audits:capture_audits[version]=interpreters.audit(project,version,app)
                row['remote_compilations']=capture_audits[version]
                audit_oracle(row,oracles)
                profile=source_profile(project,app)
                if app not in baselines:baselines[app]=profile
                if profile!=baselines[app]:
                    differences=[unit for unit in set(profile)|set(baselines[app]) if profile.get(unit)!=baselines[app].get(unit)]
                    raise ValueError('source/profile drift: '+version+' '+app+' '+str(sorted(differences)))
                profiles[app]=hashlib.sha256(json.dumps(profile,sort_keys=True).encode()).hexdigest()
                row['source_profile_sha256']=profiles[app]
                sessions+=len(row['acceptance']);assertions+=sum(len(checks)for checks in row['acceptance'].values());images+=1
            elif row['status']=='failed':
                row=failed_evidence(project,row)
                if row.get('image'):
                    from source_snapshot import verify
                    if version not in verified:verified[version]=verify(project)
                    row['source_snapshot_sha256']=verified[version]
                    profile=source_profile(project,app)
                    if app in baselines and profile!=baselines[app]:raise ValueError('failed-build source/profile drift: '+version+' '+app)
                    row['source_profile_sha256']=hashlib.sha256(json.dumps(profile,sort_keys=True).encode()).hexdigest()
                partial_sessions+=len(row.get('partial_acceptance',{}))
                partial_assertions+=sum(len(checks) for checks in row.get('partial_acceptance',{}).values())
            result.append(row)
            print(version,app,row['status'],flush=True)
    statuses=[row['status']for row in result]
    complete=all(status in ['passed','blocked-compiler-ice','failed']for status in statuses)
    failed='failed' in statuses
    report=dict(status=('complete-with-failures' if failed else 'complete-with-compiler-blockers') if complete else 'incomplete',
                language_profile={'UCBLogo':'gnu17','MicroPython':'compiler default'},
                source_manifest='interpreter-source-manifest.json',oracle_sha256=hashlib.sha256(json.dumps(oracles,sort_keys=True).encode()).hexdigest(),
                optimization_eligibility_changed=False,gate_sha256=gate,source_profile_sha256=profiles,
                accepted_images=images,accepted_sessions=sessions,offline_assertions=assertions,
                partial_passed_sessions=partial_sessions,partial_offline_assertions=partial_assertions,
                attempts=attempts,results=result)
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(report['status'],images,'images',sessions,'sessions',assertions,'assertions')
    return int(not complete or failed)


if __name__=='__main__':sys.exit(main())
