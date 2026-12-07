#!/usr/bin/env python3
"""Cached CE crash probes, using reduced self-contained C and explicit flags."""
import argparse,hashlib,json,os,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import godbolt_cc

def probe(version,source,flags):
    req=dict(source=source,options=dict(userArguments=flags+' -g0',compilerOptions={},filters=dict(binary=False,binaryObject=False,commentOnly=False,directives=False,labels=False,trim=False,libraryCode=False,demangle=False,intel=False)))
    compiler='cm68kg'+version.replace('.','')+'0'
    key=hashlib.sha256(json.dumps([compiler,req],sort_keys=True).encode()).hexdigest()
    cache=HERE.parent/'cache-interpreters'/compiler/key
    response=godbolt_cc.capture(cache,req,compiler,compact=True)
    diagnostic='\n'.join(x['text']for x in response.get('stderr',[]))
    return dict(version=version,status='ice'if 'internal compiler error:'in diagnostic else'compiled'if response['code']==0 else'failed',code=response['code'],diagnostic=diagnostic,cache=str(cache),request_sha256=key)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('spec',type=Path);ap.add_argument('--fetch',action='store_true');ap.add_argument('--verify',action='store_true',help='fail if any result differs from the spec expected matrix');args=ap.parse_args()
    mismatches=[]
    os.environ['CE_FETCH']=str(int(args.fetch));spec=json.loads(args.spec.read_text());rows=[]
    for case in spec['cases']:
        source=case.get('source')or(HERE/case['file']).read_text()
        for version in case.get('versions',spec.get('versions',['13.1','16.1'])):
            row=probe(version,source,case.get('flags',spec.get('flags','-m68000 -msoft-float -malign-int -msep-data -fomit-frame-pointer -Os')));row['case']=case['name'];rows.append(row)
            if args.verify:
                expected=case['expected'][version]
                if row['status']!=expected:mismatches.append((case['name'],version,expected,row['status']))
            args.spec.with_suffix('.results.json').write_text(json.dumps(dict(results=rows),indent=2)+'\n');print(case['name'],version,row['status'],flush=True)
    if mismatches:raise SystemExit('unexpected compiler results: '+str(mismatches))
if __name__=='__main__':main()
