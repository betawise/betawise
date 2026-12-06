#!/usr/bin/env python3
"""Run only the archived multi-start tests against an experimental prefix."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'tests/toolchain'))
spec = importlib.util.spec_from_file_location('native', ROOT/'tests/toolchain/check.py')
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)
run, elf, symbols = native.run, native.elf, native.symbols


class MultiStartTests(native.NativeLink):
    def test_multistart_is_deterministic_and_cycle_bounded(self):
        code = '.text\n.globl Os3kEntry\nOs3kEntry:rts\n'
        for i in range(72):
            code += (f'.section .text.f{i},"ax"\nf{i}:lea 0(%pc),%a0\n'
                     f'os3k_ref value{i},%a0\nrts\n')
        code += '.section .rodata.bulk,"a"\n.space 40000\n'
        for i in range(72):
            code += f'.section .rodata.v{i},"a"\nvalue{i}:.long {i}\n'
        code += '.data\n' + ''.join(f'.long f{i}\n' for i in range(72))
        report = self.out/'search-sites.json'
        common = ('--os3k-report-sites='+str(report),'--os3k-report')
        output,_ = self.link(code,extra=common+('--os3k-no-multistart',))
        baseline = symbols(elf(output))
        before = json.loads(report.read_text())['sites']
        output,trace = self.link(code,extra=common+('--os3k-search-steps=1024',),verify=True)
        image = output.read_bytes()
        current = symbols(elf(output))
        after = json.loads(report.read_text())['sites']
        self.assertLessEqual(current['__os3k_rom_size'],baseline['__os3k_rom_size'])
        self.assertEqual(current['__os3k_ram_size'],baseline['__os3k_ram_size'])
        key = lambda r:(r['section'],r['offset'],r['kind'])
        costs = {key(r):r['cycles'] for r in before}
        self.assertEqual(set(costs),{key(r) for r in after})
        self.assertTrue(all(r['cycles']<=costs[key(r)] for r in after))
        self.assertIn(b'searched',trace.stderr)
        output,_ = self.link(code,extra=common+('--os3k-search-steps=1024',))
        self.assertEqual(output.read_bytes(),image)

    def test_multistart_rejects_invalid_budgets(self):
        for value in ('0','-1','1000001','invalid','1x',''):
            with self.subTest(value=value):
                result=run([PREFIX+'ld','--os3k-search-steps='+value],success=False)
                self.assertNotEqual(result.returncode,0)
                self.assertIn(b'requires 1..1000000',result.stderr)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', required=True)
    args = parser.parse_args()
    PREFIX = native.PREFIX = args.prefix
    suite = unittest.TestSuite(MultiStartTests(name) for name in MultiStartTests.__dict__
                               if name.startswith('test_'))
    sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
