"""Real preparation and incremental invalidation against pinned inputs, offline."""
from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('fizmo_prepare', ROOT/'prepare.py')
port = importlib.util.module_from_spec(spec)
spec.loader.exec_module(port)


def snapshot(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


class Preparation(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='fizmo-prepare-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)/'port fixture'
        self.root.mkdir()
        for library in port.LIBRARIES:
            (self.root/library).symlink_to(ROOT/library, target_is_directory=True)
        shutil.copytree(ROOT/'patches', self.root/'patches')
        for name in ('prepare.py', 'Makefile'):
            shutil.copyfile(ROOT/name, self.root/name)

    def prepare(self, **options):
        with redirect_stdout(io.StringIO()):
            return port.prepare(self.root, **options)

    def mutable_library(self):
        path = self.root/'libfizmo'
        path.unlink()
        subprocess.run(['git', 'clone', '-q', '--shared', str(ROOT/'libfizmo'), str(path)], check=True)
        return path

    def test_repeat_preparation_is_fresh_and_leaves_upstream_unchanged(self):
        upstream = {name: snapshot(ROOT/name/'src') for name in port.LIBRARIES}
        self.prepare()
        before = {name: snapshot(self.root/'build'/name) for name in port.LIBRARIES}
        stale = self.root/'build/libfizmo/stale.c'
        stale.write_text('not an upstream input')
        self.prepare()
        self.assertFalse(stale.exists())
        for name in port.LIBRARIES:
            self.assertEqual(before[name], snapshot(self.root/'build'/name))
            self.assertEqual(upstream[name], snapshot(ROOT/name/'src'))

    def test_unchanged_receipt_keeps_mtime_but_missing_output_rebuilds(self):
        self.assertTrue(self.prepare(force=False))
        stamp = self.root/'build/prepared'
        mtime = stamp.stat().st_mtime_ns
        self.assertFalse(self.prepare(force=False))
        self.assertEqual(mtime, stamp.stat().st_mtime_ns)
        output = self.root/'build/libfizmo/interpreter/fizmo.c'
        output.unlink()
        self.assertTrue(self.prepare(force=False))
        self.assertTrue(output.is_file())

    def test_source_deletion_invalidates_and_removes_stale_generated_copy(self):
        library = self.mutable_library()
        self.prepare(allow_dirty=True)
        source = library/'src/tools/types.c'
        output = self.root/'build/libfizmo/tools/types.c'
        self.assertTrue(output.is_file())
        source.unlink()
        self.assertTrue(self.prepare(force=False, allow_dirty=True))
        self.assertFalse(output.exists())

    def test_old_mtime_source_addition_and_edit_invalidate(self):
        library = self.mutable_library()
        self.prepare(allow_dirty=True)
        source = library/'src/tools/review-input.c'
        source.write_text('first version')
        os.utime(source, (1, 1))
        self.assertTrue(self.prepare(force=False, allow_dirty=True))
        source.write_text('second version')
        os.utime(source, (1, 1))
        self.assertTrue(self.prepare(force=False, allow_dirty=True))
        self.assertEqual('second version', (self.root/'build/libfizmo/tools/review-input.c').read_text())

    def test_unreviewed_revision_fails_then_reviewed_base_change_invalidates(self):
        library = self.mutable_library()
        self.prepare()
        subprocess.run(['git', '-C', str(library), '-c', 'user.name=Preparation Test',
            '-c', 'user.email=prepare@example.invalid', 'commit', '-q', '--allow-empty',
            '-m', 'Test another upstream revision'], check=True)
        with self.assertRaisesRegex(SystemExit, 'does not match patch base'):
            self.prepare(force=False)
        self.assertFalse((self.root/'build/prepared').exists())
        revision = subprocess.check_output(['git', '-C', str(library), 'rev-parse', 'HEAD'], text=True).strip()
        metadata = self.root/'patches/upstream.json'
        data = json.loads(metadata.read_text());old = data['libfizmo']['base_commit']
        data['libfizmo']['base_commit'] = revision
        metadata.write_text(json.dumps(data))
        for patchfile in (self.root/'patches/libfizmo').glob('*.patch'):
            patchfile.write_text(patchfile.read_text().replace(old, revision))
        self.assertTrue(self.prepare(force=False))
        receipt = json.loads((self.root/'build/prepared').read_text())
        self.assertEqual(revision, receipt['inputs']['sources']['libfizmo']['commit'])

    def test_dirty_upstream_requires_explicit_development_option(self):
        library = self.mutable_library()
        (library/'src/tools/review-input.c').write_text('development only')
        with self.assertRaisesRegex(SystemExit, 'dirty upstream sources'):
            self.prepare()
        self.assertTrue(self.prepare(allow_dirty=True))

    def test_incompatible_patch_does_not_publish_or_leave_success_stamp(self):
        self.prepare()
        before = {name: snapshot(self.root/'build'/name) for name in port.LIBRARIES}
        bad = 'libfizmo/99-incompatible.patch'
        metadata = json.loads((self.root/'patches/upstream.json').read_text())
        (self.root/'patches'/bad).write_text(
            'Subject: Test incompatible patch\nBase-Commit: '+metadata['libfizmo']['base_commit']+
            '\nUpstream-Status: Test\nTests: Preparation regression\n\n'
            '--- a/interpreter/fizmo.c\n+++ b/interpreter/fizmo.c\n'
            '@@ -1 +1 @@\n-this_context_does_not_exist\n+replacement\n')
        series = self.root/'patches/series'
        series.write_text(series.read_text()+'after-locales '+bad+'\n')
        with self.assertRaisesRegex(SystemExit, 'Cannot apply '+bad):
            self.prepare()
        self.assertFalse((self.root/'build/prepared').exists())
        for name in port.LIBRARIES:
            self.assertEqual(before[name], snapshot(self.root/'build'/name))
        self.assertFalse(list((self.root/'build').glob('prepare-*')))

    def test_patch_offsets_are_not_silently_accepted(self):
        patchfile = self.root/'patches/libfizmo/00-readonly-locale-generator.patch'
        text = patchfile.read_text()
        patchfile.write_text(re.sub(r'@@ -\d+,', '@@ -1,', text, count=1))
        with self.assertRaisesRegex(SystemExit, 'Cannot apply .* exactly'):
            self.prepare()
        self.assertFalse((self.root/'build/prepared').exists())

    def test_patch_series_edit_invalidates_even_with_old_mtime(self):
        self.prepare()
        series = self.root/'patches/series'
        series.write_text(series.read_text()+'# Reviewed annotation\n')
        os.utime(series, (1, 1))
        self.assertTrue(self.prepare(force=False))

    def test_missing_submodule_fails_without_a_success_stamp(self):
        (self.root/'libmonospaceif').unlink()
        with self.assertRaisesRegex(SystemExit, 'Initialize the Fizmo submodule'):
            self.prepare()
        self.assertFalse((self.root/'build/prepared').exists())

    def test_host_compiler_failure_does_not_leave_a_success_stamp(self):
        with patch.dict(os.environ, {'HOSTCC': 'false'}):
            with self.assertRaises(subprocess.CalledProcessError):
                self.prepare()
        self.assertFalse((self.root/'build/prepared').exists())
        self.assertFalse(list((self.root/'build').glob('prepare-*')))


if __name__ == '__main__':
    unittest.main()
