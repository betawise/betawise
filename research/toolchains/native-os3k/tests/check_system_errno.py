#!/usr/bin/env python3
"""Read-only validation of errno-address discovery in inventoried ROMs.

This replays the known dispatcher shape from ROM bytes; it does not write
firmware RAM or qualify a new runtime API on unknown/hooked dispatchers.
"""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[5]
INVENTORY=ROOT/'betawise/research/abi-audit/rom-inventory.json'
EXPECTED={'as3000':0x4550,'neo_3_01':0x58a0,'neo_3_21':0x1189e}


def discover(rom,base,handler):
    def read(address,n):
        offset=address-base
        assert 0<=offset<=len(rom)-n,hex(address)
        return rom[offset:offset+n]
    code=read(handler,26)
    assert code[:8]==bytes.fromhex('206f000230100280')
    assert code[8:12] in (bytes.fromhex('000003fc'),bytes.fromhex('000007fc'))
    assert code[12:14]==bytes.fromhex('41f9')
    assert code[18:26]==bytes.fromhex('d1c05c8f20504ed0')
    table=int.from_bytes(code[14:18],'big')
    getter=int.from_bytes(read(table+203*4,4),'big')
    body=read(getter,8)
    assert body[:2]==bytes.fromhex('2039') and body[6:]==bytes.fromhex('4e75')
    address=int.from_bytes(body[2:6],'big')
    assert address%2==0
    return table,getter,address


def main():
    for row in json.loads(INVENTORY.read_text()):
        rom=(ROOT/row['path']).read_bytes()
        assert hashlib.sha256(rom).hexdigest()==row['sha256']
        table=row['base']+row['table_offset']
        mask='000007fc' if row['name']=='neo_3_21' else '000003fc'
        signature=bytes.fromhex('206f000230100280'+mask+'41f9')+table.to_bytes(4,'big')+bytes.fromhex('d1c05c8f20504ed0')
        offsets=[n for n in range(0,len(rom)-len(signature)+1,2) if rom[n:n+len(signature)]==signature]
        assert len(offsets)==1,(row['name'],offsets)
        found_table,getter,address=discover(rom,row['base'],row['base']+offsets[0])
        assert found_table==table and getter==row['targets'][203]
        assert address==EXPECTED[row['name']]
        print(f"PASS {row['name']}: getter={getter:08x}, errno={address:08x}; MOVE.L absolute,D0; RTS")


if __name__=='__main__':main()
