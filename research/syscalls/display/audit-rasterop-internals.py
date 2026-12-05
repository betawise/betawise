#!/usr/bin/env python3
"""Read-only, hash-pinned comparison of Neo internal raster implementations.

Requires m68k-linux-gnu-objdump. Prints focused disassembly; redirect to /tmp
if desired. Does not execute ROM code or modify images or saved sessions.
"""
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PROFILES = {
    'neo_3_01': (0x5cffac, 0x5d010e, 0x5d05e2, 0x5d019e, 0x5d020a, 0x5d01c2, 6),
    'neo_3_21': (0x420c20, 0x420d82, 0x421290, 0x420e0e, 0x420e88, 0x420e30, 7),
}


def disassemble(path, base, start, end):
    return subprocess.check_output([
        'm68k-linux-gnu-objdump', '-D', '-b', 'binary', '-m', 'm68k',
        f'--adjust-vma={base}', f'--start-address={start}',
        f'--stop-address={end}', str(path)], text=True)


def main():
    inventory = json.loads((HERE.parents[1] / 'abi-audit/rom-inventory.json').read_text())
    for rom in inventory:
        if rom['name'] not in PROFILES:
            continue
        path = ROOT / rom['path']
        raw = path.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == rom['sha256']
        entry, left, right, switch_start, switch_end, table, count = PROFILES[rom['name']]
        exported = struct.unpack_from('>I', raw, rom['table_offset'] + 19 * 4)[0]
        assert exported == (0 if count == 6 else entry)
        print(f"{rom['name']} SHA256={rom['sha256']} A04C={exported:#x}")
        print(f'Internal entry={entry:#x}; left={left:#x}; right={right:#x}')
        # Validate the operation-minus-one range check and the reviewed table.
        switch = raw[switch_start-rom['base']:switch_end-rom['base']]
        assert bytes.fromhex('53000c00') + (count-1).to_bytes(2, 'big') in switch
        targets = [table + struct.unpack_from('>h', raw, table-rom['base']+2*i)[0]
                   for i in range(count)]
        print('Operation cases:', {i+1: hex(t) for i, t in enumerate(targets)})
        print(disassemble(path, rom['base'], entry, left))
        print(disassemble(path, rom['base'], switch_start, switch_end))
        # Linear-disassembly reference candidates; reviewed display-code calls
        # substantiate internal use. This is not an exhaustive control-flow scan.
        assembly = disassemble(path, rom['base'], rom['base'], rom['base']+len(raw))
        calls = [line for line in assembly.splitlines()
                 if re.search(r'\b(?:jsr|bsr\w*)\s+0x' + f'{entry:x}' + r'\b', line)]
        print(f'Direct call candidates ({len(calls)}):')
        print('\n'.join(calls))


if __name__ == '__main__':
    main()
