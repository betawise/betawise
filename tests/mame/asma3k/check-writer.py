#!/usr/bin/env python3
"""Exercise the shared BetaWriter dialogs/editor using disposable AS3000 RAM."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
WORKSPACE=REPO.parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--no-build',action='store_true')
args=parser.parse_args()
out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
image=REPO/'applets/BetaWriter/build/as3000-private/BetaWriter.OS3KApp'
if not args.no_build:
    with (out/'build.log').open('w')as log:
        subprocess.run(['make','-C',str(REPO/'applets/BetaWriter'),'AS3000=1','PRODUCTION=0','OS3K_OPTIMIZE=objects','OS3K_INTERNAL_ORDERS=0'],stdout=log,stderr=subprocess.STDOUT,check=True)
entry=next(item for item in json.loads((REPO/'research/abi-audit/rom-inventory.json').read_text())if item['name']=='as3000')
rom=WORKSPACE/entry['path'];assert hashlib.sha256(rom.read_bytes()).hexdigest()==entry['sha256']
romdir=out/'roms/asma3k';romdir.mkdir(parents=True)
(romdir/'os3krom.os3kos').symlink_to(rom)
(romdir/'smallos3krom.os3kos').symlink_to(WORKSPACE/'mame/roms/asma3k/smallos3krom.os3kos')
symbols={line.split()[2]:int(line.split()[0],16)&0x7fffffff for line in subprocess.check_output(['m68k-linux-gnu-nm',str(image.with_suffix('.elf'))],text=True).splitlines()if len(line.split())==3}
(out/'run.lua').write_text('local symbols={'+','.join(key+'='+str(value)for key,value in symbols.items()if key.startswith('g_'))+'}\nlocal output='+json.dumps(str(out))+'\n'+(HERE/'WriterHarness.lua').read_text())
with (out/'mame.log').open('w')as log:
    subprocess.run([str(WORKSPACE/'mame/mame'),'asma3k','-rompath',str(out/'roms')+';'+str(WORKSPACE/'mame/roms'),'-nvram_directory',str(out/'nvram'),'-cfg_directory',str(out/'cfg'),'-applet',str(image),'-video','none','-sound','none','-nothrottle','-seconds_to_run','600','-autoboot_delay','0','-autoboot_script',str(out/'run.lua')],stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},timeout=600,check=True)
log=(out/'mame.log').read_text(encoding='latin1')
assert 'PASS AS3000 native writer suite' in log and 'FAIL ' not in log,log[-4000:]
sys.path.insert(0,str(REPO/'tests/mame/asneo'))
from writer_history import split,validate_source
for path in out.glob('file-*.bin'):
    _,root=split(path.read_bytes())
    source=(out/path.name.replace('file-','source-')).read_bytes().decode('latin1')
    validate_source(source,root)
count=log.count('PASS AS3000 writer checkpoint ')
assert count==25,('incomplete AS3000 checkpoints',count)
(out/'results.json').write_text(json.dumps(dict(checkpoints=count,journals='independently replayed',screen='exact native DDRAM and cursor'))+'\n')
print('PASS AS3000 writer shared dialogs, search/replace, list assistance, files and history',count,out)
