"""Archive selection is fixed without leaking changes into fallback inputs."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import archive_order


class ArchiveOrder(unittest.TestCase):
    def test_only_extraction_preamble_is_parsed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'link.map'
            path.write_text('Archive member included to satisfy reference by file (symbol)\n\n'
                '/tmp/test.a(second.o)\n  first.o (symbol)\n/tmp/test.a(first.o)\n'
                '\nDiscarded input sections\n/tmp/test.a(discarded.o)\n')
            self.assertEqual(archive_order.selected(path, ['/tmp/test.a']),
                {'/tmp/test.a': ['second.o', 'first.o']})
            self.assertEqual(archive_order.selected(path, ['/tmp/other.a']), {})
            path.write_text('Memory Configuration\n')
            self.assertEqual(archive_order.selected(path, ['/tmp/test.a']), {})

    @unittest.skipUnless(shutil.which('ar'), 'requires ar')
    def test_subset_order_and_restoration_even_on_exception(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = []
            for name in ['first.o', 'second.o', 'unused.o']:
                path = root / name
                path.write_bytes(name.encode())
                files.append(str(path))
            archive = str(root / 'test.a')
            subprocess.run(['ar', 'rcs', archive, *files], check=True, capture_output=True)
            original = Path(archive).read_bytes()
            selection = {archive: ['second.o', 'first.o']}
            for fail in [False, True]:
                try:
                    with archive_order.frozen([archive, archive], selection, 'ar', subprocess.run, root) as args:
                        self.assertEqual(args, ['--whole-archive', archive, '--no-whole-archive'] * 2)
                        self.assertEqual(subprocess.check_output(['ar', 't', archive], text=True).splitlines(),
                            ['second.o', 'first.o'])
                        self.assertEqual(subprocess.check_output(['ar', 'p', archive, 'second.o']), b'second.o')
                        if fail:
                            raise RuntimeError('rejected link')
                except RuntimeError:
                    self.assertTrue(fail)
                self.assertEqual(Path(archive).read_bytes(), original)
