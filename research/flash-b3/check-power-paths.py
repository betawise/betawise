#!/usr/bin/env python3
"""Read-only checks of ROM power/watchdog findings; no hardware qualification."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WS = ROOT.parent
inventory = json.loads((ROOT / 'research/abi-audit/rom-inventory.json').read_text())
small_paths = [
    'Ghidra/Alphasmart 3000/SmartApplets/SMALLOS3KROM.OS3KOS',
    'Ghidra/Alphasmart 3000/SmartApplets/SMALLOS3KNeoROM.OS3KOS',
    'Ghidra/Alphasmart Neo/SmartApplets/smallos3kneorom.os3kos',
]
cases = [
    ('as3000', 0x4C0000, 0x40000, 0x440, 'f7', [0x4D16B8, 0x4D16F6]),
    ('neo_3_01', 0x5C0000, 0x40000, 0x43A, 'fb', [0x5D56E8, 0x5D5726]),
    ('neo_3_15', 0x410000, 0x60000, 0x43A, 'fb', [0x426B48, 0x426B86]),
]
for (name, base, extent, disable, mask, expected), small_path in zip(cases, small_paths):
    entry = next(e for e in inventory if e['name'] == name)
    package = (WS / entry['path']).read_bytes()
    assert hashlib.sha256(package).hexdigest() == entry['sha256'], name
    main = package[:extent]
    small = (WS / small_path).read_bytes()
    assert small[0x420:0x424] == bytes.fromhex('007c2700'), name
    assert small[disable:disable + 6] == bytes.fromhex('31fc0000fb0a'), name
    pattern = bytes.fromhex('2e3cfffff431103c00' + mask + '2047c0101080')
    matches = [base + i for i in range(0, len(main) - len(pattern) + 1, 2)
               if main.startswith(pattern, i)]
    assert matches == expected, (name, matches)
    print(f'PASS {name}: watchdog disable @{0x400000 + disable:06X}; '
          f'GPIO pulse prefixes ' + ', '.join(f'{a:06X}' for a in matches))
    print('  SmallROM SHA256 ' + hashlib.sha256(small).hexdigest())
print('Static byte checks only: no switch inhibition, pin wiring, or runtime proof.')
