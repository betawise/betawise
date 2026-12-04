"""Exact-byte snapshots never survive mutation or leak mutable containers."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
import elf_snapshot
import copy
import layout_model
from elf_reader import Image

class Snapshots(unittest.TestCase):
    def test_lifetime_failed_parse_and_eviction(self):
        with self.assertRaises(RuntimeError):
            with elf_snapshot.scope() as cache:
                with elf_snapshot.scope() as nested:
                    self.assertIs(cache,nested)
                for _ in range(2):
                    with self.assertRaises(ValueError):
                        cache.get(b'bad',lambda: int('invalid'))
                self.assertEqual(len(cache.entries),0)
                for n in range(40):cache.get(bytes([n]),lambda: object())
                self.assertEqual(len(cache.entries),32)
                self.assertEqual(cache.stats['evictions'],8)
                raise RuntimeError()
        self.assertIsNone(elf_snapshot.current())
        self.assertEqual(len(cache.entries),0)

    def test_same_path_changed_bytes_and_returned_containers(self):
        with tempfile.TemporaryDirectory() as tmp,elf_snapshot.scope() as cache:
            root=Path(tmp);source=root/'x.s';obj=root/'x.o'
            for value in [1,2]:
                source.write_text('.text\n.globl value\n.set value,'+str(value)+'\n')
                subprocess.run([os.environ.get('CROSS_COMPILE','m68k-linux-gnu-')+'as',source,'-o',obj],check=True)
                image=Image(obj);again=Image(obj)
                self.assertEqual(again.values['value'],value)
                model=copy.deepcopy(layout_model.read_model(obj, []))
                model['values']['value']=99
                self.assertEqual(image.values['value'],value)
                self.assertIs(image.relocations,again.relocations)
                with self.assertRaises(TypeError):image.values['value']=99
            self.assertEqual(cache.stats['misses'],2)
            self.assertEqual(cache.stats['hits'],4)

if __name__=='__main__':unittest.main()
