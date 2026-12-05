"""Equivalence of indexed ownership and exact search bookkeeping."""
from fractions import Fraction
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import types
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
import chain_layout
import full_search
from object_order import _owner_lookup


def baseline():
    # Retain the measured implementation as reversible source fixtures rather
    # than duplicating the search algorithm inside its equivalence test.
    with tempfile.TemporaryDirectory() as td:
        path = Path(td)/'chain_layout.py'
        path.write_bytes((ROOT/'tools/chain_layout.py').read_bytes())
        for step in (9, 8):
            subprocess.run(['patch', '--batch', '--silent', '-R', '-p1', '-d', td],
                           input=(ROOT/f'tests/link-cache-bench/steps/{step}.patch').read_bytes(),
                           check=True)
        module = types.ModuleType('baseline_chain_layout')
        exec(compile(path.read_text(), str(path), 'exec'), module.__dict__)
        return module


class ProviderLookup(unittest.TestCase):
    def test_boundaries_gaps_unsorted_and_overlapping_ranges(self):
        rng = random.Random(364)
        cases = [[], [(4, 8, 'a')], [(8, 10, 'b'), (2, 4, 'a')],
                 [(4, 9, 'first'), (2, 7, 'second')],
                 [(2, 7, 'first'), (2, 7, 'second')],
                 [(0, 10, 'outer'), (2, 4, 'inner'), (6, 8, 'inner2')]]
        for overlap in (False, True):
            for _ in range(30):
                intervals = []; cursor = -30
                for key in range(20):
                    cursor += rng.randrange(1, 5)
                    end = cursor + rng.randrange(1, 10)
                    intervals.append((cursor, end, str(key)))
                    if not overlap:
                        cursor = end
                rng.shuffle(intervals)
                cases.append(intervals)
        for intervals in cases:
            owner = _owner_lookup(intervals)
            for address in range(-40, 300):
                expected = next((key for start, end, key in intervals
                                 if start <= address < end), None)
                self.assertEqual(owner(address), expected, (intervals, address))


class SearchBookkeeping(unittest.TestCase):
    def test_ratios_preserve_exact_equality_and_heap_ties(self):
        rng = random.Random(365)
        pairs = [(0, 1), (0, 7), (-2, 4), (-1, 2), (-10**80, 3), (-3, 10**80)]
        pairs += [(-rng.randrange(10**30), rng.randrange(1, 10**30)) for _ in range(150)]
        actual = sorted(range(len(pairs)), key=lambda i: (chain_layout._Ratio(*pairs[i]), i))
        expected = sorted(range(len(pairs)), key=lambda i: (Fraction(*pairs[i]), i))
        self.assertEqual(actual, expected)
        self.assertEqual(chain_layout._Ratio(-2, 4), chain_layout._Ratio(-1, 2))

    def test_full_cluster_and_refinement_trajectories_match_baseline(self):
        old = baseline(); rng = random.Random(366)
        for case in range(35):
            n = rng.randrange(2, 18); cursor = 100; sections = []
            for i in range(n):
                size = rng.randrange(1, 24000)
                sections.append(dict(start=cursor, size=size, name=str(i), provider='fixture.o'))
                cursor += (size+1)&~1
            calls = [dict(a=rng.randrange(n), b=b, off=rng.randrange(16),
                          toff=rng.randrange(16), target=sections[b]['start'], oldgot=True)
                     for b in [rng.randrange(n) for _ in range(n*3)]]
            hard = [(rng.randrange(n), rng.randrange(n), rng.randrange(16), rng.randrange(16))
                    for _ in range(n)]
            slots = {c['target'] for c in calls}
            model = full_search.Model(sections, calls, hard, slots,
                                      {t for t in sorted(slots) if rng.randrange(3)==0})
            limit = rng.choice((1, 10000, 30000, 100000))
            expected = old.cluster(model, limit)
            self.assertEqual(chain_layout.cluster(model, limit), expected, case)
            seed = [0, *rng.sample(range(1, n), n-1)]
            for start in (seed, expected[0]):
                trajectories = []
                for implementation in (old, chain_layout):
                    trajectory = []
                    def score(order):
                        trajectory.append(tuple(order))
                        bases = {}; cursor = model.origin
                        for node in order:
                            bases[node] = cursor; cursor += model.strides[node]
                        far = [c for c in calls if not -32256 <= bases[c['b']]+c['toff']-bases[c['a']]-c['off'] <= 32255]
                        bad = sum(not -32256 <= bases[b]+toff-bases[a]-off <= 32255
                                  for a, b, off, toff in hard if a != b)
                        return bad, len({c['target'] for c in far}-model.other_slots), 2*len(far)
                    result = implementation.refine(model, start, score)
                    trajectories.append((result, trajectory))
                self.assertEqual(*trajectories, case)


if __name__ == '__main__':
    unittest.main()
