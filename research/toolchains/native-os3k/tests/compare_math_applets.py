#!/usr/bin/env python3
"""Relink frozen applet objects with experimental math, preserving defaults."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE/'tests'))
from check import elf,symbols


def run(args, **kw):
    p=subprocess.run([str(x) for x in args],capture_output=True,text=True,**kw)
    if p.returncode:raise RuntimeError(str(args)+'\n'+p.stderr)
    return p.stdout


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--work',type=Path,required=True)
    ap.add_argument('--profiles',type=Path,required=True)
    ap.add_argument('--variants',nargs='+',default=['minimal','core','basic','extra'])
    ap.add_argument('--libraries',nargs='+')
    ap.add_argument('--output',type=Path)
    ap.add_argument('--skip-bundled',action='store_true')
    ap.add_argument('--logo-only',action='store_true')
    ap.add_argument('--no-logo',action='store_true')
    a=ap.parse_args();w=a.work.resolve();root=w/'math-comparison';out=a.output.resolve() if a.output else root/'applets';out.mkdir(exist_ok=True)
    pre=str(w/'install/bin/m68k-elf-');gcc=pre+'gcc';ar=pre+'ar';ld=pre+'ld';libgcc=run([gcc,'-print-libgcc-file-name']).strip()
    profiles={name:entry['libraries'] for name,entry in json.loads(a.profiles.read_text()).items()}
    if a.libraries:profiles={name:libs for name,libs in profiles.items() if name in a.libraries}
    pico=out/'pico-bridge.c';pico.write_text('extern int errno; int *__errno(void){return &errno;}\n')
    run([gcc,'-Os','-ffunction-sections','-fdata-sections','-c',pico,'-o',out/'pico-bridge.o'])
    for name in list(profiles):
        if name.startswith('picolibc'):
            profiles[name]=[str(out/'pico-bridge.o'),*profiles[name]]
    rows=[];source=w/'softfloat-comparison/source';app=source/'applets/MicroPython';sdk=source/'os3k/build/libos3k.a'
    def finish(profile,name,cmd,d):
        (d/'link.json').write_text(json.dumps(list(map(str,cmd)),indent=2)+'\n')
        try:
            run(cmd,timeout=300);v=symbols(elf(d/'image.elf'));run([pre+'objcopy','-O','binary',d/'image.elf',d/'image.OS3KApp'])
            row=dict(profile=profile,applet=name,rom=v['__os3k_rom_size'],ram=v['__os3k_ram_size'])
            # Independent packaging oracle; no target code post-processing.
            sys.path.insert(0,str(HERE.parents[2]/'os3k'))
            from fixups import fixups
            import struct
            e=elf(d/'image.elf');section=e.get_section_by_name('.data.reloc')
            assert (section.data() if section else b'')==b''.join(struct.pack('>I',x) for x in fixups(d/'image.elf'))
            assert (d/'image.OS3KApp').stat().st_size==row['rom']
        except RuntimeError as ex:row=dict(profile=profile,applet=name,error=str(ex))
        rows.append(row);print(json.dumps(row),flush=True)
        (out/'results.json').write_text(json.dumps(rows,indent=2)+'\n')
    for variant in ([] if a.logo_only else a.variants):
        build=app/'build'/variant;original=build/'libmicropython.a';members=run([ar,'t',original]).splitlines();counts=Counter(members)
        math_members=[p.name for p in sorted((build/'lib/libm').glob('*.o'))]
        assert math_members and all(counts[n]==1 for n in math_members)
        stripped=out/('libmicropython-'+variant+'.a');shutil.copyfile(original,stripped);run([ar,'d',stripped,*math_members])
        for profile,libs in ([] if a.skip_bundled else [('bundled',[])])+list(profiles.items()):
            d=out/(variant+'-'+profile);d.mkdir(exist_ok=True)
            archive=original if profile=='bundled' else stripped
            cmd=[ld,'--strip-debug','--os3k',build/'MicroPython.o',build/'mphalport.o','-static','-T',HERE/'os3k-native.lds',sdk,'--gc-sections','--emit-relocs','--start-group',archive,sdk,'--end-group','--start-group',sdk,*libs,libgcc,'--end-group','-Map='+str(d/'image.map'),'-o',d/'image.elf']
            finish(profile,'MicroPython '+variant,cmd,d)
    # Full Logo objects omit its compact softmath implementation.
    src=w/'runtime-ab/libgcc-full/source';logo=src/'applets/UCBLogo';sdk=src/'os3k/build/libos3k.a'
    loads=[s[5:] for s in (logo/'build/UCBLogo.map').read_text().splitlines() if s.startswith('LOAD ')]
    objects=[logo/s for s in loads if s.endswith('.o')]
    for profile,libs in ([] if a.no_logo else list(profiles.items())):
        d=out/('logo-'+profile);d.mkdir(exist_ok=True)
        cmd=[ld,'--strip-debug','--os3k','--os3k-size-placement','--gc-sections','--emit-relocs','-static','-T',HERE/'os3k-native.lds',*objects,sdk,'--start-group',sdk,*libs,libgcc,'--end-group','-Map='+str(d/'image.map'),'-o',d/'image.elf']
        finish(profile,'Logo full',cmd,d)
    if any('error' in row for row in rows):
        raise RuntimeError('experimental links failed; see results.json')


if __name__=='__main__':main()
