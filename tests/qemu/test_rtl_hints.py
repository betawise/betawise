"""Optional GCC hints augment, but never replace, the assembly fallback."""
import json
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import relative_calls as adapter
import asm_liveness
import rtl_hints


class Hints(unittest.TestCase):
    def test_capture_and_optional_scratch(self):
        version = subprocess.check_output([adapter.CC, '-dumpfullversion'], text=True)
        if not version.startswith('12.'):
            self.skipTest('RTL reader currently qualified for GCC 12')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'probe.c'
            source.write_text('extern char global;\nunsigned probe(void) { return (unsigned)&global; }\n')
            registry = root / 'records'
            env = {'OS3K_RTL_HINTS': '1', 'OS3K_CLEANUP': '1',
                   'OS3K_ASM_LIVENESS': '1', 'OS3K_A5_CLEANUP': '0'}
            with patch.object(adapter, 'REGISTRY', registry), patch.dict(os.environ, env):
                self.assertEqual(adapter.compiler(['-m68000', '-msep-data', '-ffixed-a5',
                    '-O2', '-fomit-frame-pointer', '-c', str(source), '-o', str(root/'probe.o')]), 0)
                record = json.loads(next(registry.glob('*.json')).read_text())
                self.assertGreater(record['rtl_stats']['mapped_instructions'], 0)
                site = next(s for s in record['sites'] if s['register'] == '%d0')
                self.assertIn(8, site['rtl']['free'])
                adapter.render(record, set(), {site['label']})
                report = asm_liveness.REPORTS[record['object']][0]
                self.assertEqual(report['proof']['%a0'], 'rtl-free')
                self.assertEqual(report['scratch'], '%a0')
                driver = '.text\n.globl _start\n_start:\n lea stack+256,%sp\n lea 0x80000000,%a5\n lea report,%a4\n'
                for flags in range(32):
                    driver += (f' move.w #{flags},%ccr\n jsr probe\n'
                               ' move.w %sr,%d1\n and.l #31,%d1\n'
                               ' move.l %d0,(%a4)+\n move.l %sp,(%a4)+\n move.l %d1,(%a4)+\n')
                driver += (' moveq #4,%d0\n moveq #1,%d1\n move.l #report,%d2\n'
                           ' move.l #384,%d3\n trap #0\n moveq #1,%d0\n moveq #0,%d1\n trap #0\n'
                           '.data\n.globl global\nglobal: .long 123\nreport: .space 384\nstack: .space 256\n'
                           '.section .note.GNU-stack,"",@progbits\n')
                (root/'driver.s').write_text(driver)
                (root/'test.lds').write_text('ENTRY(_start)\nSECTIONS { .text 0x10000 : { *(.text*) } .got 0x80000000 : { *(.got*) } .data 0x80001000 : { *(.data*) } }\n')
                subprocess.run([adapter.CC, '-m68000', '-c', root/'driver.s', '-o', root/'driver.o'], check=True)
                outputs = []
                for name, disabled in [('original', {s['label'] for s in record['sites']}), ('hints', set())]:
                    obj = root/(name+'.o')
                    result = adapter.compile_record(record, obj, disabled)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    elf = root/(name+'.elf')
                    subprocess.run([adapter.LD, '-T', root/'test.lds', root/'driver.o', obj, '-o', elf], check=True)
                    outputs.append(subprocess.check_output(['qemu-m68k', '-cpu', 'm68000', elf]))
                self.assertEqual(len(outputs[0]), 384)
                self.assertEqual(outputs[0], outputs[1])
                with patch.dict(os.environ, {'OS3K_RTL_HINTS': '0'}):
                    adapter.render(record, set(), {site['label']})
                    self.assertIsNone(asm_liveness.REPORTS[record['object']][0]['scratch'])
                site.pop('rtl')
                adapter.render(record, set(), {site['label']})
                self.assertIsNone(asm_liveness.REPORTS[record['object']][0]['scratch'])

    def test_structural_reader_rejects_malformed_input(self):
        for text in ['(reg:SI 0]', '[reg:SI 0)', '(reg:SI 0) junk',
                     '(reg:SI 0) (reg:SI 1)', 'junk (reg:SI 0)',
                     '(reg:SI "unterminated)', '(parallel [(use (reg:SI 0)))]',
                     '(' * 257 + ')' * 257]:
            with self.subTest(text=text[:80]):
                with self.assertRaises(rtl_hints.Unsupported):
                    rtl_hints.tree(text)

    def test_structural_reader_preserves_atoms_and_vectors(self):
        node = rtl_hints.tree(
            '(parallel [(set (reg/v:SI 0 [orig:33 x]) '
            '(symbol_ref:SI "a(b)[c]")) (use (reg:SI 8 %a0))])')
        self.assertEqual(rtl_hints.head(node), 'parallel')
        self.assertEqual(node[1][0], 'vector')
        self.assertEqual(node[1][1][1][0], 'reg/v:SI')
        self.assertEqual(node[1][1][2][1], '"a(b)[c]"')

    def test_reviewed_register_effects(self):
        # Expectations are architectural masks, independent of captured output.
        cases = [
            ('(set (reg:SI 0 %d0) (reg:SI 8 %a0))', 1 << 8, 1),
            ('(set (reg:QI 0 %d0) (reg:QI 1 %d1))', 3, 1),
            ('(set (reg:DI 0 %d0) (reg:DI 2 %d2))', 12, 3),
            ('(set (mem:SI (reg:SI 8 %a0)) (reg:SI 0 %d0))', 257, 0),
            ('(parallel [(set (reg:SI 0 %d0) (reg:SI 1 %d1)) '
             '(clobber (reg:SI 8 %a0))])', 2, 257),
        ]
        for text, uses, defs in cases:
            with self.subTest(text=text):
                self.assertEqual(rtl_hints.effects(rtl_hints.tree(text)), (uses, defs))

    def test_opaque_functions_rejected(self):
        for text in ['(asm_operands "x")', '(asm_input "x")',
                     '(set (pc) (reg:SI 8 %a0))']:
            with self.assertRaises(rtl_hints.Unsupported):
                rtl_hints.parse_function(text)

    def test_site_offsets_include_calls(self):
        source = '\tmove.l f@GOT(%a5),%a0\n\tjsr (%a0)\n\tmove.l g@GOT(%a5),%d0\n'
        record = adapter.make_record(source, Path('/tmp/hint-offset.o'),
                                     {0: {'uid': 1}, 2: {'uid': 2}})
        self.assertEqual([s['rtl']['uid'] for s in record['sites']], [1, 2])

    def test_quoted_annotation_text_is_preserved(self):
        literal = '\t.ascii "literal | 123 [pattern]"\n'
        source, mapping = rtl_hints.strip_debug(literal)
        self.assertIn(literal, source)
        self.assertEqual(mapping, {})

    def test_memory_clobber_preserves_address_liveness(self):
        node = rtl_hints.tree('(clobber (mem:SI (reg:SI 8 %a0)))')
        self.assertEqual(rtl_hints.effects(node), (1 << 8, 0))


if __name__ == '__main__':
    unittest.main()
