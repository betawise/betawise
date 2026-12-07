#!/usr/bin/env python3
"""Test a source-only diagnostic workaround; never alter staged production source."""
import gzip,hashlib,json,os,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import godbolt_cc
os.environ['CE_FETCH']=str(int('--fetch'in sys.argv))
original=json.loads((HERE.parent/'interpreter-clean-probes.json').read_text())['results'][-1]
request=json.loads(godbolt_cc.read_request(Path(original['cache'])))
old='build_slice_stack_allocated(byte op,'
assert request['source'].count(old)==1
request['source']=request['source'].replace(old,'build_slice_stack_allocated(int op,')
rows=[]
for version in ['16.1','16.2']:
    compiler='cm68kg'+version.replace('.','')+'0'
    key=hashlib.sha256(json.dumps([compiler,request],sort_keys=True).encode()).hexdigest()
    cache=HERE.parent/'cache-interpreters'/compiler/key
    response=godbolt_cc.capture(cache,request,compiler,compact=True)
    diagnostic='\n'.join(x['text']for x in response.get('stderr',[]))
    rows.append(dict(version=version,code=response['code'],diagnostic=diagnostic,cache=str(cache)))
    (HERE/'widen-vm.results.json').write_text(json.dumps(dict(kind='compile-feasibility-only',results=rows),indent=2)+'\n')
    print(version,response['code'],diagnostic[-2600:],flush=True)
