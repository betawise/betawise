"""Shared facts are immutable snapshots; instruction effects retain width rules."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tools'))
from assembly_analysis import analyze, register_dead

class SharedAnalysis(unittest.TestCase):
    def test_snapshot(self):
        text = '.type f,@function\nf:\n\tnop\n\tmove.l #0,%d0\n\trts\n.size f,.-f\n'
        self.assertIs(analyze(text), analyze(text))
        self.assertIsNot(analyze(text), analyze(text.replace('move.l','move.w')))
        self.assertTrue(register_dead(text, [], 2, '%d0')[0])
        self.assertFalse(register_dead(text.replace('move.l','move.w'), [], 2, '%d0')[0])

    def test_effects_and_inline(self):
        facts = analyze('#APP\n nop\n#NO_APP\n nop\n')
        self.assertEqual(facts.inline, {0, 1, 2})
        self.assertEqual(facts.register_effect('move.w #0,%d0','%d0'), 'read')
        self.assertEqual(facts.register_effect('move.l #0,%d0','%d0'), 'kill')
        self.assertEqual(facts.flag_effect('move.l #0,%a0'), 'preserve')
        self.assertEqual(facts.flag_effect('move.l #0,%d0'), 'write')
        import instruction_facts
        operands=instruction_facts.operands('(%sp),%d0')
        operands.append('changed')
        self.assertEqual(instruction_facts.operands('(%sp),%d0'),['(%sp)','%d0'])

class ContextReuse(unittest.TestCase):
    def test_scope_and_labels_rebuilt_after_edits(self):
        import assembly_analysis as facts
        text='.type f,@function\nf:\n move.l %d0,%d1\n rts\n.size f,.-f\n'
        before=facts.context(text)
        self.assertEqual(before[2],{2:(2,4),3:(2,4)})
        changed=text.replace(' move.l %d0,%d1','next:\n move.l %d0,%d1')
        after=facts.context(changed)
        self.assertEqual(after[3]['next'],2)
        self.assertEqual(after[2],{2:(2,5),3:(2,5),4:(2,5)})
        opaque=changed.replace(' rts',' .cfi_startproc\n rts')
        self.assertEqual(facts.context(opaque)[2],{})
        self.assertEqual(facts.context(text),before)

if __name__ == '__main__': unittest.main()
