"""Test explicit non-strict ELF flags on the unchanged complete VM."""
import hashlib,json,os,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
REAL=HERE.parents[1]/'real-builds'
sys.path.insert(0,str(REAL))
import godbolt_cc
os.environ['CE_FETCH']=str(int('--fetch'in sys.argv))
original=json.loads((REAL/'interpreter-clean-probes.json').read_text())['results'][0]
request=json.loads(godbolt_cc.read_request(Path(original['cache'])))
request['options']['userArguments']+=' -mno-strict-align'
rows=[]
for version in ['13.3','16.2']:
    compiler='cm68kg'+version.replace('.','')+'0'
    key=hashlib.sha256(json.dumps([compiler,request],sort_keys=True).encode()).hexdigest()
    cache=REAL/'cache-interpreters'/compiler/key
    response=godbolt_cc.capture(cache,request,compiler,compact=True)
    rows.append(dict(version=version,code=response['code'],request_sha256=key,cache=str(cache),diagnostic='\n'.join(x['text']for x in response.get('stderr',[]))))
    (HERE/'elf-options-results.json').write_text(json.dumps(dict(kind='compile-feasibility-only',source_modified=False,flags_added=['-mno-strict-align'],results=rows),indent=2)+'\n')
    print(version,response['code'],flush=True)
