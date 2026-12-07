#!/usr/bin/env python3
"""Run canonical Neo and AS3000 acceptance using private, disposable sessions."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

REPO = Path(__file__).resolve().parents[1]
WORKSPACE = REPO.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--neo-mame', type=Path, default=WORKSPACE/'mame/neodiag')
    parser.add_argument('--neo-firmware', type=Path,
                        default=WORKSPACE/'Ghidra/Alphasmart Neo/SmartApplets')
    parser.add_argument('--as3000-mame', type=Path, default=WORKSPACE/'mame/mame')
    args = parser.parse_args()
    neo, as3000 = args.neo_mame.resolve(), args.as3000_mame.resolve()
    firmware = args.neo_firmware.resolve()
    full = REPO/'tests/mame/asma3k/OS3KROM.OS3KOS'
    small = REPO/'tests/mame/asma3k/SMALLOS3KROM.OS3KOS'
    if not small.is_file():
        small = as3000.parent/'roms/asma3k/smallos3krom.os3kos'
    required = [neo, as3000, full, small] + [firmware/name for name in
        ('os3kneorom.os3kos', 'smallos3kneorom.os3kos', 'alphawordplus.os3kapp')]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        parser.error('Missing emulator prerequisites:\n' + '\n'.join(missing))
    if not all(os.access(path, os.X_OK) for path in (neo, as3000)):
        parser.error('MAME executables must be executable.')
    # Existing runners enforce exact local assertions and use their own fresh
    # flash/RAM. Keep their temporary evidence under one disposable parent.
    with tempfile.TemporaryDirectory(prefix='betawise-emulators-') as directory:
        output = Path(directory)
        env = {**os.environ, 'TMPDIR': directory, 'SDL_VIDEODRIVER': 'dummy',
               'SDL_AUDIODRIVER': 'dummy'}
        commands = [
            ['python3', 'tests/mame/asneo/check.py', '--mame', str(neo),
             '--firmware', str(firmware), '--output', str(output/'neo')],
            ['bash', 'tests/mame/asma3k/check.sh', str(as3000)],
        ]
        for command in commands:
            print('Running:', ' '.join(command), flush=True)
            result = subprocess.run(command, cwd=REPO, env=env)
            if result.returncode:
                print('FAIL emulator suite:', command[1], flush=True)
                return result.returncode
    print('PASS canonical Neo and AS3000 emulator suites')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
