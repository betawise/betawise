#!/usr/bin/env python3
"""Diagnostic full build, with one temporary staged-source substitution."""
import hashlib,json,os,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import interpreters
version='16.1'
project=HERE.parent/'build-interpreters'/version
vm=project/'applets/MicroPython/upstream/py/vm.c'
original=vm.read_bytes()
old=b'build_slice_stack_allocated(byte op,'
assert original.count(old)==1
row=dict(version=version,kind='diagnostic-build-only',source_sha256=hashlib.sha256(original).hexdigest(),substitution='build_slice_stack_allocated(byte op, -> build_slice_stack_allocated(int op,')
try:
    vm.write_bytes(original.replace(old,b'build_slice_stack_allocated(int op,'))
    env=interpreters.environment(project,version);env['CE_FETCH']=str(int('--fetch'in sys.argv))
    image=interpreters.build_app(project,env,'MicroPython')
    row.update(status='built',image=str(image))
except Exception as error:
    row.update(status='failed',error=str(error))
finally:
    vm.write_bytes(original)
    (HERE/'widen-build.results.json').write_text(json.dumps(row,indent=2)+'\n')
print(json.dumps(row),flush=True)
