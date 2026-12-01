"""Deterministic layout invariants and independent RAM-first ranking checks."""
import itertools,json,sys,tempfile,unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
import full_search,chain_layout


def fixture():
    sizes=[32,14000,17000,15000,12000,18000]
    sections=[];start=100
    for i,size in enumerate(sizes):
        sections.append(dict(name='.text.'+str(i),provider='0-test.o',start=start,size=size));start+=size
    calls=[dict(a=a,b=b,off=2,toff=0,target=sections[b]['start'],oldgot=True,label=str(i))
           for i,(a,b) in enumerate([(1,4),(2,4),(3,5),(1,5),(5,1)])]
    return full_search.Model(sections,calls,[(1,2,0,0)],{c['target'] for c in calls},set())


def oracle(model,order):
    bases={};cursor=model.origin
    for i in order:bases[i]=cursor;cursor+=model.strides[i]
    far=[c for c in model.calls if not -32256<=bases[c['b']]+c['toff']-bases[c['a']]-c['off']<=32255]
    retained=len({c['target'] for c in far}-model.other_slots)
    bad=sum(not -32256<=bases[b]+toff-bases[a]-off<=32255 for a,b,off,toff in model.hard if a!=b)
    return bad,retained,2*len(far)


class ChainLayout(unittest.TestCase):
    def test_native_ranking_matches_independent_exhaustive_oracle(self):
        model=fixture();scorer=full_search.Scorer(model,ram_first=True)
        try:
            rows=[([0,*p],oracle(model,[0,*p])) for p in itertools.permutations(range(1,6))]
            self.assertEqual(sorted(rows,key=lambda r:scorer(r[0])),sorted(rows,key=lambda r:r[1]))
        finally:scorer.close()

    def test_ram_priority_over_all_code_savings_and_protected_slots(self):
        model=fixture();model.other_slots.add(model.calls[0]['target'])
        model=full_search.Model(model.sections,model.calls,[],model.original_slots,model.other_slots)
        scorer=full_search.Scorer(model,ram_first=True)
        try:
            rows=[([0,*p],oracle(model,[0,*p])) for p in itertools.permutations(range(1,6))]
            self.assertEqual(sorted(rows,key=lambda r:scorer(r[0])),sorted(rows,key=lambda r:r[1]))
        finally:scorer.close()

    def test_clustering_is_repeatable_and_preserves_pinned_entry_and_nodes(self):
        model=fixture();before=repr(model.sections)+repr(model.calls)
        a,report=chain_layout.cluster(model);b,other=chain_layout.cluster(model)
        self.assertEqual((a,report),(b,other));self.assertEqual(a[0],0)
        self.assertEqual(sorted(a),list(range(6)));self.assertGreater(report['merges'],0)
        self.assertEqual(before,repr(model.sections)+repr(model.calls))
        singleton,report=chain_layout.cluster(model,limit=1)
        self.assertEqual(singleton,list(range(6)));self.assertEqual(report['merges'],0)

    def test_hard_relative_pairs_take_priority_over_call_affinity(self):
        model=fixture()
        for section in model.sections:section['size']=12000
        call=dict(a=1,b=3,off=2,toff=0,target=3,oldgot=True,label='call')
        model=full_search.Model(model.sections,[call],[(1,2,0,0)],{3},set())
        order,_=chain_layout.cluster(model,limit=24000)
        self.assertEqual(abs(order.index(1)-order.index(2)),1)
        self.assertNotEqual(abs(order.index(1)-order.index(3)),1)

    def test_refinement_strictly_improves_or_preserves_each_seed(self):
        model=fixture();scorer=full_search.Scorer(model,ram_first=True)
        try:
            for seed in [list(range(6)),chain_layout.cluster(model)[0]]:
                order,report=chain_layout.refine(model,seed,scorer)
                self.assertLessEqual(oracle(model,order),oracle(model,seed))
                self.assertEqual(sorted(order),list(range(6)));self.assertEqual(order[0],0)
                self.assertEqual((order,report),chain_layout.refine(model,seed,scorer))
        finally:scorer.close()

    def test_clustering_stamp_is_link_only(self):
        import build_modes
        tools=Path(full_search.__file__).parent
        enabled={'OS3K_CLUSTER':'1'};disabled={'OS3K_CLUSTER':'0'}
        self.assertEqual(build_modes.signature('compile',tools,enabled),build_modes.signature('compile',tools,disabled))
        self.assertNotEqual(build_modes.signature('link',tools,enabled),build_modes.signature('link',tools,disabled))

    def test_previous_winner_identity_requires_complete_matching_section_set(self):
        model=fixture()
        with tempfile.TemporaryDirectory() as td:
            output=Path(td)/'probe.elf';report=Path(str(output)+'.calls.json')
            saved=[full_search.section_key(model.sections[i]) for i in [0,5,4,3,2,1]]
            report.write_text(json.dumps({'layout_selection':{'selected_sections':saved}}))
            self.assertEqual(full_search.previous_order(output,model),[0,5,4,3,2,1])
            saved.pop();report.write_text(json.dumps({'layout_selection':{'selected_sections':saved}}))
            self.assertIsNone(full_search.previous_order(output,model))

