#!/usr/bin/env python3
"""Remove project-generated outputs, preserving tools, sources and private inputs."""
import argparse
import configparser
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIRS = {'build', 'cache', '.relative-calls', '.evidence', '__pycache__',
               '.pytest_cache', '.hypothesis'}
OUTPUT_FILES = {'.experiment-results', '.baseline-sizes.json'}
OBJECT_SUFFIXES = {'.o', '.a', '.elf', '.reloc', '.pyc', '.pyo'}


def generated_paths(root, tracked, submodules):
    """Preserve toolchains and indexed sources; inspect submodules with their own indexes."""
    def contains_source(relative):
        name = relative.as_posix()
        return name in tracked or any(path.startswith(name + '/') for path in tracked)

    def walk_error(error):
        raise error

    for directory, children, files in os.walk(root, followlinks=False, onerror=walk_error):
        directory = Path(directory)
        relative = directory.relative_to(root)
        if relative.parts and (relative.parts[0] == 'toolchain'
                or relative.as_posix() in submodules
                or (directory/'.git').exists()):
            children[:] = []
            continue
        for name in children[:]:
            path = directory/name
            rel = path.relative_to(root)
            if name == '.git' or rel.parts[0] == 'toolchain':
                children.remove(name)
                continue
            if rel.as_posix() in submodules:
                children.remove(name)
                if (path/'.git').exists():
                    module_tracked, module_submodules = repository_inputs(path)
                    yield from generated_paths(path, module_tracked, module_submodules)
                continue
            output = (name in OUTPUT_DIRS or name.startswith(('build-', 'cache-'))
                      or name.endswith(('-build', '-builds')) or rel.as_posix() == 'snap')
            if output and not contains_source(rel) and not (path/'.git').exists():
                children.remove(name)
                yield path
            elif path.is_symlink():
                children.remove(name)
        for name in files:
            path = directory/name
            rel = path.relative_to(root)
            if not contains_source(rel) and (path.suffix.lower() in OBJECT_SUFFIXES
                                             or name.endswith('.o.d')
                                             or name in OUTPUT_FILES):
                yield path


def repository_inputs(root):
    tracked = set(subprocess.check_output(['git', '-C', str(root), 'ls-files', '-z'],
                                         text=True).split('\0')) - {''}
    config = configparser.ConfigParser()
    config.read(root/'.gitmodules')
    submodules = {config[section]['path'] for section in config.sections()}
    return tracked, submodules


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    tracked, submodules = repository_inputs(ROOT)
    paths = list(generated_paths(ROOT, tracked, submodules))
    for path in paths:
        print(('Would remove ' if args.dry_run else 'Remove ') + str(path.relative_to(ROOT)))
        if not args.dry_run:
            if path.is_symlink() or path.is_file():
                path.unlink()
            else:
                shutil.rmtree(path)
    print(f'{"Found" if args.dry_run else "Removed"} {len(paths)} generated paths; toolchain and source inputs preserved')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
