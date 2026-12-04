#!/usr/bin/env python3
"""Private once-compiled corpus for paired linker-cache measurements."""
import argparse,importlib.util,json
from variants import prepare
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
def experiment():
 spec=importlib.util.spec_from_file_location('link_cache_inputs',ROOT/'tests/rtl-size/run.py')
 module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 module.HERE=HERE/'build';module.BUILD=module.HERE;module.WORK=module.BUILD/'source';module.ART=module.BUILD/'artifacts'
 original=module.environment
 def environment(mode):
  env=original(mode);env.update(OS3K_CLUSTER='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
  return env
 module.environment=environment
 return module
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('action',choices=['stage','build']);a=p.parse_args();m=experiment()
 if a.action=='stage':
  m.stage()
  prepare(m.WORK,m.BUILD/'stages')
  manifest=m.HERE/'source-manifest.json'
  report=json.loads(manifest.read_text())
  report['files']={str(p.relative_to(m.WORK)):m.sha(p)for p in sorted(m.WORK.rglob('*'))if p.is_file()}
  report['stage_override']+='; inverse source patches reconstruct cached baseline tools'
  m.save(manifest,report)
 else:m.run('on')
