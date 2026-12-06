#!/usr/bin/env python3
"""Hash-pinned static evidence for shared versus Neo-2-related ROM changes.

Checks reviewed syscall table boundaries, main-image reservations and precise
TextFormInit/font-pool anchors. This is not an exhaustive semantic ROM diff.
"""
from pathlib import Path
import hashlib
import json
import re
import struct

HERE=Path(__file__).resolve().parent
WORKSPACE=HERE.parents[4]
COUNTS={'neo_3_2':237,'neo_3_4':244,'neo_3_7':278,'neo_3_15':285}


def main():
 records=[r for r in json.loads((HERE/'intermediate-roms.json').read_text()) if r['name'] in COUNTS]
 latest=next(r for r in json.loads((WORKSPACE/'betawise/research/abi-audit/rom-inventory.json').read_text()) if r['name']=='neo_3_15')
 records.append(dict(latest,table=latest['base']+latest['table_offset']))
 images={}
 for r in records:
  raw=(WORKSPACE/r['path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==r['sha256']
  count=COUNTS[r['name']];offset=r['table']-r['base']
  # All four reviewed tables end immediately before this keyboard-map prefix.
  assert raw[offset+count*4:offset+count*4+16]==bytes.fromhex('01020304050607088384878889909192')
  targets=struct.unpack_from('>'+str(count)+'I',raw,offset)
  assert all(not v or r['base']<=v<r['base']+int.from_bytes(raw[84:88],'big') for v in targets)
  images[r['name']]=(r,raw,targets)
  print(f"PASS {r['name']}: {count} table slots; {sum(bool(v)for v in targets)} populated; main payload {int.from_bytes(raw[84:88],'big')//1024} KiB")
 assert images['neo_3_2'][2][19]==0
 for name in ['neo_3_4','neo_3_7','neo_3_15']:assert images[name][2][19]
 for name in ['neo_3_2','neo_3_4']:assert bytes.fromhex('c2fc05e0') not in images[name][1]
 # Real shared text/form parser changes, not merely relocated call addresses.
 r,b,t=images['neo_3_4'];form=b[t[188]-r['base']:t[188]-r['base']+0x200]
 assert bytes.fromhex('4a05660001307a014deb0001') in form
 r,b,t=images['neo_3_7']
 assert b[0x42d6fa-r['base']:0x42d714-r['base']]==bytes.fromhex('4a056600013e486c000161001c0e588f4a8067067a014dec0001')
 assert b[0x42d630-r['base']:0x42d634-r['base']]==bytes.fromhex('0c1400a9')
 assert b[0x43271e-r['base']:0x43275a-r['base']].count(bytes.fromhex('06810000590c'))==2
 assert bytes.fromhex('0c07001465ce') in b[0x43271e-r['base']:0x43275a-r['base']]
 # The validator recognizes actual form markup keywords.
 assert b[0x44502f-r['base']:0x445035-r['base']]==b'INPUT\0'
 r,b,t=images['neo_3_15']
 assert b[0x42edb6-r['base']:0x42edba-r['base']]==bytes.fromhex('0c14009d')
 allocator=b[0x434298-r['base']:0x4342d4-r['base']]
 assert allocator.count(bytes.fromhex('068100007e92'))==2
 assert bytes.fromhex('0c07001465ce') in allocator
 vendor=next(v for v in json.loads((WORKSPACE/'betawise/research/abi-audit/vendor-image-inventory.json').read_text())
             if v['path']=='Ghidra/Alphasmart Neo/SmartApplets/alphawordplus.os3kapp')
 raw=(WORKSPACE/vendor['path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==vendor['sha256']
 assert raw[0x10:0x14]==bytes.fromhex('ff0000ce')
 assert raw[0x12ee8:0x12eee]==bytes.fromhex('a2eca2f0a2f4')
 assert raw[0x1048:0x104a]==bytes.fromhex('207c')
 assert raw[0x104e:0x1052]==bytes.fromhex('4ebb88fe')
 assert 0x104e+int.from_bytes(raw[0x104a:0x104e],'big',signed=True)==0x12eea
 print('PASS original Neo AlphaWord: flags FF0000CE; call 104E -> A2F0 stub 12EEA')
 print('PASS shared TextFormInit: 3.7 adds markup validation; 3.15 changes tested marker A9 -> 9D')
 print('PASS font-dialog pools: 3.7 base 590C; 3.15 base 7E92; each 20 x 1504 = 30080 bytes')
 print('Scope: API additions plus anchored shared-code changes; no wireless-only cutoff established')

if __name__=='__main__':main()
