#!/usr/bin/env python3
"""Inspect extracted vendor ROMs; --write records a local hash-pinned manifest.

No downloaded installer or ROM code is executed by this script.
"""
from pathlib import Path
import argparse
import hashlib
import json
import re

HERE=Path(__file__).resolve().parent
WORKSPACE=HERE.parents[4]
ROOT=Path('.research-work/neo-rom-versions')
SOURCES=[
 ('manager2','Ghidra/ASManager2.zip','Local supplied installer'),
 ('manager28',str(ROOT/'manager28.iso'),'https://archive.org/details/alphasmart_managerv28forneoandneo2_sftmg28cd'),
 ('manager3_2_2','Ghidra/ASManager3_2_2USPC_12_22.zip','Local supplied installer'),
 ('manager3_4_3FI',str(ROOT/'manager3_4_3FI.zip'),'https://archive.org/details/neo2software'),
]
DISPATCH=rb'\x20\x6f\x00\x02\x30\x10\x02\x80\x00\x00[\x03\x07]\xfc\x41\xf9(.{4})\xd1\xc0\x5c\x8f\x20\x50\x4e\xd0'

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def inspect(folder,archive,source):
 p,=list((WORKSPACE/ROOT/folder/'payload').rglob('OS3KNeoROM.OS3KOS'))
 b=p.read_bytes();base=int.from_bytes(b[80:84],'big')
 headers=[m.start() for m in re.finditer(bytes.fromhex('c0ffeead'),b)
          if b[m.start()+20:m.start()+22]==b'\0\0' and b[m.start()+24:m.start()+30]==b'System']
 h,=headers;name=b[h+24:h+60].split(b'\0')[0].decode()
 version=f'{b[h+60]:x}.{b[h+61]:x}'+chr(b[h+62]).strip(' \0')
 m,=list(re.finditer(DISPATCH,b,re.S));table=int.from_bytes(m[1],'big')
 entry=int.from_bytes(b[table-base+76:table-base+80],'big')
 sig,=list(re.finditer(bytes.fromhex('48e71f083e2f001e'),b));internal=base+sig.start()
 assert not entry or entry==internal
 ranges=list(re.finditer(rb'\x53\x00\x0c\x00\x00([\x05\x06])',b[sig.start():sig.start()+0x600]))
 assert len(ranges)==5 and len({n[1] for n in ranges})==1
 count=ranges[0][1][0]+1
 small=p.with_name('SMALLOS3KNeoROM.OS3KOS')
 return dict(name='neo_'+version.replace('.','_')+('_sc' if name!='System' else ''),
             firmware_version=version,system_name=name,path=str(p.relative_to(WORKSPACE)),
             small_path=str(small.relative_to(WORKSPACE)),sha256=sha(p),small_sha256=sha(small),
             base=base,handler=base+m.start(),table=table,raster_export=entry,
             raster_internal=internal,mode_count=count,build=b[25:46].decode().rstrip('\0'),
             archive=archive,archive_sha256=sha(WORKSPACE/archive),source=source)

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--write',action='store_true');args=parser.parse_args()
 records=[inspect(*s)for s in SOURCES];manifest=HERE/'intermediate-roms.json'
 if args.write:manifest.write_text(json.dumps(records,indent=2)+'\n')
 else:assert records==json.loads(manifest.read_text()),'ROM/archive manifest mismatch'
 for r in records:print(f"PASS {r['name']}: {r['build']}; A04C={r['raster_export']:#x}; internal={r['raster_internal']:#x}; modes 1..{r['mode_count']}")

if __name__=='__main__':main()
