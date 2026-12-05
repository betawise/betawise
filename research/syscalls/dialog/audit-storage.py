#!/usr/bin/env python3
"""Hash-pinned, read-only dialog storage audit. No ROM execution or writes."""
import hashlib
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[4]
INVENTORY = ROOT / 'betawise/research/abi-audit/rom-inventory.json'
PROFILES = {
    'neo_3_01': (0x3e96, 0x3ed6, 0x3fd6, 0x4016, 0x4056, 0x4156),
    'neo_3_15': (0x3ed0, 0x3f10, 0x4010, 0x4050, 0x4090, 0x4190),
}

def main():
    reviewed = 0
    for r in json.loads(INVENTORY.read_text()):
        if r['name'] not in PROFILES:
            continue
        reviewed += 1
        raw = (ROOT / r['path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == r['sha256']
        def code(slot, size):
            entry = struct.unpack_from('>I', raw, r['table_offset']+4*slot)[0]
            return raw[entry-r['base']:entry-r['base']+size]
        tables = PROFILES[r['name']]
        sizes = (64, 256, 64, 64, 256, 256)
        names = ('markers', 'text pointers', 'lengths', 'shortcuts', 'IDs', 'file sizes')
        assert all(a+n == b for a,n,b in zip(tables,sizes,tables[1:]))
        add = code(61, 0x106)
        # Each array is addressed with ADDI.L #base,D0/D1 in DialogAddItem.
        for address in tables:
            assert any(op+address.to_bytes(4,'big') in add for op in (bytes.fromhex('0680'),bytes.fromhex('0681')))
        assert bytes.fromhex('0c140040') in add  # 64-item bound
        getter = code(69,44)
        assert getter[:2] == bytes.fromhex('7000')
        assert getter[8:10] == bytes.fromhex('0680')
        assert int.from_bytes(getter[10:14],'big') == tables[2]
        assert getter[32:34] == bytes.fromhex('0681')
        assert int.from_bytes(getter[34:38],'big') == tables[1]
        assert getter[38:] == bytes.fromhex('204120104e75')  # A0=entry; D0=*entry; RTS
        print(r['name'], 'System',r.get('firmware_version'))
        for name,a,n in zip(names,tables,sizes):
            print(f'  {name}: {a:#06x}..{a+n-1:#06x} ({n} bytes)')
        print('  contiguous tables:',sum(sizes),'bytes; pointer-table onward:',sum(sizes[1:]),'bytes')
        for pattern in ('c2fc05e0','424010073200c2fc05e0','0c07001465ce'):
            hits=[r['base']+m.start() for m in re.finditer(re.escape(bytes.fromhex(pattern)),raw)]
            print('  font-pool signature',pattern,':',','.join(hex(a) for a in hits) or 'absent')
        if r['name']=='neo_3_01':
            assert bytes.fromhex('c2fc05e0') not in raw
        else:
            alloc=raw[0x434298-r['base']:0x4342d4-r['base']]
            assert bytes.fromhex('068100007e92') in alloc
            assert bytes.fromhex('0c07001465ce') in alloc
            print('  font pool: 0x7e92..0xf411; 20 x 1504 = 30080 bytes')
    vendors=json.loads((ROOT/'betawise/research/abi-audit/vendor-image-inventory.json').read_text())
    # Reviewed MSG_KILLFOCUS branch -> cleanup call -> stored-object destructor.
    # These are anchored call paths, not an exhaustive indirect-call census.
    for filename,call,start,count in [
        ('mathfactsoffline.os3kapp',0x3c6,0x758,12),
        ('keywordswireless.os3kapp',0xbae,0x164c4,11),
        ('acceleratedreader.os3kapp',0x3ae,0x9b4,9),
        ('mathfactsinaflash.os3kapp',0x480,0x890,11),
    ]:
        v=next(v for v in vendors if Path(v['path']).name==filename)
        raw=(ROOT/v['path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==v['sha256']
        assert raw[call-6:call-4]==bytes.fromhex('207c')
        assert raw[call:call+4]==bytes.fromhex('4ebb88fe')
        assert call+struct.unpack_from('>i',raw,call-4)[0]==start
        end=raw.index(bytes.fromhex('4e75'),start)+2
        cleanup=raw[start:end]
        load=cleanup.index(bytes.fromhex('287c'))
        target=start+load+6+struct.unpack_from('>i',cleanup,load+2)[0]
        assert raw[target:target+2]==bytes.fromhex('a418') # slot 262, Destroy
        assert cleanup.count(bytes.fromhex('4e94'))==count
        print(filename, f'kill-focus cleanup {start:#x}: {count} stored-pointer Destroy calls')
    assert reviewed == 2, 'both Neo profiles are required'
    print('PASS static storage audit; borrowing lifetime and alternate old-ROM implementations are not certified')

if __name__ == '__main__':
    main()
