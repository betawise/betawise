#!/usr/bin/env python3
"""Run canonical local Neo acceptance against isolated native corpus images.

LCD evaluation uses the workspace's deterministic readers and references.
All emulator flash, RAM, captures and logs are disposable by default.
"""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SDK = HERE.parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts', type=Path, default=SDK.parent/
                        '.research-work/os3k-elf-toolchain/softfloat-comparison/artifacts/native-full')
    parser.add_argument('--logo-image',type=Path,help='override the Logo image for a math-profile check')
    parser.add_argument('--logo-only',action='store_true',help='run the canonical Logo text and graphics cases only')
    parser.add_argument('--output', type=Path, help='retain diagnostic output explicitly')
    args = parser.parse_args()
    artifacts = args.artifacts.resolve()
    firmware = SDK.parent/'Ghidra/Alphasmart Neo/SmartApplets'
    logo = args.logo_image.resolve() if args.logo_image else artifacts/'applets/UCBLogo/build/UCBLogo.OS3KApp'
    font = artifacts/'fonts/build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.OS3KApp'
    total = 0
    with tempfile.TemporaryDirectory(prefix='os3k-native-neo-') as temporary:
        root = args.output.resolve() if args.output else Path(temporary)
        for variant in (('extra',) if args.logo_only else ('extra','minimal','core','basic')):
            images = [firmware/'alphawordplus.os3kapp', logo,
                      artifacts/f'applets/MicroPython/build/{variant}/MicroPython.OS3KApp', font]
            command = [sys.executable, str(SDK/('tests/mame/asneo/check-repl.py' if args.logo_only else 'tests/mame/asneo/check.py')),
                       '--no-build', '--variant', variant, '--images', *map(str, images),
                       '--output', str(root/variant)]
            if args.logo_only:
                command += ['--case','logo','logo-graphics']
            elif variant != 'extra':
                command += ['--baseline-only']
            p = subprocess.run(command, text=True, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, timeout=3600)
            print(p.stdout, end='', flush=True)
            if p.returncode:
                raise RuntimeError(f'Neo acceptance failed for {variant}')
            count = sum(int(n) for n in re.findall(r'PASS Neo [^:]+: (\d+) offline assertions', p.stdout))
            if not count:
                raise RuntimeError('missing deterministic assertion results')
            total += count
        print(f'PASS native Neo acceptance: {total} deterministic assertions; '
              + ('diagnostics retained' if args.output else 'disposable diagnostics removed'))


if __name__ == '__main__':
    main()
