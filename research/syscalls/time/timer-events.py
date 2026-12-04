#!/usr/bin/env python3
"""Three-ROM controlled timer events; private stop is explicitly diagnostic."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
sys.path.insert(0,str(HERE.parent/'file'))
from rom_probe import run

def prepare(rom,folder,script):
    data=(REPO.parent/rom['path']).read_bytes()
    stop=rom['targets'][58]+0x1ce
    offset=stop-rom['base']
    assert data[offset:offset+4]==bytes.fromhex('48e70108')
    assert data[offset+0x1a:offset+0x1e]==bytes.fromhex('13fc0001')
    return f'local service_stop={stop}\n'+script
if __name__=='__main__':run('timer-events','PASS controlled timer events complete',prepare,HERE/'timer-events.lua')
