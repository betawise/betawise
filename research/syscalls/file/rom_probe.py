#!/usr/bin/env python3
"""Shared disposable original-ROM runner for focused file contract probes."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
WORKSPACE = REPO.parent
def run(stem, marker, prepare=None, template=None):
    inventory = json.loads((REPO / 'research/abi-audit/rom-inventory.json').read_text())
    with tempfile.TemporaryDirectory(prefix=stem + '-') as temporary:
        root = Path(temporary)
        for rom in inventory:
            firmware = WORKSPACE / rom['path']
            assert hashlib.sha256(firmware.read_bytes()).hexdigest() == rom['sha256']
            neo = rom['name'] != 'as3000'
            folder = root / rom['name']
            folder.mkdir()
            rompath = folder / 'roms/asneo'
            rompath.mkdir(parents=True)
            old = rom['name'] == 'neo_3_01'
            if neo:
                loader = WORKSPACE / 'Ghidra/Alphasmart Neo/SmartApplets'
                for filename in ('os3kneorom.os3kos', 'smallos3kneorom.os3kos'):
                    (rompath / filename).symlink_to(loader / filename)
                if old:
                    # Older flat package uses a different flash map from Neo 3.21.
                    system = firmware.read_bytes()
                    small = (firmware.parent / 'SMALLOS3KNeoROM.OS3KOS').read_bytes()
                    flash = bytearray(b'\xff' * 0x400000)
                    flash[:len(small)] = small
                    flash[0x1c0000:0x200000] = system[:0x40000]
                    flash[0x6000:0x6014] = system[0x40000:0x40014]
                    nvram = folder / 'nvram/asneo'
                    nvram.mkdir(parents=True)
                    (nvram / 'flashnv').write_bytes(flash)
                    cfg = folder / 'cfg'
                    cfg.mkdir()
                    (cfg / 'asneo.cfg').write_text('<mameconfig version="10"><system name="asneo"><input><port tag=":NOR_PROFILE" type="CONFIG" mask="1" defvalue="0" value="1" /></input></system></mameconfig>')
            script = folder / 'probe.lua'
            source = (template or HERE / (stem + '.lua')).read_text().replace('@NEO@', str(neo).lower()).replace('@OLD@', str(old).lower())
            if prepare is not None:
                source = prepare(rom, folder, source)
            script.write_text(source)
            command = [WORKSPACE / 'mame' / ('neodiag' if neo else 'mame'),
                       'asneo' if neo else 'asma3k', '-rompath', folder / 'roms' if neo else WORKSPACE / 'mame/roms',
                       '-nvram_directory', folder / 'nvram', '-cfg_directory', folder / 'cfg',
                       '-video', 'none', '-sound', 'none', '-nothrottle', '-seconds_to_run', '30',
                       '-autoboot_delay', '0', '-autoboot_script', script]
            result = subprocess.run(list(map(str, command)), cwd=folder,
                                    env={**os.environ, 'SDL_VIDEODRIVER': 'dummy'},
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120)
            log = result.stdout
            assert result.returncode == 0 and marker in log and 'FAIL' not in log and 'LUA ERROR' not in log, log
            print(rom['name'], flush=True)
            print('\n'.join(line for line in log.splitlines() if line.startswith('PASS')), flush=True)
