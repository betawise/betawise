#!/usr/bin/env python3
"""Run public-memory lifetime probes plus separately labelled native reset evidence."""
from pathlib import Path
import argparse
import json
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
sys.path.insert(0,str(HERE.parent/'syscalls/file'))
from rom_probe import run

def build_applet(folder, ident=0xa1ed, source=None):
    source=source or HERE/'lifetime-applet.c'
    build=folder/'applet';build.mkdir()
    (build/'Makefile').write_text(f'TARGET = Lifetime.OS3KApp\nOBJ = build/probe.o\ninclude {REPO}/Makefile.common\nbuild/probe.o: {source}\n\t@mkdir -p build\n\t$(CC) $(CPPFLAGS) $(CFLAGS) -c $< -o $@\n')
    subprocess.run(['make','-s','-C',str(build),f'CPPFLAGS=-DLIFETIME_APPLET_ID={ident}','ROM_REFERENCES=0'],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    blob=(build/'Lifetime.OS3KApp').read_bytes()
    ram=int.from_bytes(blob[8:12],'big')
    assert ram<0x2000 and len(blob)<0x10000
    symbols={s.split()[2]:int(s.split()[0],16)&0x7fffffff for s in subprocess.check_output(['m68k-linux-gnu-nm',str(build/'Lifetime.elf')],text=True).splitlines() if len(s.split())==3}
    return blob,ram,symbols

def prepare(rom,folder,script):
    blob,ram,symbols=build_applet(folder)
    prefix='local applet={'+','.join(map(str,blob))+'}\n'
    prefix+='local ram_usage='+str(ram)+'\n'
    prefix+='local fields={'+','.join(f'{k}={symbols[k]}'for k in ('marker','focus_count','init_count','last_message','owned','scratch_address','scratch_size'))+'}\n'
    return prefix+script

def native_focus():
    import os
    sys.path.insert(0,str(REPO/'tests/mame/asneo'))
    from check import prepare_session
    with tempfile.TemporaryDirectory(prefix='native-memory-focus-') as temporary:
        out=Path(temporary)
        images=[]
        for ident in (0xa1ed,0xa1ee):
            folder=out/str(ident);folder.mkdir()
            blob,ram,symbols=build_applet(folder,ident)
            images.append(folder/'applet/Lifetime.OS3KApp')
        firmware=REPO.parent/'Ghidra/Alphasmart Neo/SmartApplets'
        emulator=REPO.parent/'mame/neodiag'
        prepare_session(out,firmware,'extra',emulator,images=[firmware/'alphawordplus.os3kapp',*images])
        source='local fields={'+','.join(f'{k}={symbols[k]}'for k in ('marker','focus_count','init_count','owned'))+'}\n'
        source+=(HERE/'native-memory-focus.lua').read_text()
        (out/'focus.lua').write_text(source)
        result=subprocess.run([str(emulator),'asneo','-rompath',str(out/'roms'),'-nvram_directory',str(out/'nvram'),'-cfg_directory',str(out/'cfg'),'-video','none','-sound','none','-nothrottle','-seconds_to_run','60','-autoboot_delay','0','-autoboot_script',str(out/'focus.lua')],cwd=out,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=180)
        assert result.returncode==0 and 'PASS native memory focus' in result.stdout and 'FAIL 'not in result.stdout,result.stdout[-3000:]
        print('PASS native Neo 3.21 Applets-key A/B/A focus switches; owner A5 retained, shared scratch overwritten',flush=True)

def campaign():
    # Each subprocess owns a new temporary output directory, disposed after verification.
    jobs=[('scratch/native vendor local allocator','run.py','verify-evidence.py',[]),
          ('native startup phase (private entry; not a public reset API)','run-lifecycle.py','verify-lifecycle.py',[]),
          ('public preserving compaction','run-public-preserve.py','verify-public-preserve.py',[]),
          ('Manager warm reset/install/remove (packet/NOR adapters)','manager/run.py','manager/verify.py',['--normalize-command-lanes'])]
    for label,runner,verifier,options in jobs:
        with tempfile.TemporaryDirectory(prefix='modern-memory-') as temporary:
            out=Path(temporary)/'run'
            result=subprocess.run([sys.executable,str(HERE/runner),str(out),*options],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=600)
            assert result.returncode==0, result.stdout[-3500:]
            check=subprocess.run([sys.executable,str(HERE/verifier),str(out)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=120)
            assert check.returncode==0,check.stdout[-3500:]
            print('PASS',label,check.stdout.strip()[-500:],flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--campaign',action='store_true',help='also rerun older allocation, startup, compaction and adapted Manager tests')
    parser.add_argument('--native-focus',action='store_true',help='also exercise actual keyboard-driven Neo 3.21 foreground switches')
    args=parser.parse_args()
    subprocess.run(['make','-s','-C',str(REPO/'os3k')],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    run('modern-lifetime','PASS modern lifetime complete',prepare,HERE/'modern-lifetime.lua')
    if args.campaign or args.native_focus:native_focus()
    if args.campaign:campaign()
