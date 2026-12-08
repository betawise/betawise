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
parser.add_argument('--image',type=Path)
parser.add_argument('--no-build',action='store_true')
parser.add_argument('--dictionary',choices=['small','large'],default='small')
parser.add_argument('--case',choices=['word-limit','foundation','spelling','thesaurus','fonts','catalog'],default='foundation')
args=parser.parse_args()
out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
if args.image and not args.no_build:parser.error('--image requires --no-build')
image=args.image.resolve() if args.image else REPO/'applets/BetaWriter/build/as3000-a000/BetaWriter.OS3KApp'
if not args.no_build:
    with (out/'build.log').open('w')as log:
        subprocess.run(['make','-C',str(REPO/'applets/BetaWriter'),'AS3000=1','PRODUCTION=1','OS3K_OPTIMIZE=objects','OS3K_INTERNAL_ORDERS=0'],stdout=log,stderr=subprocess.STDOUT,check=True)
entry=next(item for item in json.loads((REPO/'research/abi-audit/rom-inventory.json').read_text())if item['name']=='as3000')
rom=WORKSPACE/entry['path'];assert hashlib.sha256(rom.read_bytes()).hexdigest()==entry['sha256']
romdir=out/'roms/asma3k';romdir.mkdir(parents=True)
(romdir/'os3krom.os3kos').symlink_to(rom)
(romdir/'smallos3krom.os3kos').symlink_to(WORKSPACE/'mame/roms/asma3k/smallos3krom.os3kos')
symbols={line.split()[2]:int(line.split()[0],16)&0x7fffffff for line in subprocess.check_output(['m68k-linux-gnu-nm',str(image.with_suffix('.elf'))],text=True).splitlines()if len(line.split())==3}
if args.case in ('word-limit','spelling','thesaurus'):
    flash=bytearray(b'\xff'*0x100000)
    full=rom.read_bytes();small=(WORKSPACE/'mame/roms/asma3k/smallos3krom.os3kos').read_bytes()
    flash[:len(small)]=small;flash[0xc0000:]=full[:0x40000];flash[0x4000:0x4000+len(full)-0x40000]=full[0x40000:]
    position=0x8000
    spell_size=args.dictionary.title() if args.case=='spelling' else 'Small'
    thesaurus_size=args.dictionary.title() if args.case=='thesaurus' else 'Small'
    providers=[image,WORKSPACE/f'Ghidra/Alphasmart 3000/SmartApplets/SpellCheck {spell_size} USA.OS3KApp',WORKSPACE/f'Ghidra/Alphasmart 3000/SmartApplets/Thesaurus {thesaurus_size} USA.OS3KApp']
    for provider in providers:
        data=provider.read_bytes();assert data[:4]==bytes.fromhex('c0ffeead')and int.from_bytes(data[4:8],'big')==len(data)
        flash[position:position+len(data)]=data;position+=len(data)
    assert position<0xc0000
    # MAME stores this device's native uint16 words in host byte order.
    flash[::2],flash[1::2]=flash[1::2],flash[::2]
    target=out/'nvram/asma3k';target.mkdir(parents=True);(target/'flash').write_bytes(flash)
provided_words=''
if args.case=='thesaurus':
    sys.path.insert(0,str(REPO/'tests/mame/asneo'))
    from word_menu_reference import dictionary
    thesaurus=dictionary(providers[2])
    group=thesaurus.lookup(b'happy')[0]
    words=[thesaurus.words[word].decode('latin1')for word in group[4]]
    provided_words='local provided_pleasant_words={'+','.join(json.dumps(word)for word in words)+'}\n'
(out/'run.lua').write_text(provided_words+'local case_name='+json.dumps(args.case)+'\n'+'local symbols={'+','.join(key+'='+str(value)for key,value in symbols.items()if key.startswith('g_')or key in ('word_tool_phase','BorrowForegroundStorage','ProcessMessage','word_scratch','cache_kind','choice','choice_count'))+'}\nlocal output='+json.dumps(str(out))+'\n'+(HERE/'WriterHarness.lua').read_text())
with (out/'mame.log').open('w')as log:
    subprocess.run([str(WORKSPACE/'mame/mame'),'asma3k','-rompath',str(out/'roms')+';'+str(WORKSPACE/'mame/roms'),'-nvram_directory',str(out/'nvram'),'-cfg_directory',str(out/'cfg'),'-applet',str(image),'-video','none','-sound','none','-nothrottle','-seconds_to_run','600','-autoboot_delay','0','-autoboot_script',str(out/'run.lua'), '-noreadconfig'],stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},timeout=600,check=True, cwd=out.resolve())
log=(out/'mame.log').read_text(encoding='latin1')
assert 'PASS AS3000 native writer suite' in log and 'FAIL ' not in log,log[-4000:]
sys.path.insert(0,str(REPO/'tests/mame/asneo'))
from writer_history import split,validate_source
for path in out.glob('file-*.bin'):
    _,root=split(path.read_bytes())
    source=(out/path.name.replace('file-','source-')).read_bytes().decode('latin1')
    validate_source(source,root)
count=log.count('PASS AS3000 writer checkpoint ')
assert count==(14 if args.case=='word-limit' else 25 if args.case=='foundation' else 19 if args.case=='catalog' else 13 if args.case=='fonts' else 16),('incomplete AS3000 checkpoints',count)
(out/'results.json').write_text(json.dumps(dict(checkpoints=count,journals='independently replayed',screen='exact native DDRAM and cursor'))+'\n')
print('PASS AS3000 writer shared dialogs, search/replace, list assistance, files and history',count,out)
