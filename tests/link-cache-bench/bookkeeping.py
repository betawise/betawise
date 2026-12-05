#!/usr/bin/env python3
"""Balanced full-corpus comparison of exact lookup/search bookkeeping steps."""
import argparse
from datetime import datetime
import json
import os
from zoneinfo import ZoneInfo
from pathlib import Path
import subprocess
import sys
from inputs import experiment
from run import requests

STAGES = ['6-cleanup-scans', '7-provider', '8-cluster', '9-refine']
# Balanced Latin square: vary position and adjacent implementations by image.
ORDERS = [(0, 1, 3, 2), (1, 2, 0, 3), (2, 3, 1, 0), (3, 0, 2, 1)]
FIELDS = ['image_sha256', 'elf_sha256', 'selected', 'selected_sections',
          'order_sha256', 'candidates']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fresh', action='store_true', help='discard partial timing runs')
    parser.add_argument('--summary', type=Path, help='write a brief Markdown result')
    parser.add_argument('--clean', action='store_true', help='remove generated corpus after success')
    args = parser.parse_args()
    m = experiment(); build = m.BUILD
    if args.clean and not args.summary:
        parser.error('--clean requires --summary')
    if args.summary and build.resolve() in args.summary.resolve().parents:
        parser.error('the summary must be outside the disposable build directory')
    started = datetime.now(ZoneInfo('America/Denver'))
    load_start = os.getloadavg()
    if args.fresh:
        subprocess.run(['make', '-C', str(m.ROOT/'tests'), 'clean',
                        'GENERATED_DIRS=link-cache-bench/build/bookkeeping link-cache-bench/build/tmp'],
                       check=True)
    source = m.verify()
    stage_sources = {
        stage: {p.name: m.sha(p) for p in (build/'stages'/stage).iterdir()
                if p.is_file() and p.suffix in {'.py', '.c'}}
        for stage in STAGES
    }
    for before, after, changed in zip(STAGES, STAGES[1:],
                                      ['object_order.py', 'chain_layout.py', 'chain_layout.py']):
        assert stage_sources[before].keys() == stage_sources[after].keys()
        assert [name for name in stage_sources[before]
                if stage_sources[before][name] != stage_sources[after][name]] == [changed]
    inputs = {str(p): m.sha(p) for p in m.WORK.rglob('*')
              if p.is_file() and p.suffix in {'.o', '.a'}}
    rows = []
    for i, image, request in requests():
        results = {}
        for index in ORDERS[i % len(ORDERS)]:
            stage = STAGES[index]
            output = build/'bookkeeping'/f'{i:02}'/stage/'output.elf'
            summary = Path(str(output)+'.bench.json')
            if not summary.exists():
                subprocess.run([sys.executable, str(Path(__file__).with_name('worker.py')),
                                str(build/'stages'/stage), str(request), str(output)],
                               env=m.environment('on'), check=True)
            results[stage] = json.loads(summary.read_text())
        baseline = results[STAGES[0]]
        for stage in STAGES[1:]:
            for field in FIELDS:
                assert results[stage][field] == baseline[field], (image, stage, field)
        rows.append(dict(image=image, stages=results))
        print(image, [round(results[s]['seconds'], 3) for s in STAGES], 'identical', flush=True)
    assert m.verify() == source
    assert all(m.sha(Path(p)) == sha for p, sha in inputs.items()), 'canonical inputs changed'
    assert all(m.sha(build/'stages'/stage/name) == sha
               for stage, files in stage_sources.items() for name, sha in files.items())
    (build/'bookkeeping-sources.json').write_text(json.dumps(stage_sources, indent=2)+'\n')
    (build/'bookkeeping.json').write_text(json.dumps(rows, indent=2)+'\n')
    totals_by_metric = {}
    for metric in ['seconds', 'cpu_seconds']:
        totals = [sum(r['stages'][s][metric] for r in rows) for s in STAGES]
        totals_by_metric[metric] = totals
        print('TOTAL', metric, dict(zip(STAGES, totals)), flush=True)
    if args.summary:
        fonts = sum(row['image'].startswith('fonts/') for row in rows)
        lines = ['Provider and search bookkeeping benchmark',
                 '========================================', '',
                 f'Run started {started:%Y-%m-%d %H:%M %Z}; GCC 12, '
                 f'{len(rows)-fonts} applet builds/variants and {fonts} fonts.',
                 'Host load (1/5/15 min): start '+ '/'.join(f'{v:.2f}' for v in load_start)+
                 '; finish '+ '/'.join(f'{v:.2f}' for v in os.getloadavg())+'.', '',
                 '| Cumulative step | Wall seconds | CPU seconds | CPU delta vs previous |',
                 '| --- | ---: | ---: | ---: |']
        wall = totals_by_metric['seconds']; cpu = totals_by_metric['cpu_seconds']
        for i, stage in enumerate(STAGES):
            delta = f'{100*(cpu[i]/cpu[i-1]-1):+.1f}%' if i else '—'
            lines.append(f'| {stage} | {wall[i]:.2f} | {cpu[i]:.2f} | {delta} |')
        lines += ['', f'Total change: wall {100*(wall[-1]/wall[0]-1):+.1f}%; '
                  f'CPU {100*(cpu[-1]/cpu[0]-1):+.1f}%.', '',
                  'All candidate orders/statuses/sizes/hashes, selected section orders,',
                  'and final ELF/applet hashes matched. ROM/RAM/GOT deltas: zero.',
                  'Optimization eligibility and search policy were unchanged.',
                  '',
                  'Unavailable ESV/NIV/CSB Bible inputs and unfinished EhBASIC were',
                  'excluded. Timing order used a balanced Latin square per image.',
                  'Reproduce with inputs.py stage/build, then bookkeeping.py --fresh.',
                  'Generated corpus and timing artifacts are disposable.']
        args.summary.write_text('\n'.join(lines)+'\n')
    if args.clean:
        subprocess.run(['make', '-C', str(m.ROOT/'tests'), 'clean',
                        'GENERATED_DIRS=link-cache-bench/build'], check=True)


if __name__ == '__main__':
    main()
