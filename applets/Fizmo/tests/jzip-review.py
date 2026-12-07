#!/usr/bin/env python3
"""Reproduce the desktop JZIP comparison; this is not Neo qualification.

Inputs (neither is committed): original JZIP 2.1 source archive from
https://www.ifarchive.org/if-archive/infocom/interpreters/zip/jzip21-10oct2000.zip
and Zork I r88/s840726, as used by zork.py. Example from workspace root:
  python3 betawise/applets/Fizmo/tests/jzip-review.py /tmp/neo-jzip21.zip /tmp/fizmo-zork1.z3

Builds the original dumb terminal frontend with GCC's legacy common-symbol
option, exercises save/drop/restore via stdin, validates the fresh inventory
response and the Quetzal file with JZIP's own checker. All working files are
disposable. No framebuffer, screenshots, native-file adapter or applet switching
is exercised; these results cannot establish Neo RAM use or font correctness.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('archive', type=Path)
p.add_argument('story', type=Path)
a = p.parse_args()
assert hashlib.sha256(a.archive.read_bytes()).hexdigest() == '5294f7ae338919b133443fad2193fd4173d9a3f999ceb69cc72bfe3ebd0c71d8', 'Requires original JZIP 2.1 archive'
assert hashlib.sha256(a.story.read_bytes()).hexdigest() == '158f1f63b1302591bbce30e1ec23b17909d2a66e39403ed14593a75280b1e7f9', 'Requires Zork I r88/s840726'
with tempfile.TemporaryDirectory(prefix='neo-jzip-review-') as tmp:
    work = Path(tmp)
    with zipfile.ZipFile(a.archive) as archive:
        archive.extractall(work)
    build = subprocess.run(['make', '-f', 'dumbio.mak', 'jzip', 'ckifzs',
        'CFLAGS=-O2 -DPOSIX -DHAVE_GETOPT -DHARD_COLORS -fcommon'],
        cwd=work, text=True, capture_output=True, timeout=60)
    assert build.returncode == 0, build.stdout + build.stderr
    save = work/'play.qzl'
    commands = ('open mailbox\ntake leaflet\ninventory\nsave\n'+str(save)+
        '\ndrop leaflet\ninventory\nrestore\n'+str(save)+'\ninventory\nquit\ny\n')
    play = subprocess.run([str(work/'jzip'), '-l', '200', '-c', '44', str(a.story.resolve())],
        cwd=work, input=commands, text=True, capture_output=True, timeout=10)
    assert play.returncode == 0, play.stderr
    offset = 0
    for expected in ['>Opening the small mailbox reveals a\nleaflet.', '>Taken.',
            '>You are carrying:\n  A leaflet', 'Ok.', '>Dropped.',
            '>You are empty-handed.', 'Ok.', '>You are carrying:\n  A leaflet']:
        found = play.stdout.find(expected, offset)
        assert found >= 0, (expected, play.stdout)
        offset = found + len(expected)
    check = subprocess.run([str(work/'ckifzs'), str(save)], cwd=work,
        text=True, capture_output=True, timeout=10)
    assert check.returncode == 0 and 'Save file is valid.' in check.stdout, check.stdout + check.stderr
    print(json.dumps({'jzip': '2.1 / 10-Oct-2000', 'frontend': 'desktop dumbio / 44 columns requested',
        'save_drop_restore': 'pass', 'quetzal_structure': 'pass', 'save_bytes': save.stat().st_size,
        'neo_tested': False}, indent=2))
