"""Exercise cleanup boundaries against authored disposable source/output trees."""
import importlib.util
from pathlib import Path
import tempfile
import subprocess
import unittest

spec = importlib.util.spec_from_file_location('project_clean', Path(__file__).parents[1]/'clean.py')
clean = importlib.util.module_from_spec(spec)
spec.loader.exec_module(clean)


class Cleanup(unittest.TestCase):
    def test_outputs_and_protected_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = [
                'applets/Demo/build/generated.c', 'tests/qemu/build/test.elf',
                'research/probe/build/result.bin', 'applets/VM/build-extra/test.o',
                'tests/remote/cache-interpreters/request.json', '.relative-calls/record.json',
                'tests/__pycache__/test.pyc', 'research/probe/loose.o',
                'toolchain/build/install/bin/compiler', 'vendor/lib/build/Makefile',
                'vendor/lib/out.o', 'source-build/Makefile', 'source-build/generated.o',
                'tests/mame/private/firmware.OS3KOS', 'tests/mame/private/vendor.OS3KApp',
                'tests/mame/private/saved-session.bin', 'research/probe/source.c',
                'nested/.git/config', 'nested/build/file.o',
            ]
            for name in files:
                path = root/name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('fixture')
            tracked = {'source-build/Makefile', 'research/probe/source.c'}
            targets = {p.relative_to(root).as_posix() for p in
                       clean.generated_paths(root, tracked, {'vendor/lib'})}
            self.assertEqual(targets, {
                'applets/Demo/build', 'tests/qemu/build', 'research/probe/build',
                'applets/VM/build-extra', 'tests/remote/cache-interpreters',
                '.relative-calls', 'tests/__pycache__', 'research/probe/loose.o',
                'source-build/generated.o',
            })

    def test_symlink_is_removed_without_following_its_target(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root, target = Path(tmp), Path(outside)
            (target/'keep.o').write_text('external input')
            (root/'build').symlink_to(target, target_is_directory=True)
            self.assertEqual(list(clean.generated_paths(root, set(), set())), [root/'build'])
            # The cleanup operation must unlink a generated symlink, not rmtree it.
            (root/'build').unlink()
            self.assertTrue((target/'keep.o').is_file())

    def test_submodule_outputs_are_cleaned_but_tracked_build_sources_survive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            module = root/'vendor/library'
            module.mkdir(parents=True)
            subprocess.run(['git', 'init', '-q', str(module)], check=True)
            source = module/'build/Makefile'
            source.parent.mkdir()
            source.write_text('tracked upstream build recipe')
            subprocess.run(['git', '-C', str(module), 'add', 'build/Makefile'], check=True)
            (source.parent/'generated.o').write_text('generated object')
            cache = module/'src/__pycache__'
            cache.mkdir(parents=True)
            (cache/'generated.pyc').write_text('generated cache')
            paths = {p.relative_to(root).as_posix() for p in
                     clean.generated_paths(root, {'vendor/library'}, {'vendor/library'})}
            self.assertEqual(paths, {'vendor/library/build/generated.o',
                                     'vendor/library/src/__pycache__'})
            self.assertTrue(source.is_file())


if __name__ == '__main__':
    unittest.main()
