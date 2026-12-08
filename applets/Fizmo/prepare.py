#!/usr/bin/env python3
"""Prepare pinned upstream copies; invalidate on content, deletion or revision changes."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile

LIBRARIES = ('libfizmo', 'libmonospaceif')
PHASES = ('before-locales', 'after-locales')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(root):
    return {p.relative_to(root).as_posix(): digest(p)
            for p in sorted(root.rglob('*')) if p.is_file()}


def patch_series(root):
    entries = []
    for line in (root/'patches/series').read_text().splitlines():
        words = line.split('#', 1)[0].split()
        if not words:
            continue
        if len(words) != 2 or words[0] not in PHASES:
            raise SystemExit(f'Invalid Fizmo patch series entry: {line}')
        phase, name = words
        path = Path(name)
        if (path.is_absolute() or '..' in path.parts or len(path.parts) != 2
                or path.parts[0] not in LIBRARIES or path.suffix != '.patch'):
            raise SystemExit(f'Invalid Fizmo patch series entry: {line}')
        if not (root/'patches'/path).is_file():
            raise SystemExit(f'Missing Fizmo port patch: {name}')
        entries.append((phase, name))
    names = [name for _, name in entries]
    actual = {p.relative_to(root/'patches').as_posix()
              for p in (root/'patches').glob('*/*.patch')}
    if not entries or len(names) != len(set(names)) or set(names) != actual:
        raise SystemExit('Empty, duplicate or unlisted Fizmo port patches')
    return entries


def inputs(root, allow_dirty=False):
    upstream = json.loads((root/'patches/upstream.json').read_text())
    sources = {}
    for name in LIBRARIES:
        library = root/name
        if not (library/'src').is_dir():
            raise SystemExit(f'Initialize the Fizmo submodule: {library}')
        revision = subprocess.check_output(
            ['git', '-C', str(library), 'rev-parse', 'HEAD'], text=True).strip()
        if revision != upstream[name]['base_commit']:
            raise SystemExit(f'{name}: checkout {revision} does not match patch base '
                             f'{upstream[name]["base_commit"]}; refresh the series explicitly')
        dirty = subprocess.check_output(['git', '-C', str(library), 'status',
            '--porcelain', '--untracked-files=all', '--', 'src'], text=True)
        if dirty and not allow_dirty:
            raise SystemExit(f'{name}: dirty upstream sources; use --allow-dirty-upstream '
                             'only for development, never for release validation')
        sources[name] = {'commit': revision, 'files': snapshot(library/'src')}
    entries = patch_series(root)
    for _, name in entries:
        text = (root/'patches'/name).read_text()
        for field in ('Subject', 'Base-Commit', 'Upstream-Status', 'Tests'):
            if not re.search(r'^'+field+r': .+', text, re.M):
                raise SystemExit(f'{name}: missing {field} patch metadata')
        base = re.search(r'^Base-Commit: (.+)$', text, re.M)[1]
        if base != upstream[Path(name).parts[0]]['base_commit']:
            raise SystemExit(f'{name}: Base-Commit differs from upstream.json')
    compiler = shlex.split(os.environ.get('HOSTCC', 'cc'))
    version = subprocess.check_output(compiler+['--version'], text=True)
    return {'format': 1, 'sources': sources, 'patches': snapshot(root/'patches'),
            'prepare': digest(root/'prepare.py'), 'makefile': digest(root/'Makefile'),
            'hostcc': compiler, 'hostcc_version': version, 'locales': ['en_GB'],
            'allow_dirty_upstream': allow_dirty}


def apply_patches(root, stage, phase):
    for current, name in patch_series(root):
        if current != phase:
            continue
        print(f'Applying {phase} {name}', flush=True)
        result = subprocess.run(['patch', '--batch', '--forward', '--fuzz=0',
            '-p1', '-i', str(root/'patches'/name)], cwd=stage/Path(name).parts[0],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env={**os.environ, 'LC_ALL': 'C'})
        # No hidden offsets against a reviewed, pinned base or preceding patches.
        print(result.stdout, end='', flush=True)
        if result.returncode or re.search(r'^Hunk #.*\b(?:offset|fuzz)\b', result.stdout, re.I | re.M):
            raise SystemExit(f'Cannot apply {name} exactly; refresh the patch:\n{result.stdout}')


@contextmanager
def locked(root):
    (root/'build').mkdir(exist_ok=True)
    with (root/'build/prepare.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _prepare(root, manifest, allow_dirty):
    out = root/'build'
    with tempfile.TemporaryDirectory(prefix='prepare-', dir=out) as temporary:
        stage = Path(temporary)
        for name in LIBRARIES:
            shutil.copytree(root/name/'src', stage/name)
            for locale in (stage/name/'locales').glob('*.txt'):
                if locale.name != 'en_GB.txt':
                    locale.unlink()
        apply_patches(root, stage, 'before-locales')
        for name in LIBRARIES:
            target = stage/name
            core = stage/'libfizmo'
            tool = stage/(name+'-locales')
            subprocess.run(manifest['hostcc']+[
                '-I'+str(core), '-o', str(tool), str(target/'locales/locale_setup.c'),
                *[str(core/'tools'/(file+'.c')) for file in
                  ('z_ucs', 'filesys', 'filesys_c', 'list')]], check=True)
            subprocess.run([str(tool)], cwd=target/'locales', check=True)
        apply_patches(root, stage, 'after-locales')
        if inputs(root, allow_dirty) != manifest:
            raise SystemExit('Fizmo preparation inputs changed during preparation; retry')
        outputs = {name: snapshot(stage/name) for name in LIBRARIES}
        for name in LIBRARIES:
            target = out/name
            if target.exists():
                shutil.rmtree(target)
            shutil.move(str(stage/name), target)
        receipt = stage/'prepared'
        receipt.write_text(json.dumps({'inputs': manifest, 'outputs': outputs}, sort_keys=True)+'\n')
        receipt.replace(out/'prepared')


def prepare(root, *, force=True, allow_dirty=False):
    """A successful unchanged input/output receipt keeps its mtime and objects."""
    root = root.resolve()
    with locked(root):
        stamp = root/'build/prepared'
        try:
            manifest = inputs(root, allow_dirty)
            if not force and stamp.is_file():
                try:
                    old = json.loads(stamp.read_text())
                    valid = old['inputs'] == manifest and all(
                        (root/'build'/lib/name).is_file()
                        and digest(root/'build'/lib/name) == value
                        for lib in LIBRARIES for name, value in old['outputs'][lib].items())
                    if valid:
                        return False
                except (ValueError, KeyError, OSError):
                    pass
            stamp.unlink(missing_ok=True)
            _prepare(root, manifest, allow_dirty)
            return True
        except BaseException:
            stamp.unlink(missing_ok=True)
            raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--allow-dirty-upstream', action='store_true')
    args = parser.parse_args()
    prepare(args.root, force=args.force, allow_dirty=args.allow_dirty_upstream)
