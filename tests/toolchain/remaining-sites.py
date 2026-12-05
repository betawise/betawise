#!/usr/bin/env python3
"""Summarize declared linker sites; optionally reject modeled cycle regressions."""
import argparse
from collections import Counter
import json
from pathlib import Path


def identity(s):
    return (Path(s['archive']).name,Path(s['object']).name,s['section'],s['offset'],s['kind'],
            s['target_name'],s['target_offset'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('reports',type=Path,nargs='+')
    p.add_argument('--baseline',type=Path,help='matching report directory before optimization')
    a=p.parse_args();sites=[];matched=0
    for root in a.reports:
        for file in sorted(root.rglob('*.sites.json')) if root.is_dir() else [root]:
            data=json.loads(file.read_text())
            assert data['version']==1 and data['scope']=='declared relaxation groups'
            current=data['sites'];sites.extend(current)
            if a.baseline:
                old=json.loads((a.baseline/file.relative_to(root)).read_text())['sites']
                bounds={identity(s):s['cycles'] for s in old}
                for s in current:
                    key=identity(s)
                    if key in bounds:
                        matched+=1
                        if s['cycles']>bounds[key]:
                            raise RuntimeError(f'Modeled cycle regression: {file}: {key}: {bounds[key]} -> {s["cycles"]}')
    print('Declared sites:',len(sites),'(unmarked instructions are outside this report)')
    print('Retained padding bytes:',sum(s['padding'] for s in sites))
    for key,count in Counter((s['kind'],s['form'],s['reason']) for s in sites).most_common():
        print(count,*key)
    far=Counter()
    for s in sites:
        if s['form'] in ('full','pc_split') and s['kind']!='branch':
            far[s['target_name']]+=1
    print('Most frequent far targets:',far.most_common(12))
    if a.baseline:print('PASS modeled cycle bounds:',matched,'matching sites')

if __name__=='__main__':main()
