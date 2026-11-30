"""Policy generation, custom-script protection and legacy adapter entry point."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import linker_layout


class Layout(unittest.TestCase):
    def test_only_placement_changes(self):
        canonical = (ROOT/'os3k/os3k.lds').read_text()
        self.assertEqual(linker_layout.render(canonical, 'flat'), canonical)
        grouped = linker_layout.render(canonical, 'grouped')
        flat_prefix, flat_tail = canonical.split(linker_layout.BEGIN)
        group_prefix, group_tail = grouped.split(linker_layout.BEGIN)
        self.assertEqual(flat_prefix, group_prefix)
        self.assertEqual(flat_tail.split(linker_layout.END)[1], group_tail.split(linker_layout.END)[1])
        self.assertEqual(grouped.count('__os3k_fixups_end = ABSOLUTE(.);'), 1)
        self.assertNotIn('LONG(0)', grouped)
        self.assertNotIn('MAX(., ORIGIN(ram)', grouped)
        self.assertIn(linker_layout.GROUPED, grouped)

    def test_generated_builtin_and_custom_layout(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); (root/'os3k').mkdir()
            canonical = ROOT/'os3k/os3k.lds'
            (root/'os3k/os3k.lds').write_text(canonical.read_text())
            generated = root/'build/grouped.lds'; generated.parent.mkdir()
            grouped = linker_layout.render(canonical.read_text(), 'grouped')
            generated.write_text(grouped)
            self.assertTrue(linker_layout.is_builtin(generated, root))
            generated.write_text(grouped.replace('LENGTH = 16M', 'LENGTH = 8M'))
            self.assertFalse(linker_layout.is_builtin(generated, root))
            self.assertFalse(linker_layout.is_builtin(None, root))

    def test_invalid_markers_fail_closed(self):
        canonical = (ROOT/'os3k/os3k.lds').read_text()
        for text in [canonical.replace(linker_layout.END, ''), canonical+linker_layout.BEGIN]:
            with self.assertRaises(ValueError):
                linker_layout.render(text, 'grouped')
        with self.assertRaises(ValueError):
            linker_layout.render(canonical, 'unknown')

    def test_generator_noop_preserves_timestamp(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'layout.lds'
            args = [sys.executable, str(ROOT/'tools/linker_layout.py'), 'grouped', '--output', str(path)]
            subprocess.run(args, check=True)
            timestamp = path.stat().st_mtime_ns
            subprocess.run(args, check=True)
            self.assertEqual(timestamp, path.stat().st_mtime_ns)
            self.assertEqual(list(path.parent.glob('*.tmp')), [])

    def test_legacy_alias_without_optimizer_records(self):
        prefix = os.environ.get('CROSS_COMPILE', 'm68k-linux-gnu-')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); objects=[]
            for name in ['a','b']:
                source = root/(name+'.s')
                header = '.section os3k_header,"a"\n.space 148\n.section .text.Os3kEntry,"ax"\n.globl Os3kEntry\nOs3kEntry:rts\n' if name=='a' else ''
                source.write_text(header+f'.section .text.layout_{name},"ax"\n.globl layout_{name}\nlayout_{name}:rts\n.section .rodata.layout_{name},"a"\n.globl data_{name}\ndata_{name}:.word 42\n')
                obj=root/(name+'.o');objects.append(obj)
                subprocess.run([prefix+'as','-m68000',str(source),'-o',str(obj)],check=True)
            for policy,script in [('flat','os3k.lds'),('grouped','os3k-grouped.lds')]:
                for internal in ['0','1']:
                    with self.subTest(policy=policy,internal=internal):
                        output=root/('image-'+policy+internal+'.elf')
                        subprocess.run([sys.executable,str(ROOT/'tools/relative_calls.py'),'ld',*map(str,objects),'-T',str(ROOT/'os3k'/script),'--defsym','__os3k_reloc_size=0','-o',str(output)],
                            env=dict(os.environ,OS3K_INTERNAL_ORDERS=internal),check=True,capture_output=True)
                        from elf_reader import Image
                        values=Image(output).values
                        if policy=='grouped':
                            self.assertLess(values['layout_a'],values['data_a'])
                            self.assertLess(values['data_a'],values['layout_b'])
                        else:
                            self.assertLess(values['layout_a'],values['layout_b'])
                            self.assertLess(values['layout_b'],values['data_a'])



if __name__ == '__main__':
    unittest.main()
