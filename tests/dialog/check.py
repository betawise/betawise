#!/usr/bin/env python3
"""Execute the production helper on three hash-pinned original ROMs."""
from pathlib import Path
import importlib.util
import subprocess
import sys
HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
sys.path.insert(0,str(REPO/'research/syscalls/file'))
from rom_probe import run
spec=importlib.util.spec_from_file_location('lifetime',REPO/'research/memory-allocation/modern-lifetime.py')
lifetime=importlib.util.module_from_spec(spec);spec.loader.exec_module(lifetime)
def prepare(rom,folder,script):
    blob,ram,symbols=lifetime.build_applet(folder,source=HERE/'probe.c')
    return ('local applet={'+','.join(map(str,blob))+'}\nlocal ram_usage='+str(ram)+'\nlocal fields={'+','.join(f'{k}={symbols[k]}' for k in ('probe_pointer','probe_capacity'))+'}\n'+script)
subprocess.run(['make','-s','-C',str(REPO/'os3k')],check=True)
run('dialog-borrow','PASS dialog borrowing helper',prepare,HERE/'probe.lua')
