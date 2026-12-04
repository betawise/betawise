#!/usr/bin/env python3
"""Freeze available built assemblies/ELFs for the component comparison."""
import hashlib,json,sys
from pathlib import Path
root=Path(__file__).resolve().parents[2];target=Path(sys.argv[1]).resolve();target.mkdir(parents=True)
assemblies=list((root/'applets/BetaWriter/build').glob('*/*.original.s'))+list((root/'os3k/build').glob('*.original.s'))
elfs=list((root/'applets/MicroPython').glob('build-*/*.elf'))+list((root/'applets/BetaWriter/build').glob('*/*.elf'))+list((root/'fonts/build').glob('*/*.elf'))
manifest=[]
for i,source in enumerate(assemblies+elfs):
 data=source.read_bytes();output=target/(str(i)+'-'+source.name);output.write_bytes(data)
 assert source.read_bytes()==data,'input changed during snapshot: '+str(source)
 manifest.append(dict(source=str(source),file=str(output),kind='elf'if source.suffix=='.elf'else'asm',sha256=hashlib.sha256(data).hexdigest()))
(target/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('Frozen',len(assemblies),'assemblies and',len(elfs),'ELFs')
