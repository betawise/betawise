#!/usr/bin/env python3
"""Native Neo 3.15 focus transfer with guarded expiry/cancel/service-stop logging."""
from pathlib import Path
import importlib.util
import os
import subprocess
import sys
import tempfile
HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
spec=importlib.util.spec_from_file_location('memory_lifetime',HERE.parents[1]/'memory-allocation/modern-lifetime.py')
lifetime=importlib.util.module_from_spec(spec);spec.loader.exec_module(lifetime)
sys.path.insert(0,str(REPO/'tests/mame/asneo'))
from check import prepare_session

def main():
    subprocess.run(['make','-s','-C',str(REPO/'os3k')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
    firmware=REPO.parent/'Ghidra/Alphasmart Neo/SmartApplets'
    system=(firmware/'os3kneorom.os3kos').read_bytes()
    # prepare_session also checks the complete original firmware hash.
    assert system[0x424d38-0x410000:0x424d3c-0x410000]==bytes.fromhex('48e70108')
    assert system[0x424d52-0x410000:0x424d5a-0x410000]==bytes.fromhex('13fc000100005d99')
    with tempfile.TemporaryDirectory(prefix='timer-focus-')as temporary:
        out=Path(temporary);images=[]
        for ident in (0xa1ed,0xa1ee):
            folder=out/str(ident);folder.mkdir()
            blob,ram,symbols=lifetime.build_applet(folder,ident,HERE/'timer-focus.c')
            images.append(folder/'applet/Lifetime.OS3KApp')
        emulator=REPO.parent/'mame/neodiag'
        prepare_session(out,firmware,'extra',emulator,images=[firmware/'alphawordplus.os3kapp',*images])
        names=('init_count','focus_count','lost_count','done','timer_record','trace','observed_flag','cancel_target','wait_base_before','wait_base_after','start_status','stopped_status','stopped_handle')
        source='local fields={'+','.join(f'{k}={symbols[k]}'for k in names)+'}\n'+(HERE/'timer-focus.lua').read_text()
        (out/'probe.lua').write_text(source)
        result=subprocess.run([str(emulator),'asneo','-rompath',str(out/'roms'),'-nvram_directory',str(out/'nvram'),'-cfg_directory',str(out/'cfg'),'-video','none','-sound','none','-nothrottle','-seconds_to_run','90','-autoboot_delay','0','-autoboot_script',str(out/'probe.lua')],cwd=out,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=180)
        assert result.returncode==0 and 'PASS timer focus complete' in result.stdout and 'FAIL 'not in result.stdout,result.stdout[-4500:]
        print('\n'.join(line for line in result.stdout.splitlines()if line.startswith(('PASS','TRACE'))))
if __name__=='__main__':main()
