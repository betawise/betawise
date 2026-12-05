#!/usr/bin/env python3
"""Build Picolibc in an isolated prefix for compare_libc.py, without adoption."""
import argparse
import json
from pathlib import Path
import subprocess


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--work', type=Path, required=True)
    ap.add_argument('--source', type=Path, required=True)
    ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--output', type=Path, help='isolated build/install root')
    ap.add_argument('--math-errno', action=argparse.BooleanOptionalAction, default=True)
    args = ap.parse_args()
    work = args.work.resolve()
    root = args.output.resolve() if args.output else work / 'picolibc-investigation'
    root.mkdir(parents=True, exist_ok=True)
    prefix = str(work / 'install/bin/m68k-elf-')
    tools = [('c', 'gcc'), ('ar', 'ar'), ('as', 'as'), ('ld', 'ld'),
             ('nm', 'nm'), ('strip', 'strip')]
    cross = '[binaries]\n' + '\n'.join(f"{k} = '{prefix}{v}'" for k, v in tools)
    cross += """
[host_machine]
system = 'generic'
cpu_family = 'm68k'
cpu = '68000'
endian = 'big'
[properties]
skip_sanity_check = true
[built-in options]
c_args = ['-Os', '-ffunction-sections', '-fdata-sections']
"""
    (root / 'cross.txt').write_text(cross)
    cmd = ['meson', 'setup', str(root / 'build'), str(args.source.resolve()),
           '--cross-file', str(root / 'cross.txt'),
           '--prefix', str(root / 'install'), '--buildtype=minsize',
           '-Dmultilib=false', '-Dpicocrt=false', '-Dpicocrt-lib=false',
           '-Dsemihost=false', '-Dtests=false', '-Dspecsdir=none',
           '-Dthread-local-storage=false', '-Dthread-local-storage-api=false',
           '-Datomic-ungetc=false', '-Dformat-default=integer',
           '-Dnewlib-global-errno=true',
           '-Dwant-math-errno='+str(args.math_errno).lower()]
    (root / 'configure.json').write_text(json.dumps(cmd, indent=2) + '\n')
    if (root / 'build/meson-private/coredata.dat').exists():
        cmd.insert(2, '--reconfigure')
    subprocess.run(cmd, check=True)
    subprocess.run(['ninja', '-C', str(root / 'build'), '-j', str(args.jobs),
                    'install'], check=True)


if __name__ == '__main__':
    main()
