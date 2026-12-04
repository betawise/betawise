"""Original-search RNG, integer scoring, selector fidelity and phase isolation."""
from array import array
import hashlib
import os
from pathlib import Path
import random
import struct
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
import full_search
import section_layout


def fixture(protected=False,hard=False):
    sections=[dict(name='.text.Os3kEntry',start=100,size=152,provider='0-a.o'),
              dict(name='.text.a',start=252,size=1000,provider='0-a.o'),
              dict(name='.rodata.pad',start=1252,size=32768,provider='1-b.o'),
              dict(name='.text.b',start=34020,size=500,provider='1-b.o')]
    calls=[dict(a=1,b=3,off=100,toff=20,target=34040,oldgot=True,label='call')]
    refs=[(1,3,0,0),(2,2,0,40000)] if hard else []
    return full_search.Model(sections,calls,refs,{34040},{34040} if protected else set())


class OriginalSearch(unittest.TestCase):
    def test_default_dispatch_and_explicit_object_opt_out(self):
        import relative_calls as adapter
        from unittest.mock import Mock
        args = ['-T', str(adapter.ROOT/'os3k/os3k.lds'), '-o', 'probe.elf']
        callback = Mock(return_value=0)
        with patch.dict(os.environ, {}, clear=True), patch.object(full_search, 'optimize', return_value=0) as optimize:
            self.assertEqual(adapter._dispatch_full(args, callback), 0)
            optimize.assert_called_once_with(args, callback)
            callback.assert_not_called()
            with patch.dict(os.environ, {'OS3K_OPTIMIZE': 'objects'}):
                self.assertEqual(adapter._dispatch_full(args, callback), 0)
            callback.assert_called_once_with(args)

    def test_fixed_raw_and_buffered_rng_stream(self):
        generator=full_search.PCG64()
        self.assertEqual([generator.raw() for _ in range(5)],
                         [4072670294090233113,2950192865879279730,5033864825579357814,
                          15713163378383905467,12866283073156488564])
        generator=full_search.PCG64()
        self.assertEqual(generator.random(),0.22077989903349038)
        self.assertEqual(generator.integer(1,1418),1227)
        self.assertEqual(generator.integer(1,1418),227)
        self.assertEqual(generator.random(),0.27288635899457514)
        self.assertEqual(generator.integer(1,1418),323)
        self.assertEqual(generator.random(),0.6974826029864868)
        self.assertEqual(generator.integer(1,1418),1208)
        self.assertEqual(generator.integer(1,1418),1090)
        self.assertEqual(generator.random(),0.4586731420788279)

    def test_singleton_integer_does_not_consume_rng(self):
        a,b=full_search.PCG64(),full_search.PCG64()
        for _ in range(10):self.assertEqual(a.integer(3,4),3)
        self.assertEqual(a.random(),b.random())
        with self.assertRaises(ValueError):a.integer(1,1)

    def test_original_got_weight_and_unknown_user_protection(self):
        self.assertEqual(fixture().score([0,1,2,3]),0)
        self.assertEqual(fixture().score([0,1,3,2]),-26)
        self.assertEqual(fixture(True).score([0,1,3,2]),-2)
        self.assertEqual(fixture(hard=True).score([0,1,2,3]),100000)

    def test_native_library_reused_with_independent_scratch_and_cleanup(self):
        import subprocess
        with patch.object(full_search.subprocess, 'run', wraps=subprocess.run) as run:
            with full_search.native_scope():
                first=full_search.Scorer(fixture())
                work=next(iter(full_search._NATIVE.get().values()))[1]
                first.close()
                self.assertTrue(Path(work.name).exists())
                second=full_search.Scorer(fixture())
                self.assertIs(first.library,second.library)
                self.assertIsNot(first.bases,second.bases)
                for order in [[0,1,2,3],[0,1,3,2]]:
                    self.assertEqual(first(order),fixture().score(order))
                    self.assertEqual(second(order),first(order))
                second.close()
                self.assertEqual(run.call_count,1)
            self.assertFalse(Path(work.name).exists())
            self.assertIsNone(full_search._NATIVE.get())

    def test_native_score_matches_python_and_preserves_model(self):
        model=fixture(hard=True)
        model.calls.append(dict(a=3,b=1,off=20,toff=50,target=302,oldgot=False,label='reverse'))
        model=full_search.Model(model.sections,model.calls,model.hard,{34040},{302})
        before=repr((model.sections,model.calls,model.hard))
        scorer=full_search.Scorer(model)
        try:
            rng=random.Random(41);order=list(range(4))
            for _ in range(1000):
                rng.shuffle(order)
                self.assertEqual(scorer(order),model.score(order))
        finally:scorer.close()
        self.assertEqual(repr((model.sections,model.calls,model.hard)),before)

    def test_native_and_python_search_have_identical_full_trajectory(self):
        model=fixture(hard=True)
        def recorder():
            digest=hashlib.sha256()
            def record(run,step,order,value,accepted,score,best):
                digest.update(struct.pack('<4iii?q',*order,value,score,accepted,best))
            return digest,record
        a,record_a=recorder();b,record_b=recorder()
        first,report_a=full_search.search(model,trace=record_a)
        scorer=full_search.Scorer(model)
        try:second,report_b=full_search.search(model,scorer,record_b)
        finally:scorer.close()
        self.assertEqual(first,second);self.assertEqual(first[0],0)
        self.assertEqual(a.hexdigest(),b.hexdigest())
        self.assertEqual(report_a['runs'],report_b['runs'])
        self.assertEqual(report_a['proposals'],66000)

    def test_neighbor_insertion_order_is_not_sorted(self):
        model=fixture();model.calls.append(dict(a=1,b=2,off=0,toff=0,target=1252,oldgot=False,label='b'))
        model=full_search.Model(model.sections,model.calls,[],{34040},set())
        self.assertEqual(model.neighbors[1],[3,2])

    def test_no_numpy_import_in_native_search(self):
        import builtins
        original=builtins.__import__
        def guarded(name,*args,**kwargs):
            if name.split('.')[0]=='numpy':raise AssertionError('NumPy imported')
            return original(name,*args,**kwargs)
        with patch.object(builtins,'__import__',side_effect=guarded):
            model=fixture();scorer=full_search.Scorer(model)
            try:order,report=full_search.search(model,scorer)
            finally:scorer.close()
        self.assertEqual(sorted(order),[0,1,2,3])
        self.assertEqual(report['proposals'],66000)

    def test_phase_is_nested_and_exception_safe(self):
        self.assertIsNone(full_search.current())
        with self.assertRaises(ValueError):
            with full_search.phase(dict(phase='baseline')) as first:
                with full_search.phase(dict(phase='selected')):
                    self.assertEqual(full_search.current()['phase'],'selected')
                self.assertIs(full_search.current(),first)
                raise ValueError('exit')
        self.assertIsNone(full_search.current())


class Placement(unittest.TestCase):
    def test_original_raw_map_order_and_search_preference_are_separate(self):
        groups=[dict(id='g0',provider='/new/0-a.o',selector='*/0-a.o',bulk=False),
                dict(id='g1',provider='/new/1-b.o',selector='*/1-b.o',bulk=False)]
        model=fixture()
        model.layout_sections=[model.sections[i] for i in [0,2,1,3]]
        expanded,preferred,edges=section_layout.selected(groups,model,[0,1,3,2],['g1','g0'])
        self.assertEqual([group['input_section'] for group in expanded if 'parent' in group],
                         ['.rodata.pad','.text.a','.text.b'])
        self.assertEqual(preferred,['s1','s2','s0'])
        self.assertEqual([group['id'] for group in expanded[-2:]],['g1','g0'])
        self.assertEqual(edges,{'s0','s1','s2'})

    def test_original_boundary_filter_keeps_object_edges(self):
        candidates=[dict(group='a',address=0),dict(group='b',address=200),
                    dict(group='c',address=1200),dict(group='d',address=1300)]
        self.assertEqual(section_layout.boundaries({'b','d'})(candidates),[candidates[0],candidates[1],candidates[3]])


if __name__=='__main__':unittest.main()
