#!/usr/bin/env python3
"""Benchmark paired same-input links; discard generated images and logs."""
import argparse
import fnmatch
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import tempfile
import time
try:
    import resource
except ImportError:
    resource = None
import sys
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'tests/toolchain'))
from image import validate


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--before-prefix', type=Path)
    parser.add_argument('--after-prefix', type=Path, default=ROOT/'toolchain/build/install')
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--image', action='append', help='image glob; repeat to select several')
    parser.add_argument('--search-steps', type=int)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error('--repeats must be positive')
    work = args.work.resolve()
    manifest = json.loads((work/'baseline.json').read_text())
    prefixes = {'before': (args.before_prefix or work/'baseline-toolchain').resolve(),
                'after': args.after_prefix.resolve()}
    for name, expected in manifest['input_sha256'].items():
        if sha(Path(name)) != expected:
            raise RuntimeError('Frozen input changed: '+name)
    images = [r for r in manifest['images']
              if not args.image or any(fnmatch.fnmatchcase(r['image'], p) for p in args.image)]
    if not images:
        parser.error('no selected images')
    rows = []
    with tempfile.TemporaryDirectory(prefix='os3k-placement-bench-') as temporary:
        for image in images:
            name = image['image']
            command = manifest['commands'][name]
            samples = {'before': [], 'after': []}
            hashes = {}
            sizes = {}
            for repeat in range(args.repeats):
                # Alternate which linker runs first to reduce ordering bias.
                for phase in (('before', 'after') if repeat % 2 == 0 else ('after', 'before')):
                    output = Path(temporary)/str(repeat)/phase/name
                    output.parent.mkdir(parents=True, exist_ok=True)
                    argv = command['argv'].copy()
                    argv[0] = str(prefixes[phase]/'bin/m68k-elf-ld')
                    argv[argv.index('-o')+1] = str(output)
                    if phase == 'after' and args.search_steps is not None:
                        argv.append('--os3k-search-steps='+str(args.search_steps))
                    usage = resource.getrusage(resource.RUSAGE_CHILDREN) if resource else None
                    start = time.perf_counter()
                    result = subprocess.run(argv, cwd=command['cwd'], capture_output=True, text=True)
                    wall = time.perf_counter()-start
                    used = resource.getrusage(resource.RUSAGE_CHILDREN) if resource else None
                    if result.returncode:
                        raise RuntimeError(name+' '+phase+'\n'+result.stderr[-4000:])
                    cpu = (used.ru_utime+used.ru_stime-usage.ru_utime-usage.ru_stime) if resource else None
                    subprocess.run([str(work/'baseline-toolchain/bin/m68k-elf-objcopy'),
                                    '-O', 'binary', str(output), str(output.with_suffix('.OS3KApp'))], check=True)
                    measured = validate(output)
                    pair = (sha(output), sha(output.with_suffix('.OS3KApp')))
                    if phase in hashes and hashes[phase] != pair:
                        raise RuntimeError('Nondeterministic output: '+name+' '+phase)
                    if phase == 'before' and pair[1] != image['sha256']:
                        raise RuntimeError('Baseline changed: '+name)
                    hashes[phase] = pair
                    sizes[phase] = measured
                    samples[phase].append({'wall_seconds': wall, 'cpu_seconds': cpu})
            if sizes['after']['rom'] > sizes['before']['rom'] or sizes['after']['ram'] != sizes['before']['ram']:
                raise RuntimeError('Footprint regression: '+name)
            row = {'image': name, 'rom': sizes['after']['rom'], 'ram': sizes['after']['ram'],
                   'rom_delta': sizes['after']['rom']-sizes['before']['rom'], 'ram_delta': 0,
                   'samples': samples, 'hashes': hashes}
            for phase in samples:
                row[phase+'_median_wall'] = statistics.median(s['wall_seconds'] for s in samples[phase])
                row[phase+'_median_cpu'] = (statistics.median(s['cpu_seconds'] for s in samples[phase])
                                           if resource else None)
            rows.append(row)
            print(name, row['rom_delta'], round(row['before_median_wall'], 3),
                  round(row['after_median_wall'], 3), flush=True)
    result = {'source_sha256': manifest['source_sha256'], 'repeats': args.repeats,
              'search_steps': args.search_steps, 'site_reports_enabled': False,
              'ld_sha256': {p: sha(prefixes[p]/'bin/m68k-elf-ld') for p in prefixes}, 'images': rows}
    args.output.write_text(json.dumps(result, indent=2)+'\n')
    print('PASS paired links; outputs deterministic; ROM/RAM checked; temporary artifacts removed')


if __name__ == '__main__':
    main()
