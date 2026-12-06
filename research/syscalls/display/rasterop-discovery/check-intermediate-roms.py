#!/usr/bin/env python3
"""Execute four A04C modes on hash-pinned intermediate Neo ROMs in MAME.

Uses disposable flash/RAM, normal cursor APIs and exact local pixel/capture
assertions. Images with empty dispatch slots are inspected but never called.
"""
from pathlib import Path
import importlib.util
import json
import tempfile

HERE=Path(__file__).resolve().parent

def module(name,filename):
 spec=importlib.util.spec_from_file_location(name,HERE/filename)
 mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

def main():
 scan=module('scan','scan-intermediate-roms.py')
 records=[scan.inspect(*s)for s in scan.SOURCES]
 assert records==json.loads((HERE/'intermediate-roms.json').read_text())
 discovery=module('discovery','check.py');rectangle=module('rectangle','check-rectangle.py')
 geometries=[(0,0,264,64),(0,0,252,65),(131,7,2,2),(130,3,5,17),
             (132,1,132,62),(263,64,1,1),(1,1,31,9),(0,63,264,1)]
 fixtures=[(*g,mode)for g in geometries for mode in range(4)]
 with tempfile.TemporaryDirectory(prefix='neo-rom-modes-')as tmp:
  out=Path(tmp)
  # Exactly the production syscall opcode. The A-line handler tail-jumps to
  # the ROM routine, which returns to the supplied caller address.
  (out/'entry.s').write_text('.text\n.global rectangle_pixels\nrectangle_pixels:\n .word 0xa04c\n')
  discovery.run(['m68k-linux-gnu-as','-m68000',out/'entry.s','-o',out/'entry.o'])
  for r in records:
   if not r['raster_export']:
    print(f"PASS {r['name']}: empty A04C slot; not executed",flush=True);continue
   folder=out/r['name'];folder.mkdir()
   def probe(blob,vector,label):
    return rectangle.lua_probe(blob,vector,fixtures,'capture-'+label,label=label,firmware=True)
   discovery.mame(folder,out/'entry.o',[r],probe_script=probe,entry='rectangle_pixels')
   print(f"PASS {r['name']}: {len(fixtures)} native A04C pixel/capture cases",flush=True)

if __name__=='__main__':main()
