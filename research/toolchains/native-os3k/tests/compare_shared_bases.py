#!/usr/bin/env python3
"""Diagnostic relinks with shared-base hints removed by stock objcopy.

Selected builds never use this procedure. Instruction bytes are not rewritten;
removing .os3k.regions selects the already-declared full-width fallback groups.
All copied objects, archives and relinked images are disposable.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import shlex
import struct
import subprocess
import sys
import tempfile
from io import BytesIO
from elftools.elf.elffile import ELFFile

HERE=Path(__file__).resolve().parents[1]
SDK=HERE.parents[2]
sys.path.insert(0,str(SDK/'tools'))
sys.path.insert(0,str(SDK/'os3k'))
from elf_reader import Image
from fixups import fixups


def run(args,cwd=None):
    p=subprocess.run([str(x) for x in args],cwd=cwd,capture_output=True,text=True,timeout=300)
    if p.returncode:raise RuntimeError(p.stderr)
    return p


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work',type=Path,default=SDK.parent/'.research-work/os3k-native-toolchain/comparison-full')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args();work=args.work.resolve()
    spec=importlib.util.spec_from_file_location('native_compare',HERE/'compare.py')
    compare=importlib.util.module_from_spec(spec);spec.loader.exec_module(compare)
    corpus=compare.load_corpus(work);digest=corpus.verify()
    results=json.loads((work/'results.json').read_text())
    assert results['native-full']['compiler_sha256']==results['native-fold']['compiler_sha256']
    selected={r['image']:r for r in results['native-full']['images']}
    rows=[]
    with tempfile.TemporaryDirectory(prefix='os3k-no-shared-bases-') as temporary:
        root=Path(temporary);cache={}
        for name,folder,_ in compare.targets():
            if name in ('SDK','fonts'):continue
            cwd=work/'source'/folder
            log=(work/'artifacts/native-full'/(name+'.log')).read_text()
            command=next(shlex.split(line) for line in reversed(log.splitlines())
                         if line.split(' ',1)[0].endswith('/m68k-linux-gnu-ld') and ' --os3k ' in line)
            output=root/(name+'.elf');original=None
            for i,arg in enumerate(command):
                if i and command[i-1]=='-T':command[i]=str(HERE/'os3k-native.lds');continue
                if i and command[i-1]=='-o':original=(cwd/arg).resolve();command[i]=str(output);continue
                p=(cwd/arg).resolve()
                if p.suffix not in ('.o','.a') or not p.is_file():continue
                if p not in cache:
                    copy=root/(str(len(cache))+'-'+p.name)
                    run(['/usr/bin/m68k-linux-gnu-objcopy','-R','.os3k.regions',p,copy])
                    if copy.suffix=='.a':run(['/usr/bin/m68k-linux-gnu-ranlib',copy])
                    cache[p]=copy
                command[i]=str(cache[p])
            run(command,cwd=cwd)
            meta=Image(output);image=ELFFile(BytesIO(output.read_bytes()))
            table=image.get_section_by_name('.data.reloc')
            expected=b''.join(struct.pack('>I',x) for x in fixups(meta))
            assert (table.data() if table else b'')==expected
            flat=output.with_suffix('.bin')
            run(['/usr/bin/m68k-linux-gnu-objcopy','-O','binary',output,flat])
            assert flat.stat().st_size==meta.values['__os3k_rom_size']
            key=str(original.relative_to(work/'source'))
            row=dict(image=key,selected_rom=selected[key]['rom'],without_shared_bases=flat.stat().st_size,
                     saving=flat.stat().st_size-selected[key]['rom'])
            rows.append(row);print(json.dumps(row),flush=True)
    assert corpus.verify()==digest
    record=dict(source_sha256=digest,rows=rows,total_saving=sum(r['saving'] for r in rows))
    if args.output:args.output.write_text(json.dumps(record,indent=2)+'\n')
    print('Aggregate shared-base/placement saving:',record['total_saving'])


if __name__=='__main__':main()
