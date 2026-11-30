"""In-memory cache isolation, invalidation and cleanup-report correctness."""
from copy import deepcopy
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import order_solver
import render_cache


def fixture(address=False):
    state = dict(groups=[dict(id='a',start=1000,end=2000,size=1000,bulk=False),
                         dict(id='b',start=2000,end=3000,size=1000,bulk=False)],order=['a','b'])
    model = dict(sites={'x':{'kind':'address' if address else 'call'}},
                 addresses={'x':1100},targets={'x':2100},ram=set(),rom={'x'},
                 deltas={'x':-2},slots={('target',0):['x']},
                 values={'__os3k_got_size':16,'__os3k_ram_size':100,'__os3k_rom_size':4000})
    return model,state


class LayoutCache(unittest.TestCase):
    def test_projection_reuses_exact_result_and_normalizes_order(self):
        model,state=fixture();cache=order_solver.LayoutResults(model,state,enabled=True)
        basic=order_solver.evaluate(model,state,[],cache=cache)
        projected=order_solver.evaluate(model,state,['a','b'],projection=True,cache=cache)
        exact=order_solver._evaluate(model,state,['a','b'],projection=True)
        self.assertEqual(basic['sizes'],exact['sizes'])
        self.assertEqual(projected['groups'],exact['groups'])
        for address in [999,1000,1100,1102,1999,2000,2100,3000]:
            self.assertEqual(projected['moved'](address),exact['moved'](address))
        self.assertEqual(cache.stats,dict(requests=2,hits=1,computations=1,entries=1))

    def test_returned_containers_cannot_poison_cache(self):
        model,state=fixture();cache=order_solver.LayoutResults(model,state,enabled=True)
        result=cache.evaluate([],projection=True)
        result['sizes']['ram']=-1;result['order'].reverse();result['disabled'].add('bogus')
        result['groups'][0]['start']=-1
        again=cache.evaluate([],projection=True)
        self.assertEqual(again['sizes']['ram'],84)
        self.assertEqual(again['order'],['a','b'])
        self.assertNotIn('bogus',again['disabled'])
        self.assertEqual(again['groups'][0]['start'],1000)

    def test_nested_metadata_is_isolated_with_caching_on_and_off(self):
        for enabled in [True,False]:
            model,state=fixture();state['groups'][0]['notes']={'tags':['original']}
            cache=order_solver.LayoutResults(model,state,enabled=enabled)
            first=cache.evaluate([],projection=True)
            first['groups'][0]['notes']['tags'].append('poison')
            self.assertEqual(cache.evaluate([],projection=True)['groups'][0]['notes']['tags'],['original'])

    def test_new_discovery_has_new_snapshot_and_no_stale_model(self):
        model,state=fixture();old=order_solver.LayoutResults(model,state,enabled=True)
        old.evaluate([])
        model['targets']['x']=100000
        state['groups'][0]['selector']='changed'
        self.assertEqual(old.evaluate([])['sizes']['ram'],84)
        fresh=order_solver.LayoutResults(model,state,enabled=True)
        self.assertEqual(fresh.evaluate([])['sizes']['ram'],100)
        self.assertEqual(fresh.stats['hits'],0)

    def test_margin_rom_policy_and_order_are_separate_keys(self):
        model,state=fixture(address=True);cache=order_solver.LayoutResults(model,state,enabled=True)
        self.assertEqual(cache.evaluate([])['sizes']['ram'],84)
        self.assertEqual(cache.evaluate([],rom_addresses=False)['sizes']['ram'],100)
        self.assertEqual(cache.evaluate([],margin=32700)['sizes']['ram'],100)
        self.assertEqual(cache.evaluate(['b','a'])['order'],['b','a'])
        self.assertEqual(cache.stats['computations'],4)

    def test_disabled_and_no_lookup_file_access(self):
        model,state=fixture();cache=order_solver.LayoutResults(model,state,enabled=False)
        with patch.object(Path,'read_bytes',side_effect=AssertionError('file read')):
            cache.evaluate([]);cache.evaluate([],projection=True)
        self.assertEqual(cache.stats['computations'],2)
        self.assertEqual(cache.stats['hits'],0)


