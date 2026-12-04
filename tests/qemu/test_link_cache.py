"""Caches preserve bytes, archive order, diagnostics and invocation lifetime."""
from contextlib import chdir
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import link_cache
import archive_order
import relative_calls


class LinkCache(unittest.TestCase):
    def test_nested_lifetime_exception_and_settings(self):
        with self.assertRaises(RuntimeError):
            with link_cache.scope() as cache:
                cache.objects['old'] = b'data'
                with link_cache.scope() as nested:
                    self.assertIs(cache, nested)
                text = '.file "original.c"\n nop\n'
                first = link_cache.object_key('cc', text, 'input')
                with patch.dict(os.environ, {'SOME_ASSEMBLER_SETTING': 'different'}):
                    self.assertNotEqual(first, link_cache.object_key('cc', text, 'input'))
                for unsafe in ['nop', '.include "external.s"', '.incbin "external"', '.macro m', '#APP', 'nop; .include "external.s"']:
                    candidate = unsafe if unsafe == 'nop' else text + '\n' + unsafe
                    self.assertIsNone(link_cache.object_key('cc', candidate, 'input'))
                raise RuntimeError()
        self.assertIsNone(link_cache.current())
        self.assertEqual(cache.objects, {})
        with link_cache.scope() as fresh:
            self.assertEqual(fresh.objects, {})

    def test_object_success_and_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp, link_cache.scope() as cache:
            root = Path(tmp)
            def assemble(args, **kwargs):
                Path(args[-1]).write_bytes(b'object')
                return subprocess.CompletedProcess(args, 0, '', '')
            with patch.object(relative_calls, 'render', return_value='.file "input.c"\n nop\n') as render, \
                 patch.object(relative_calls.toolchain, 'assembler_identity', return_value='identity'), \
                 patch.object(relative_calls, 'run', side_effect=assemble) as run:
                for name in ['a.o', 'b.o']:
                    self.assertEqual(relative_calls.compile_record({}, root/name, set()).returncode, 0)
                    self.assertEqual((root/name).read_bytes(), b'object')
                self.assertEqual(run.call_count, 1)
                self.assertEqual(render.call_count, 2)  # report side effects still run
                cache.objects.clear()
                run.side_effect = lambda args, **kw: subprocess.CompletedProcess(args, 1, '', 'failed')
                for name in ['c.o', 'd.o']:
                    self.assertEqual(relative_calls.compile_record({}, root/name, set()).returncode, 1)
                self.assertEqual(run.call_count, 3)
                self.assertEqual(cache.objects, {})

    def test_disabled_objects_and_successful_warnings_are_not_cached(self):
        with tempfile.TemporaryDirectory() as tmp, link_cache.scope() as cache:
            root = Path(tmp)
            def assemble(args, **kwargs):
                Path(args[-1]).write_bytes(b'object')
                return subprocess.CompletedProcess(args, 0, '', 'warning')
            with patch.object(relative_calls, 'render', return_value='.file "input.c"\n nop\n'), \
                 patch.object(relative_calls.toolchain, 'assembler_identity', return_value='identity'), \
                 patch.object(relative_calls, 'run', side_effect=assemble) as run:
                for name in ['a.o', 'b.o']:
                    self.assertEqual(relative_calls.compile_record({}, root/name, set()).stderr, 'warning')
                self.assertEqual(run.call_count, 2)
                self.assertEqual(cache.objects, {})
                with patch.dict(os.environ, {'OS3K_LINK_CACHE': '0'}):
                    self.assertIsNone(link_cache.object_key('cc', '.file "x"\n', 'input'))

    @unittest.skipUnless(shutil.which('ar'), 'requires ar')
    def test_thin_archive_is_not_cached_and_keeps_name_validation(self):
        with tempfile.TemporaryDirectory() as tmp, link_cache.scope() as cache:
            root = Path(tmp); archive = root/'thin.a'; member = root/'external.o'
            member.write_bytes(b'first')
            subprocess.run(['ar', 'rcsT', archive, member], check=True)
            # ar t reports external paths, rejected by the existing policy.
            for value in [b'first', b'second']:
                member.write_bytes(value)
                with self.assertRaises(ValueError):
                    link_cache.members(archive, 'ar')
            self.assertEqual(cache.archives, {})
            # Flat relative names can pass the original loader. External bytes
            # may change without changing the thin archive itself.
            archive.unlink()
            subprocess.run(['ar', 'rcsT', 'thin.a', 'external.o'], cwd=root, check=True)
            with chdir(root):
                for value in [b'third!', b'fourth']:
                    member.write_bytes(value)
                    self.assertEqual(link_cache.members('thin.a', 'ar'), (('external.o', value),))
            self.assertEqual(cache.archives, {})

    @unittest.skipUnless(shutil.which('ar'), 'requires ar')
    def test_archive_content_invalidation_order_and_frozen_restore(self):
        with tempfile.TemporaryDirectory() as tmp, link_cache.scope() as cache:
            root = Path(tmp); archive = root/'test.a'
            paths = [root/'z.o', root/'a.o']
            for path in paths:
                path.write_bytes(path.name.encode())
            subprocess.run(['ar', 'rcs', archive, *paths], check=True)
            original = archive.read_bytes()
            first = link_cache.members(archive, 'ar')
            self.assertEqual(first, (('z.o', b'z.o'), ('a.o', b'a.o')))
            self.assertIs(first, link_cache.members(archive, 'ar'))
            paths[0].write_bytes(b'changed')
            subprocess.run(['ar', 'r', archive, paths[0]], check=True)
            self.assertEqual(link_cache.members(archive, 'ar')[0], ('z.o', b'changed'))
            archive.write_bytes(original)
            with self.assertRaises(RuntimeError):
                with archive_order.frozen([str(archive)], {str(archive): ['a.o', 'z.o']}, 'ar', subprocess.run, root):
                    self.assertEqual([n for n, _ in link_cache.members(archive, 'ar')], ['a.o', 'z.o'])
                    raise RuntimeError()
            self.assertEqual(archive.read_bytes(), original)
            self.assertGreaterEqual(cache.stats['archive_hits'], 2)


if __name__ == '__main__':
    unittest.main()
