#!/usr/bin/env python3
"""Extract only hash-pinned ROM fixtures; never run a downloaded installer."""
from pathlib import Path
import hashlib
import json
import subprocess
import tempfile
import zipfile

HERE=Path(__file__).resolve().parent
WORKSPACE=HERE.parents[4]

def run(args):
 p=subprocess.run(list(map(str,args)),capture_output=True,text=True)
 if p.returncode:raise RuntimeError(p.stdout+'\n'+p.stderr)

def main():
 records=json.loads((HERE/'intermediate-roms.json').read_text())
 for r in records:
  archive=WORKSPACE/r['archive']
  assert hashlib.sha256(archive.read_bytes()).hexdigest()==r['archive_sha256'],archive
  with tempfile.TemporaryDirectory(prefix='neo-rom-extract-')as tmp:
   folder=Path(tmp);installer=folder/'installer';installer.mkdir()
   if archive.suffix.lower()=='.zip':
    with zipfile.ZipFile(archive)as z:
     for member in z.namelist():
      if member.lower().endswith(('.msi','.cab')):
       (installer/Path(member).name).write_bytes(z.read(member))
   else:
    run(['7z','x','-y','-o'+str(installer),archive,'*.msi','*.cab'])
   msi,=list(installer.glob('*.msi'))
   payload=folder/'payload';run(['msiextract','-C',payload,msi])
   for field,hashfield in [('path','sha256'),('small_path','small_sha256')]:
    destination=WORKSPACE/r[field]
    source,=list(payload.rglob(destination.name));blob=source.read_bytes()
    assert hashlib.sha256(blob).hexdigest()==r[hashfield],source
    destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(blob)
  print('PASS extracted '+r['name'],flush=True)

if __name__=='__main__':main()
