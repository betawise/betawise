#!/usr/bin/env python3
"""Target string calls must use firmware helpers even with host fortify enabled."""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CROSS = os.environ.get('CROSS_COMPILE', str(ROOT/'toolchain/build/install/bin/m68k-elf-'))
SOURCE = '''#include <string.h>
char destination[64];
void copy_string(const char* source) { strcpy(destination, source); }
void copy_bytes(const void* source, size_t length) { memcpy(destination, source, length); }
'''


def undefined_symbols(path):
    output = subprocess.check_output([CROSS + 'nm', '-u', str(path)], text=True)
    return {line.split()[-1] for line in output.splitlines() if line.split()}


def main():
    with tempfile.TemporaryDirectory(prefix='os3k-fortify-') as temporary:
        root = Path(temporary)
        (root / 'probe.c').write_text(SOURCE)
        (root / 'Makefile').write_text('OBJ = build/probe.o\nOS3K_HEADERS =\ninclude '
            + str(ROOT / 'Makefile.common') + '\nTOP := $(TOP)\n')
        for level in (2, 3):
            subprocess.run(['make', '-s', '-B', '-C', str(root), 'build/probe.o',
                'CROSS_COMPILE=' + CROSS, 'CPPFLAGS=-D_FORTIFY_SOURCE=' + str(level),
                'OS3K_TOOLCHAIN=' + str(ROOT/'toolchain/build/install')], check=True)
            symbols = undefined_symbols(root / 'build/probe.o')
            assert not any(name.endswith('_chk') for name in symbols), (level, symbols)
            assert {'memcpy', 'strcpy'} <= symbols, (level, symbols)
    print('PASS firmware string calls under FORTIFY_SOURCE=2/3, with native compiler defaults')


if __name__ == '__main__':
    main()