class RenderCache(unittest.TestCase):
    def record(self):
        return dict(object='object',assembly='original',sites=[dict(label='a'),dict(label='b')])

    def test_hit_restores_reports_without_aliasing_or_global_decisions(self):
        cache=render_cache.RenderCache();record=self.record();tables=[{}, {}, {}];calls=[]
        def compute(record,disabled,rom):
            calls.append(1);tables[0]['object']=[dict(proof='verified')]
            tables[2]['object']=[]
            return 'rendered'
        first=cache.render(record,{'a'},{'b'},compute,tables)
        tables[0].clear();tables[1]['object']=['wrong'];tables[2].clear()
        second=cache.render(record,{'a','foreign'},{'b','foreign'},compute,tables)
        self.assertEqual(first,second);self.assertEqual(len(calls),1)
        self.assertEqual(tables[0]['object'],[dict(proof='verified')])
        self.assertNotIn('object',tables[1]);self.assertEqual(tables[2]['object'],[])
        tables[0]['object'][0]['proof']='corrupted'
        cache.render(record,{'a'},{'b'},compute,tables)
        self.assertEqual(tables[0]['object'][0]['proof'],'verified')

    def test_input_decisions_islands_and_settings_invalidate(self):
        cache=render_cache.RenderCache();record=self.record();tables=[{}];calls=[]
        def compute(record,disabled,rom):calls.append(1);return str(len(calls))
        cache.render(record,set(),set(),compute,tables)
        cache.render(record,{'a'},set(),compute,tables)
        cache.render(record,{'a'},{'b'},compute,tables)
        record['assembly']='edited';cache.render(record,{'a'},{'b'},compute,tables)
        record['pc_island_calls']={'a':'stub'};cache.render(record,{'a'},{'b'},compute,tables)
        record['pc_island_stubs']=[dict(destination='target')];cache.render(record,{'a'},{'b'},compute,tables)
        with patch.dict(os.environ,{'OS3K_POST_CLEANUP':'0'}):
            cache.render(record,{'a'},{'b'},compute,tables)
        self.assertEqual(len(calls),7);self.assertEqual(cache.stats['hits'],0)

    def test_failures_are_not_cached(self):
        cache=render_cache.RenderCache();calls=[]
        def compute(*args):
            calls.append(1)
            if len(calls)==1:raise ValueError('proof failed')
            return 'ok'
        with self.assertRaises(ValueError):cache.render(self.record(),set(),set(),compute,[{}])
        self.assertEqual(len(cache.entries),0)
        cache.render(self.record(),set(),set(),compute,[{}])
        cache.render(self.record(),set(),set(),compute,[{}])
        self.assertEqual(len(calls),2)

    def test_scope_is_nested_bounded_and_exception_safe(self):
        self.assertIsNone(render_cache.current())
        with self.assertRaises(ValueError):
            with render_cache.scope() as outer:
                with render_cache.scope() as inner:self.assertIs(inner,outer)
                outer.entries['example']='value'
                raise ValueError('exit')
        self.assertIsNone(render_cache.current());self.assertEqual(outer.entries,{})
        with render_cache.scope() as fresh:self.assertIsNot(fresh,outer)

    def test_non_json_records_and_disabled_cache_preserve_compute(self):
        record=self.record();record['custom']={1,2}
        calls=[]
        def compute(*args):calls.append(1);return 'ok'
        cache=render_cache.RenderCache()
        for _ in range(2):cache.render(record,set(),set(),compute,[{}])
        self.assertEqual(cache.stats['uncacheable'],2);self.assertEqual(cache.stats['hits'],0)
        off=render_cache.RenderCache(enabled=False)
        for _ in range(2):off.render(self.record(),set(),set(),compute,[{}])
        self.assertEqual(len(calls),4);self.assertEqual(off.stats['hits'],0)


if __name__=='__main__':unittest.main()
