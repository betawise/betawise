#!/usr/bin/env python3
"""Hash-pinned static Manager platform-flag audit; no device writes.

Run from any directory. --disassembly prints the reviewed x86 paths.
--check-built checks the platform bit in current BetaWise applet images.
Raw output is disposable. Requires GNU objdump for --disassembly.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ROOT = REPO.parent
MANAGER = ROOT / 'Ghidra/NEOManager3_9_3USPC-extracted/payload/Program Files/AlphaSmart/AlphaSmart Manager 2/AlphaSmartManager2.exe'
SHA256 = '80eb8f777f9c57c942eee02fc0c026b5f5598de736201184e3830c612210d4b7'
PROFILES = {SHA256: ('2.4', 0),
    '0d800ca2d50a0cce5db4a143ac492a82bdd75433316365bddad66a3ff321c5e7': ('2.3', -0x40)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disassembly', action='store_true')
    parser.add_argument('--check-built', action='store_true')
    parser.add_argument('--manager', type=Path, default=MANAGER,
                        help='original 2.3 or 2.4 executable (hash checked)')
    args = parser.parse_args()
    data = args.manager.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    assert digest in PROFILES, 'unreviewed Manager image'
    version, delta = PROFILES[digest]
    pe = struct.unpack_from('<I', data, 60)[0]
    count, optional_size = struct.unpack_from('<H', data, pe+6)[0], struct.unpack_from('<H', data, pe+20)[0]
    sections = [struct.unpack_from('<IIII', data, pe+24+optional_size+40*i+8) for i in range(count)]

    def code(address, size):
        rva = address - 0x400000
        for virtual_size, virtual, raw_size, offset in sections:
            if virtual <= rva < virtual + min(virtual_size, raw_size):
                return data[offset+rva-virtual:offset+rva-virtual+size]
        raise ValueError(hex(address))

    # Reviewed x86 path: parser masks the byte-swapped header flags with 10,
    # setter/getter preserve the resulting Boolean at applet-object offset 54,
    # send-list scan reads it, rejection paths load string IDs F212 and F213.
    assert code(0x452d1f+delta, 9) == bytes.fromhex('8bc783e01033c93c10')
    assert code(0x4546c0+delta, 7) == bytes.fromhex('8b442404894154')
    assert code(0x4546d0+delta, 4) == bytes.fromhex('8b4154c3')
    assert code(0x428b87, 8) == b'\xe8' + struct.pack('<i',0x4546d0+delta-0x428b8c) + bytes.fromhex('83f801')
    assert code(0x4268d9, 5) == bytes.fromhex('6812f20000')
    assert code(0x4268f4, 5) == bytes.fromhex('6813f20000')
    print(f'PASS AlphaSmart Manager {version} static platform path; header bit 0x10 blocks AS3000')
    print('Manager SHA256:', digest)
    for entry in json.loads((REPO/'research/abi-audit/vendor-image-inventory.json').read_text()):
        raw = (ROOT/entry['path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == entry['sha256']
        flags = int.from_bytes(raw[16:20], 'big')
        print(f"{entry['name']}: flags={flags:08x} neo_required={bool(flags & 0x10)} wireless_required={bool(flags & 0x100)}")
    if args.disassembly:
        for start, end in [(0x452cf8+delta,0x452d35+delta), (0x4546c0+delta,0x4546f4+delta),
                           (0x428b40,0x428bc1), (0x42685a,0x426921)]:
            print(subprocess.check_output(['objdump','-d','-Mintel',
                  f'--start-address={start}',f'--stop-address={end}',str(args.manager)],text=True))
    if args.check_built:
        for relative, expected in [
            ('applets/BibleWise/build/KJV/BibleWise.OS3KApp', True),
            ('applets/BrainWise/build/BrainWise.OS3KApp', True),
            ('applets/UCBLogo/build/UCBLogo.OS3KApp', True),
            ('applets/BetaWriter/build/a000/BetaWriter.OS3KApp', True),
            ('applets/BetaWriter/build/as3000-a000/BetaWriter.OS3KApp', False),
        ]:
            raw = (REPO/relative).read_bytes()
            assert raw[:4] == bytes.fromhex('c0ffeead')
            assert int.from_bytes(raw[4:8],'big') == len(raw)
            flags = int.from_bytes(raw[16:20],'big')
            assert bool(flags & 0x10) == expected, (relative,hex(flags))
            print(f'PASS {relative}: flags={flags:08x}')


if __name__ == '__main__':
    main()
