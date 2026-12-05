#!/usr/bin/env python3
"""Launch unmodified vendor Neo AlphaWord on AS3000 using disposable MAME state."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ROOT = REPO.parent


def main():
    roms = json.loads((REPO/'research/abi-audit/rom-inventory.json').read_text())
    system = next(r for r in roms if r['name']=='as3000')
    images = json.loads((REPO/'research/abi-audit/vendor-image-inventory.json').read_text())
    image = next(r for r in images if r['path']=='Ghidra/Alphasmart Neo/SmartApplets/alphawordplus.os3kapp')
    for entry in [system,image]:
        assert hashlib.sha256((ROOT/entry['path']).read_bytes()).hexdigest()==entry['sha256']
    print('System SHA256:',system['sha256'])
    print('Applet SHA256:',image['sha256'])
    with tempfile.TemporaryDirectory(prefix='neo-alphaword-as3000-') as folder:
        out=Path(folder)
        romdir=out/'roms/asma3k';romdir.mkdir(parents=True)
        (romdir/'os3krom.os3kos').symlink_to(ROOT/system['path'])
        small=ROOT/'mame/roms/asma3k/smallos3krom.os3kos'
        (romdir/'smallos3krom.os3kos').symlink_to(small)
        result=subprocess.run([str(ROOT/'mame/mame'),'asma3k',
            '-rompath',str(out/'roms')+';'+str(ROOT/'mame/roms'),
            '-nvram_directory',str(out/'nvram'),'-cfg_directory',str(out/'cfg'),
            '-applet',str(ROOT/image['path']),'-video','none','-sound','none',
            '-nothrottle','-seconds_to_run','150','-autoboot_delay','0',
            '-autoboot_script',str(HERE/'neo-alphaword-as3000.lua')],
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,
            env={**os.environ,'SDL_VIDEODRIVER':'dummy'},timeout=180)
        lines=[line for line in result.stdout.splitlines() if line.startswith(('PASS ','FAIL '))]
        if result.returncode or not any(line.startswith('PASS ')for line in lines) or any(line.startswith('FAIL ')for line in lines):
            raise AssertionError(result.stdout[-6000:])
        print('\n'.join(lines))


if __name__=='__main__':
    main()
