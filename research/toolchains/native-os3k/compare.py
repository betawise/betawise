#!/usr/bin/env python3
"""Freeze current SDK inputs and compare Python, native GOT, and full-width native groups.

Python orchestrates builds/measurements only. Native target compilation and
packaging run directly through GCC, ld, and unmodified system objcopy.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
SDK = HERE.parents[2]
DEFAULT_WORK = SDK.parent / '.research-work/os3k-elf-toolchain/softfloat-comparison'


def load_corpus(work):
    spec = importlib.util.spec_from_file_location('os3k_corpus', SDK/'tests/rtl-size/run.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.HERE = m.BUILD = work
    m.WORK = work/'source'
    m.ART = work/'artifacts'
    return m


def targets():
    return [('SDK', 'os3k', []), ('fonts', 'fonts', [])] + [
        (app, 'applets/'+app, []) for app in
        ('HelloWorld', 'DebugTool', 'FileManager', 'UCBLogo')
    ] + [('BibleWise-KJV', 'applets/BibleWise', ['VERSION=KJV'])] + [
        ('MicroPython-'+variant, 'applets/MicroPython', ['VARIANT='+variant])
        for variant in ('minimal', 'core', 'basic', 'extra')
    ]


def runtime_names(builtins, logo_math, micropython_math):
    names = ['libgcc.a'] if builtins == 'libgcc' else []
    if logo_math == 'full' or micropython_math == 'standalone':
        names = ['libm.a', 'libos3k-support.a'] + names
    return names


def native_overlay(m, prefix, relative, placement=True, size_placement=False, target="m68k-linux-gnu", runtime=False, logo_math="compact", builtins="libgcc", micropython_math="bundled"):
    # Check optional libraries before touching the private source overlay.
    libraries = []
    if runtime:
        compiler = str(prefix/(target+'-gcc'))
        library_names = runtime_names(builtins, logo_math, micropython_math)
        libraries = [subprocess.check_output([compiler, '-print-file-name='+name], text=True).strip()
                     for name in library_names]
        if not all(Path(x).is_file() for x in libraries):
            raise RuntimeError('Missing runtime archive; shared math is disabled by default. Build the explicit build.sh math stage before requesting full/standalone math.')
    paths = ['Makefile.common', 'os3k/os3k.lds', 'fonts/Makefile',
             'applets/MicroPython/Makefile', 'os3k/crt0.S', 'os3k/Makefile', 'applets/UCBLogo/Makefile',
             'applets/UCBLogo/port_stdio.h', 'applets/UCBLogo/runtime.c']
    saved = {p: (m.WORK/p).read_bytes() for p in paths}
    text = saved['Makefile.common'].decode()
    a = text.index('ifeq ($(OS3K_FIXUPS):$(OS3K_PACKAGE_SOLVER),1:1)')
    b = text.index('\nCLEAN_SUBDIRS', a)
    text = text[:a] + '''\t$(LD) --os3k $(OBJ) $(LDFLAGS) -o $(basename $@).elf -Map=$(basename $@).map
\t/usr/bin/m68k-linux-gnu-objcopy -O binary $(basename $@).elf $@
''' + text[b:]
    text = text.replace('$(LD) --os3k ', '$(LD) --os3k --os3k-report ' + ('' if placement else '--os3k-no-place '))
    if size_placement:
        text = text.replace('$(LD) --os3k ', '$(LD) --os3k --os3k-size-placement ')
    text = text.replace('/usr/bin/m68k-linux-gnu-objcopy',str(prefix/(target+'-objcopy')))
    # Metadata stamps belong to the Python adapter, not this frozen native run.
    text = text.replace('include $(TOP)/tools/compiler-mode.mk',
                        'OS3K_MODE_DIR = build\nOS3K_COMPILER_STAMP =\nOS3K_LINK_STAMP =')
    text += '\nCC = '+str(prefix/(target+'-gcc'))+'\n'
    text += 'LD = '+str(prefix/(target+'-ld'))+'\n'
    if target == 'm68k-elf' and not relative:
        text += 'CFLAGS += -mno-os3k-relax\n'
    if relative:
        text += 'CFLAGS += -mos3k-relax\n'
        shutil.copyfile(HERE/'crt0-native.S', m.WORK/'os3k/crt0.S')
    if runtime:
        text += '\nOS3K_RUNTIME_LIBS := '+ ' '.join(libraries) +'\n'
        text = text.replace('$(LDFLAGS) -o', '$(LDFLAGS) --start-group $(OS3K_LIB) $(OS3K_RUNTIME_LIBS) --end-group -o')
        path = m.WORK/'os3k/Makefile'
        if builtins=='libgcc':
            path.write_text(path.read_text().replace('include compiler-rt/builtins.mk', 'CRT_OBJECTS ='))
    (m.WORK/'Makefile.common').write_text(text)
    shutil.copyfile(HERE/'os3k-native.lds', m.WORK/'os3k/os3k.lds')
    path = m.WORK/'fonts/Makefile'
    path.write_text(path.read_text().replace('filter-out -msep-data,',
                                            'filter-out -msep-data -mos3k-relax,'))
    if target == 'm68k-elf':
        path.write_text(path.read_text().replace('CFLAGS :=', 'CFLAGS := -mno-sep-data -mno-os3k-relax', 1))
    if relative:
        path = m.WORK/'applets/MicroPython/Makefile'
        path.write_text(path.read_text().replace('CFLAGS += -DMICROPY_CONFIG_ROM_LEVEL=',
                                                 'CFLAGS += -mos3k-relax\nCFLAGS += -DMICROPY_CONFIG_ROM_LEVEL='))
    if runtime:
        for name in ('port_stdio.h','runtime.c'):
            shutil.copyfile(SDK/'applets/UCBLogo'/name,m.WORK/'applets/UCBLogo'/name)
        path = m.WORK/'applets/UCBLogo/Makefile'
        if logo_math == 'full':
            path.write_text(path.read_text().replace('build/runtime.o build/softmath.o $(addprefix', 'build/runtime.o $(addprefix',1))
        path = m.WORK/'applets/MicroPython/Makefile'
        mptext=path.read_text()
        if micropython_math=='standalone':
            mptext=mptext.replace('LIBM_OBJ := $(addprefix $(BUILD)/lib/libm/,$(LIBM_SRC:.c=.o))', 'LIBM_OBJ :=')
        path.write_text(mptext+'\nCFLAGS += -fno-short-enums\n')
    return saved


def sizes(m, mode):
    rows = []
    for p in sorted(m.WORK.glob('applets/**/build/**/*.elf')) + sorted(m.WORK.glob('fonts/build/**/*.elf')):
        image = p.with_suffix('.OS3KApp')
        if not image.exists():
            continue
        # Reuse the independent canonical ELF reader and fixup-table oracle.
        sys.path.insert(0, str(SDK/'tools'))
        sys.path.insert(0, str(SDK/'os3k'))
        from elf_reader import Image
        from fixups import fixups
        from elftools.elf.elffile import ELFFile
        import struct
        meta = Image(p)
        expected = b''.join(struct.pack('>I', x) for x in fixups(meta))
        with p.open('rb') as stream:
            elf = ELFFile(stream)
            table = elf.get_section_by_name('.data.reloc')
            actual = table.data() if table is not None else b''
        if actual != expected:
            raise RuntimeError(f'{p}: native relocation table disagrees with oracle')
        if image.stat().st_size != meta.values['__os3k_rom_size']:
            raise RuntimeError(f'{p}: flat image size disagrees with header')
        rel = p.relative_to(m.WORK)
        dest = m.ART/mode/rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dest)
        shutil.copy2(image, dest.with_suffix('.OS3KApp'))
        rows.append(dict(image=str(rel), image_sha256=m.sha(image), **{key:meta.values['__os3k_'+key+'_size']
                                           for key in ('rom','ram','got')}))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, default=DEFAULT_WORK)
    parser.add_argument('--prefix', type=Path, default=DEFAULT_WORK.parent/'install/bin')
    parser.add_argument('--target', default='m68k-elf', choices=['m68k-linux-gnu','m68k-elf'])
    parser.add_argument('--targets', nargs='+', choices=[t[0] for t in targets()], help='selected builds; include SDK for a fresh applet-only tree')
    parser.add_argument('--builtins', choices=['libgcc','compiler-rt'], default='libgcc')
    parser.add_argument('--micropython-math', choices=['standalone','bundled'], default='bundled')
    parser.add_argument('--logo-math', choices=['full','compact'], default='compact', help='full libm or the retained compact Logo approximations')
    parser.add_argument('--runtime', action=argparse.BooleanOptionalAction, default=True, help='use the explicit ELF builtins and math selections')
    parser.add_argument('--report-only', action='store_true', help='render saved measurements without rebuilding')
    parser.add_argument('--modes', nargs='+', default=['python','native-fold','native-full'],
                        choices=['python','python-no-islands','native-got','native-fold','native-full','native-size'])
    args = parser.parse_args()
    m = load_corpus(args.work.resolve())
    m.BUILD.mkdir(parents=True, exist_ok=True)
    if not m.WORK.exists():
        m.stage()
    digest = m.verify()
    results_path = m.BUILD/'results.json'
    results = json.loads(results_path.read_text()) if results_path.exists() else {}
    for mode in ([] if args.report_only else args.modes):
        m.clean()
        m.verify()
        saved = {}
        env = m.environment('on')
        if mode == 'python-no-islands':
            env['OS3K_PC_ISLANDS'] = '0'
        if mode not in ('python','python-no-islands'):
            saved = native_overlay(m, args.prefix.resolve(), mode in ('native-fold','native-full','native-size'), mode != 'native-fold', mode == 'native-size', args.target, args.runtime, args.logo_math, args.builtins, args.micropython_math)
            env.update(OS3K_FIXUPS='0', CROSS_COMPILE=str(args.prefix.resolve()/(args.target+'-')))
        dest = m.ART/mode
        dest.mkdir(parents=True, exist_ok=True)
        runs = []
        compiler = args.prefix.resolve()/(args.target+'-gcc') if mode not in ('python','python-no-islands') else Path('/usr/bin/m68k-linux-gnu-gcc')
        cc1 = Path(subprocess.check_output([str(compiler), '-print-prog-name=cc1'], text=True).strip())
        identity = m.sha(cc1)
        archives = {}
        if args.runtime and mode not in ('python', 'python-no-islands'):
            for name in runtime_names(args.builtins, args.logo_math, args.micropython_math):
                archive = Path(subprocess.check_output([str(compiler), '-print-file-name='+name], text=True).strip())
                if not archive.is_file():
                    raise RuntimeError('Missing runtime archive: '+name)
                archives[name] = archive
        archive_hashes = {name:m.sha(path) for name,path in archives.items()}

        try:
            for name, folder, extra in targets():
                if args.targets and name not in args.targets:
                    continue
                log = dest/(name+'.log')
                command = ['make', '--no-print-directory', '-j4', '-C', str(m.WORK/folder), *extra]
                start = time.monotonic()
                with log.open('w') as output:
                    p = subprocess.run(command, env=env, stdout=output, stderr=subprocess.STDOUT, timeout=1800)
                runs.append(dict(name=name, code=p.returncode, seconds=round(time.monotonic()-start,2)))
                print(mode, name, runs[-1], flush=True)
                if p.returncode:
                    raise RuntimeError(f'build failed: {log}')
            if m.sha(cc1) != identity:
                raise RuntimeError('compiler changed during comparison; repeat this mode')
            if {name:m.sha(path) for name,path in archives.items()} != archive_hashes:
                raise RuntimeError('runtime changed during comparison; repeat this mode')
            results[mode] = dict(source_sha256=digest, compiler_sha256=identity, runtime_sha256=archive_hashes, logo_math=args.logo_math if args.runtime else None, builtins=args.builtins if args.runtime else "compiler-rt", micropython_math=args.micropython_math if args.runtime else "bundled", targets=runs, images=sizes(m, mode))
            results_path.write_text(json.dumps(results, indent=2)+'\n')
        finally:
            for path, content in saved.items():
                (m.WORK/path).write_bytes(content)
        assert m.verify() == digest
    if all(mode in results for mode in ('python','native-full')):
        assert all(record['source_sha256'] == digest for record in results.values())
        indexed = {mode:{r['image']:r for r in results[mode]['images']} for mode in results}
        keys = indexed['python'].keys()
        assert all(indexed[mode].keys() == keys for mode in indexed)
        fonts = [key for key in keys if key.startswith('fonts/')]
        assert len(fonts) == 19
        assert all(len({indexed[mode][key]['image_sha256'] for mode in indexed}) == 1
                   for key in fonts), 'font output changed between compiler modes'
        modes=[mode for mode in ('python','native-got','native-fold','native-full') if mode in indexed]
        labels={'python':'Python','native-got':'Native GOT','native-fold':'Folds without placement',
                'native-full':'Folds + size-first placement'}
        lines = ['Native full-width-address comparison', '==================================', '',
                 'Same frozen source cohort; sizes are ROM / static RAM / GOT bytes.', '',
                 '| Image | '+' | '.join(labels[mode] for mode in modes)+' | Full − Python |',
                 '| --- | '+' | '.join('---:' for _ in modes)+' | ---: |']
        for key in sorted(keys):
            rows = [indexed[mode][key] for mode in modes]
            values = [' / '.join(str(r[k]) for k in ('rom','ram','got')) for r in rows]
            delta = ' / '.join(f"{indexed['native-full'][key][k]-indexed['python'][key][k]:+d}"
                               for k in ('rom','ram','got'))
            lines.append('| '+key+' | '+' | '.join(values+[delta])+' |')
        if 'python-no-islands' in indexed:
            lines += ['', 'Python control without islands', '',
                      '| Image | Python without islands | Native full | Native − control |',
                      '| --- | ---: | ---: | ---: |']
            for key in sorted(k for k in keys if k.startswith('applets/')):
                control = indexed['python-no-islands'][key]['rom']
                native = indexed['native-full'][key]['rom']
                lines.append(f'| {key} | {control} | {native} | {native-control:+d} |')
        (m.BUILD/'RESULTS.md').write_text('\n'.join(lines)+'\n')
        print('\n'.join(lines))


if __name__ == '__main__':
    main()
