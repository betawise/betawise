#!/usr/bin/env python3
"""Validate every built image, including experimental applets with an independent read-only ELF oracle."""
from pathlib import Path
from image import validate

root = Path(__file__).resolve().parents[2]
import subprocess
built = subprocess.check_output(['make','-s','--no-print-directory','-C',
                                     str(root/'applets'),'built-applets'],text=True)
images = []
for name in built.splitlines():
    path = root/name
    if path.name.startswith('MicroPython-'):
        variant = path.stem.removeprefix('MicroPython-')
        path = path.parent/variant/'MicroPython.OS3KApp'
    images.append(path.with_suffix('.elf'))
images = sorted(set(images))
assert images, 'Build applets and fonts first'
for path in images:
    print(path.relative_to(root), validate(path))
print(f'PASS {len(images)} built images: headers, fixups, bounds and no GOT')