class CheckedSelection(unittest.TestCase):
    def test_publication_does_not_copy_another_candidate_with_shared_prefix(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);winner=root/'cluster.elf';winner.write_text('winner')
            winner.with_suffix('.OS3KApp').write_text('package')
            Path(str(winner)+'.calls.json').write_text('{}')
            (root/'cluster-refined.elf').write_text('loser')
            (root/'cluster-refined.OS3KApp').write_text('loser package')
            out=root/'published'/'final.elf';out.parent.mkdir()
            full_search._publish_baseline(winner,out,['-o',str(out)],'test')
            self.assertEqual(out.read_text(),'winner')
            self.assertEqual(out.with_suffix('.OS3KApp').read_text(),'package')
            self.assertFalse((out.parent/'final-refined.elf').exists())
            self.assertFalse((out.parent/'final-refined.OS3KApp').exists())

    def test_final_links_override_model_and_keep_incumbent_on_failure(self):
        model=fixture();original=list(range(6))
        candidates=[('cluster',[0,5,4,3,2,1]),('cluster-refined',[0,4,5,3,2,1]),
                    ('incumbent-refined',original)]
        sizes={'baseline':(100,1000), 'current-search':(90,900),
               'cluster':(88,1200), 'cluster-refined':(80,600)}
        def callback(args):
            output=Path(args[args.index('-o')+1]);name=output.stem
            if name=='cluster-refined':return 1  # Best prediction, failed check.
            output.write_text(name)
            Path(str(output)+'.calls.json').write_text('{}')
            Path(str(output)+'.order.json').write_text(json.dumps({'groups':[], 'order':[]}))
            return 0
        def image(path):
            ram,rom=sizes[Path(path).stem]
            return SimpleNamespace(values={'__os3k_ram_size':ram,'__os3k_rom_size':rom,'__os3k_got_size':ram})
        fake_scorer=SimpleNamespace(close=lambda:None)
        with tempfile.TemporaryDirectory() as td,patch.dict('os.environ',{'OS3K_CLUSTER':'1'}):
            output=Path(td)/'final.elf'
            with patch.object(full_search.Model,'from_elf',return_value=model), \
                 patch.object(full_search,'Scorer',return_value=fake_scorer), \
                 patch.object(full_search,'search',return_value=(original,{})), \
                 patch.object(full_search,'Image',side_effect=image), \
                 patch.object(chain_layout,'candidates',return_value=(candidates,{})):
                self.assertEqual(full_search.optimize(['-o',str(output)],callback),0)
            self.assertEqual(output.read_text(),'cluster') # RAM wins despite +300 ROM.
            report=json.loads(Path(str(output)+'.calls.json').read_text())['layout_selection']
            self.assertEqual(report['selected'],'cluster')
            self.assertEqual(report['candidates'][2]['status'],1)
            self.assertEqual(report['candidates'][3]['skipped'],'duplicate order')


if __name__=='__main__':unittest.main()
