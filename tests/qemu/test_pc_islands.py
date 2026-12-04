"""Discovery projection preserves GOT identity and uses the selected order."""
import sys,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
import order_solver,pc_islands
from elf_reader import Symbol,Relocation,R_68K_GOT16O

class Projection(unittest.TestCase):
    def test_remaining_got_and_site_pc(self):
        symbol=Symbol((1,2),'target',0,1,'STT_SECTION')
        image=NS(values={'near':1000,'far':1200},sections={1:'.rom'},relocations=[
            Relocation(1002,R_68K_GOT16O,symbol,1100),
            Relocation(1202,R_68K_GOT16O,symbol,41020)])
        state={'groups':[dict(id='a',start=1000,end=41000,size=40000,bulk=False),
                         dict(id='b',start=41000,end=42000,size=1000,bulk=False)],'order':['a','b']}
        model=dict(sites={'near':{},'far':{}},addresses={'near':1000,'far':1200},
            targets={'near':1100,'far':41020},ram=set(),rom={'near','far'},
            deltas={'near':-2,'far':-2},slots={((1,2),1100):['near'],((1,2),41020):['far']},
            values={'__os3k_got_size':20,'__os3k_ram_size':100,'__os3k_rom_size':42000})
        with patch.object(order_solver,'Image',return_value=image),patch.object(order_solver,'read_model',return_value=model):
            projected,layout=order_solver.project(image,[],state,['a','b'])
        self.assertEqual(projected.values['far'],1198)
        self.assertEqual(len(projected.relocations),1)
        self.assertEqual(projected.relocations[0].offset,1200)
        self.assertEqual(projected.relocations[0].target,41018)
        self.assertEqual(projected.relocations[0].symbol.key,(1,2))
        self.assertEqual(layout['groups'][1]['start'],40998)

    def test_configure_is_reversible(self):
        record=dict(object='main',sites=[dict(label='site')]);records=[(record,None,None)]
        plan=dict(name='stub',host='main',labels=['site'])
        pc_islands.configure(records,[plan]);self.assertEqual(record['pc_island_calls'],{'site':'stub'})
        pc_islands.configure(records,[])
        self.assertNotIn('pc_island_calls',record);self.assertNotIn('pc_island_stubs',record)

    def test_weighted_complete_and_partial(self):
        # Four intermediates connect a single caller to its target. The
        # complete conversion spends ROM to free a slot; partial must reject.
        boundaries=[dict(address=a,padding=0) for a in [24000,48000,72000,96000]]
        margin=512
        adjacency=[[j for j,b in enumerate(boundaries) if j!=i and abs(a['address']-b['address'])<32000]
                   for i,a in enumerate(boundaries)]
        group=[dict(pc=120000,target=0)]
        full=pc_islands._network_candidates(group,False,boundaries,adjacency,margin,4,4)
        self.assertEqual(full['ram'],4);self.assertEqual(full['rom'],-10)
        self.assertEqual(full['score'],6);self.assertEqual(max(full['depths'].values()),4)
        self.assertIsNone(pc_islands._network_candidates(group,True,boundaries,adjacency,margin,4,4))
        self.assertIsNone(pc_islands._network_candidates(group,False,boundaries,adjacency,margin,0,4))
        self.assertIsNone(pc_islands._network_candidates(group,False,boundaries,adjacency,margin,4,3))

    def test_partial_rom_gain(self):
        boundaries=[dict(address=24000,padding=0)]
        group=[dict(pc=48000,target=0) for _ in range(3)]
        result=pc_islands._network_candidates(group,True,boundaries,[[]],512,4,4)
        self.assertEqual(result['ram'],0);self.assertEqual(result['rom'],2)
        self.assertEqual(result['score'],2)
        self.assertIsNone(pc_islands._network_candidates(group[:2],True,boundaries,[[]],512,4,4))

    def test_prune_before_overflowing_an_existing_reference(self):
        groups=[dict(id='a',start=0,end=10000,size=10000),
                dict(id='m',start=10000,end=20000,size=10000),
                dict(id='b',start=20000,end=80000,size=60000)]
        image=NS(values={'call':40000},direct_ranges=[dict(source=4000,target=36638)])
        node=dict(name='island',network='network',network_score=18,labels=['call'],
            boundary=dict(group='m',side='start',address=10000),target=26000,
            target_name='target',call_pc_offsets={'call':2})
        kept,removed=pc_islands._prune_ranges(image,dict(groups=groups),[node],512)
        self.assertFalse(kept);self.assertEqual(removed,['network'])

    def test_existing_near_limit_references_must_not_get_worse(self):
        groups=[dict(id='a',start=0,end=10000,size=10000),
                dict(id='m',start=10000,end=20000,size=10000),
                dict(id='b',start=20000,end=80000,size=60000)]
        node=dict(name='island',network='network',network_score=18,labels=['call'],
            boundary=dict(group='m',side='start',address=10000),target=26000,
            target_name='target',call_pc_offsets={'call':2})
        for source,target in [(4000,36766),(36766,4000)]:
            image=NS(values={'call':40000},direct_ranges=[dict(source=source,target=target)])
            kept,removed=pc_islands._prune_ranges(image,dict(groups=groups),[node],512)
            self.assertFalse(kept);self.assertEqual(removed,['network'])
        # A reference wholly after the new stub stays valid even though it
        # starts with less than the usual planning headroom.
        image=NS(values={'call':40000},direct_ranges=[dict(source=45000,target=77766)])
        kept,removed=pc_islands._prune_ranges(image,dict(groups=groups),[node],512)
        self.assertEqual(kept,[node]);self.assertFalse(removed)

    def test_pruning_is_independent_of_reference_order(self):
        # A affects only the first span; B affects both. Address-order pruning
        # removes A then B. Visiting the second span first would remove only B.
        # This used to depend on the hash order of the projected ROM-label set.
        groups=[dict(id='pre',start=-12000,end=0,size=12000),
                dict(id='a',start=0,end=5000,size=5000),
                dict(id='b',start=5000,end=20000,size=15000),
                dict(id='c',start=20000,end=60000,size=40000)]
        refs=[dict(label='first',source=0,target=32638),
              dict(label='second',source=10000,target=42638)]
        nodes=[dict(name=name,network=name,network_score=score,labels=[call],
                    boundary=dict(group=group,side='start',address=address),
                    target=26000,target_name='target',call_pc_offsets={call:2})
               for name,score,call,group,address in
               [('A',1,'call_a','b',5000),('B',2,'call_b','c',20000)]]
        results=[]
        for order in [refs,refs[::-1]]:
            image=NS(values={'call_a':-10000,'call_b':-11000},direct_ranges=order)
            kept,removed=pc_islands._prune_ranges(image,dict(groups=groups),nodes,512)
            results.append(([p['name'] for p in kept],removed))
        self.assertEqual(results[0],([],['A','B']))
        self.assertEqual(results[0],results[1])

    def test_explicit_opt_out(self):
        import os
        with patch.dict(os.environ,{'OS3K_PC_ISLANDS':'0'}):self.assertFalse(pc_islands.enabled())

class BoundaryFilter(unittest.TestCase):
    def test_filtered_graph_is_used_for_planning(self):
        image=NS(values={'call':48000},sections={1:'.rom'},relocations=[
            Relocation(48002,R_68K_GOT16O,Symbol((1,2),'target',0,1,'STT_FUNC'),0)])
        record=dict(object='main',sites=[dict(label='call',target='target')])
        groups=[dict(id=name,start=start,end=end,size=end-start,bulk=False)
                for name,start,end in [('a',0,24000),('b',24000,48000),('c',48000,49000)]]
        plans,report=pc_islands.plan(image,[(record,None,None)],dict(groups=groups),{'call'},
            boundary_filter=lambda boundaries:[b for b in boundaries if b['address']==24000])
        self.assertEqual(report['boundary_count'],1)
        self.assertEqual(report['planned_calls'],1)
        self.assertEqual(len(plans),1)
        self.assertEqual(plans[0]['boundary']['address'],24000)

if __name__=='__main__':unittest.main()
