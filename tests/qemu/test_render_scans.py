"""Rendering scan optimizations keep boundaries and cached views exact."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
import a5_cleanup
import post_cleanup
import assembly_analysis
import render_cache
import operand_folding

class RenderScans(unittest.TestCase):
    def test_a5_indexed_boundaries_preserve_rejection_and_missing_size(self):
        body=' move.l %a5,-(%sp)\n move.l (%sp)+,%a5\n rts\n'
        source='.type f,@function\nf:\n'+body+'.size f,.-f\n'
        result,reports=a5_cleanup._transform(source,'indexed')
        self.assertTrue(reports[0]['accepted'])
        self.assertNotIn('move.l %a5,-(%sp)',result)
        for text,reason in [('#APP\n'+source+'#NO_APP\n','inline-assembly'),
                            (source.replace(' rts',' .type nested,@object\n rts'),'nested-type'),
                            (source.replace('f:\n','wrong:\n'),'missing-entry-label')]:
            _,report=a5_cleanup._transform(text,'indexed')
            self.assertEqual(report[0]['reason'],reason)
        missing=source.replace('.size f,.-f\n','')
        self.assertEqual(a5_cleanup._transform(missing,'indexed'),(missing,[]))

    def test_a5_duplicate_names_use_next_matching_size_and_exact_label(self):
        source='.size f,0\n.type f,@function\nf :\n rts\n.size f,.-f\n'
        _,reports=a5_cleanup._transform(source,'duplicate')
        self.assertEqual(reports[0]['reason'],'missing-entry-label')
        source='.type f,@function\nf:\n rts\n.size other,0\n.size f,.-f\n'
        _,reports=a5_cleanup._transform(source,'duplicate')
        self.assertEqual(reports[0]['reason'],'not-first-standalone-save')

    def test_node_views_are_immutable_and_site_ownership_is_part_of_key(self):
        text='.type f,@function\nf:\nsite:\n lea (0:w,%a5),%a0\n.reloc .-2,R_68K_16,target\n rts\n.size f,.-f\n'
        record={'sites':[{'label':'site'}]}
        with render_cache.scope():
            first=post_cleanup.nodes(record,text)
            self.assertIs(first,post_cleanup.nodes(record,text))
            self.assertEqual(first[0]['owner'],'site')
            with self.assertRaises(TypeError):first[0]['owner']='changed'
            with self.assertRaises(TypeError):first[0]['args'][0]='changed'
            self.assertIsNone(post_cleanup.nodes({'sites':[]},text)[0]['owner'])
            rewritten=text.replace('site:','new:')
            self.assertIsNone(post_cleanup.nodes(record,rewritten)[0]['owner'])
            self.assertLessEqual(post_cleanup._nodes.cache_info().currsize,2)
        self.assertEqual(post_cleanup._nodes.cache_info().currsize,0)

    def test_no_material_fast_path_still_runs_tst_proofs(self):
        label='__bw_call_test_0'
        record={'object':'no-material','sites':[{'label':label,'kind':'call'}]}
        text='.type f,@function\nf:\n'+post_cleanup.TST_MARK+label+'\n tst.l (%sp)\n moveq #0,%d0\n rts\n.size f,.-f\n'
        output=post_cleanup.transform(record,text,set())
        self.assertNotIn('tst.l',output)
        self.assertEqual(post_cleanup.REPORTS['no-material'][0]['kind'],'TST')

    def test_line_offset_snapshot_and_prefix_count_semantics(self):
        text='\tmove.l (%a0),%d0\n\trts\n'
        facts=assembly_analysis.analyze(text)
        self.assertEqual(facts.line_offsets,(0,len(text.splitlines()[0])+1))
        self.assertIs(facts.line_offsets,facts.line_offsets)
        for end in [-1,0,2,len(text),len(text)+10]:
            self.assertEqual(text[:end].count('\n'),text.count('\n',0,end))

if __name__=='__main__':unittest.main()
