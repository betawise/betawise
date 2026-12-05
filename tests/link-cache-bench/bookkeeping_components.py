#!/usr/bin/env python3
"""Repeated exact provider/chain/refinement checks on one ELF-derived model."""
import argparse
import ast
import json
from pathlib import Path
import statistics
import sys
import time
import types


def load(path, name):
    module = types.ModuleType(name)
    exec(compile(path.read_text(), str(path), 'exec'), module.__dict__)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path)
    parser.add_argument('elf', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.before.resolve()))
    import full_search
    from elf_reader import Image, R_68K_PC16, R_68K_GOT16O
    model = full_search.Model.from_elf(args.elf)
    image = Image(args.elf)
    state = json.loads(Path(str(args.elf)+'.order.json').read_text())
    intervals = [(g['start'], g['end'], g['id']) for g in state['groups']
                 if g['end'] > g['start']]
    queries = [v for r in image.relocations if r.kind in {R_68K_PC16, R_68K_GOT16O}
               for v in (r.offset, r.target)]
    queries += [v for lo, hi, _ in intervals for v in (lo-1, lo, hi-1, hi)]
    # Execute the original nested lookup directly from its source fixture.
    tree = ast.parse((args.before/'object_order.py').read_text())
    owner = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'owner')
    namespace = {'intervals': intervals}
    exec(compile(ast.Module(body=[owner], type_ignores=[]), '<original-owner>', 'exec'), namespace)
    indexed = load(args.after/'object_order.py', 'indexed_order')._owner_lookup(intervals)
    chains = [load(folder/'chain_layout.py', name) for folder, name in
              [(args.before, 'original_chains'), (args.after, 'optimized_chains')]]
    results = {part: {'before': [], 'after': []} for part in ['lookup', 'cluster', 'refine']}
    expected_lookup = [namespace['owner'](v) for v in queries]
    expected_cluster = chains[0].cluster(model)
    expected_refine = None
    with full_search.native_scope():
        scorer = full_search.Scorer(model, ram_first=True)
        try:
            for repeat in range(3):
                for index in ([0, 1] if repeat % 2 == 0 else [1, 0]):
                    label = ['before', 'after'][index]
                    function = [namespace['owner'], indexed][index]
                    start = time.process_time()
                    for _ in range(3):
                        actual = [function(v) for v in queries]
                        assert actual == expected_lookup
                    results['lookup'][label].append(time.process_time()-start)
                    start = time.process_time()
                    actual = chains[index].cluster(model)
                    results['cluster'][label].append(time.process_time()-start)
                    assert actual == expected_cluster
                    start = time.process_time()
                    actual = chains[index].refine(model, expected_cluster[0], scorer)
                    results['refine'][label].append(time.process_time()-start)
                    if expected_refine is None:
                        expected_refine = actual
                    assert actual == expected_refine
        finally:
            scorer.close()
    summary = dict(intervals=len(intervals), queries=len(queries),
                   sections=len(model.sections), cluster_report=expected_cluster[1],
                   refine_report=expected_refine[1], timings=results,
                   medians={part: {label: statistics.median(values) for label, values in rows.items()}
                            for part, rows in results.items()})
    args.output.write_text(json.dumps(summary, indent=2)+'\n')
    print(json.dumps(summary['medians'], indent=2), flush=True)


if __name__ == '__main__':
    main()
