"""Independent RTL effect/CFG/liveness specifications, with no compiler/network.

Synthetic functions are deliberately small enough to solve on paper. Expected
sets/edges are literal specifications, not another liveness solver or snapshots.
P denotes ABI-preserved registers (including SP), live at every ordinary exit.
"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import rtl_hints as rtl
from semantic_checks import PRESERVED as P, mask, verify_capture
from run import analyze


def insn(uid, pattern, kind='insn', extras='(nil)'):
    return f'({kind} {uid} 0 0 {pattern} "semantic.c":1 0 {extras})'


def label(uid):
    return f'(code_label {uid} 0 0 0 0 (nil))'


def function(*nodes, exits='0 [%d0] 15 [%sp]'):
    return ';; exit block uses ' + exits + '\n' + '\n'.join(nodes) + '\n'


def branch(condition, target):
    return f'(set (pc) (if_then_else {condition} (label_ref {target}) (pc)))'


class Semantics(unittest.TestCase):
    def check_nodes(self, text, expected):
        """Expected row: uid, successor UIDs, uses, defs, live-before, live-after."""
        nodes = rtl.parse_function(text)
        self.assertEqual(list(nodes), [row[0] for row in expected])
        ordered = list(nodes)
        for uid, successors, uses, defs, before, after in expected:
            with self.subTest(uid=uid):
                node = nodes[uid]
                self.assertEqual([ordered[i] for i in node['succ']], successors)
                for field, names in [('uses', uses), ('defs', defs),
                                     ('before', P + ' ' + before),
                                     ('after', P + ' ' + after)]:
                    self.assertEqual(node[field], mask(names), field)
        return nodes

    def test_register_effects(self):
        # These are conservative liveness transfer masks. A partial write must
        # retain the old destination in uses so its untouched bits stay live.
        cases = [
            ('(set (reg:SI 0) (reg:SI 8))', 'a0', 'd0'),
            ('(set (reg:QI 0) (reg:QI 1))', 'd0 d1', 'd0'),
            ('(set (reg:HI 0) (const_int 1))', 'd0', 'd0'),
            ('(set (reg:DI 0) (reg:DI 2))', 'd2 d3', 'd0 d1'),
            ('(set (reg:DF 0) (reg:DF 2))', 'd2 d3', 'd0 d1'),
            ('(set (reg:SI 0) (zero_extend:SI (reg:QI 1)))', 'd1', 'd0'),
            ('(set (reg:SI 0) (sign_extend:SI (reg:HI 1)))', 'd1', 'd0'),
            ('(set (subreg:QI (reg:SI 0) 0) (reg:QI 1))', 'd0 d1', 'd0'),
            ('(set (strict_low_part (subreg:HI (reg:SI 0) 0)) (reg:HI 1))', 'd0 d1', 'd0'),
            ('(set (zero_extract:SI (reg:SI 0) (const_int 8) (const_int 0)) (reg:SI 8))', 'd0 a0', 'd0'),
            ('(set (sign_extract:SI (reg:SI 0) (const_int 8) (const_int 0)) (reg:SI 1))', 'd0 d1', 'd0'),
            ('(set (mem:SI (reg:SI 8)) (reg:SI 0))', 'a0 d0', ''),
            ('(set (reg:SI 0) (mem:SI (plus:SI (reg:SI 8) (reg:SI 1))))', 'a0 d1', 'd0'),
            # Auto-update addresses are intentionally over-approximated as uses,
            # not kills. Their incoming value is always needed to access memory.
            ('(set (reg:SI 0) (mem:SI (post_inc:SI (reg:SI 8))))', 'a0', 'd0'),
            ('(set (mem:SI (pre_dec:SI (reg:SI 15))) (reg:SI 0))', 'a7 d0', ''),
            ('(clobber (mem:SI (reg:SI 8)))', 'a0', ''),
            ('(clobber (reg:DI 0))', '', 'd0 d1'),
            ('(use (reg:SI 8))', 'a0', ''),
            ('(set (cc0) (compare (reg:SI 0) (reg:SI 1)))', 'd0 d1', 'cc'),
            ('(parallel [(set (reg:SI 0) (reg:SI 1)) (clobber (reg:SI 8))])', 'd1', 'd0 a0'),
            ('(set (reg:SI 0) (reg:SI 24 %argptr))', 'a7', 'd0'),
        ]
        for text, uses, defs in cases:
            with self.subTest(text=text):
                self.assertEqual(rtl.effects(rtl.tree(text)), (mask(uses), mask(defs)))

    def test_diamond_join(self):
        self.check_nodes(function(
            insn(10, '(set (reg:SI 0) (reg:SI 1))'),
            insn(20, branch('(ne (reg:SI 0) (const_int 0))', 50), 'jump_insn'),
            insn(30, '(set (reg:SI 8) (reg:SI 9))'),
            insn(40, '(set (pc) (label_ref 60))', 'jump_insn'),
            label(50), insn(55, '(set (reg:SI 8) (reg:SI 0))'),
            label(60), insn(70, '(set (reg:SI 0) (mem:SI (reg:SI 8)))'),
            insn(80, '(return)', 'jump_insn')),
            [(10, [20], 'd1', 'd0', 'd1 a1', 'd0 a1'),
             (20, [50, 30], 'd0', '', 'd0 a1', 'd0 a1'),
             (30, [40], 'a1', 'a0', 'a1', 'a0'),
             (40, [60], '', '', 'a0', 'a0'),
             (50, [55], '', '', 'd0', 'd0'),
             (55, [60], 'd0', 'a0', 'd0', 'a0'),
             (60, [70], '', '', 'a0', 'a0'),
             (70, [80], 'a0', 'd0', 'a0', 'd0'),
             (80, [], '', '', 'd0', 'd0')])

    def test_loop_fixed_point(self):
        self.check_nodes(function(
            insn(10, '(set (reg:SI 0) (const_int 0))'), label(20),
            insn(30, '(set (reg:SI 0) (plus:SI (reg:SI 0) (reg:SI 1)))'),
            insn(40, branch('(lt (reg:SI 0) (reg:SI 2))', 20), 'jump_insn'),
            insn(50, '(return)', 'jump_insn')),
            [(10, [20], '', 'd0', 'd1', 'd0 d1'),
             (20, [30], '', '', 'd0 d1', 'd0 d1'),
             (30, [40], 'd0 d1', 'd0', 'd0 d1', 'd0 d1'),
             (40, [20, 50], 'd0 d2', '', 'd0 d1', 'd0 d1'),
             (50, [], '', '', 'd0', 'd0')])

    def test_partial_write_and_dead_note_do_not_erase_liveness(self):
        nodes = self.check_nodes(function(
            insn(10, '(set (reg:SI 0) (reg:SI 1))',
                 extras='(expr_list:REG_DEAD (reg:SI 1) (nil))'),
            insn(20, '(set (reg:QI 0) (const_int 1))'),
            insn(30, '(set (reg:SI 0) (plus:SI (reg:SI 0) (reg:SI 1)))'),
            insn(40, '(return)', 'jump_insn')),
            [(10, [20], 'd1', 'd0', 'd1', 'd0 d1'),
             (20, [30], 'd0', 'd0', 'd0 d1', 'd0 d1'),
             (30, [40], 'd0 d1', 'd0', 'd0 d1', 'd0'),
             (40, [], '', '', 'd0', 'd0')])
        self.assertEqual(nodes[10]['dead'], mask('d1'))

    def test_call_usage_and_explicit_clobber(self):
        nodes = self.check_nodes(function(
            insn(10, '(set (reg:SI 0) (call (mem:QI (symbol_ref:SI "callee")) (const_int 0)))',
                 'call_insn', '(nil) (expr_list (use (reg:SI 8)) '
                 '(expr_list (clobber (reg:SI 1)) (nil)))'),
            insn(20, '(set (reg:SI 0) (plus:SI (reg:SI 0) (reg:SI 9)))'),
            insn(30, '(return)', 'jump_insn')),
            [(10, [20], 'a0', 'd0 d1', 'a0 a1', 'd0 a1'),
             (20, [30], 'd0 a1', 'd0', 'd0 a1', 'd0'),
             (30, [], '', '', 'd0', 'd0')])
        self.assertEqual(nodes[10]['call_usage'], mask('a0'))

    def test_tail_call_and_returns_terminate(self):
        for pattern, kind, uses in [
            ('(call (mem:QI (reg:SI 8)) (const_int 0))', 'call_insn/j', 'a0'),
            ('(return)', 'jump_insn', ''),
            ('(simple_return)', 'jump_insn', ''),
        ]:
            with self.subTest(pattern=pattern):
                self.check_nodes(function(insn(10, pattern, kind),
                    insn(20, '(use (reg:SI 9))'), insn(30, '(return)', 'jump_insn')),
                    [(10, [], uses, '', 'd0 ' + uses, 'd0'),
                     (20, [30], 'a1', '', 'd0 a1', 'd0'),
                     (30, [], '', '', 'd0', 'd0')])

    def test_wide_exit_and_barrier(self):
        self.check_nodes(function(insn(10, '(return)', 'jump_insn'),
                                  '(barrier 20 10 0)', exits='0 [%d0] 1 [%d1]'),
                         [(10, [], '', '', 'd0 d1', 'd0 d1'),
                          (20, [], '', '', 'd0 d1', 'd0 d1')])

    def test_condition_code_liveness(self):
        self.check_nodes(function(
            insn(10, '(set (cc0) (compare (reg:SI 0) (reg:SI 1)))'),
            insn(20, branch('(ne (cc0) (const_int 0))', 40), 'jump_insn'),
            insn(30, '(set (reg:SI 0) (const_int 1))'),
            insn(35, '(set (pc) (label_ref 50))', 'jump_insn'),
            label(40), insn(45, '(set (reg:SI 0) (const_int 2))'),
            label(50), insn(60, '(return)', 'jump_insn')),
            [(10, [20], 'd0 d1', 'cc', 'd0 d1', 'cc'),
             (20, [40, 30], 'cc', '', 'cc', ''),
             (30, [35], '', 'd0', '', 'd0'),
             (35, [50], '', '', 'd0', 'd0'),
             (40, [45], '', '', '', ''),
             (45, [50], '', 'd0', '', 'd0'),
             (50, [60], '', '', 'd0', 'd0'),
             (60, [], '', '', 'd0', 'd0')])

    def test_unsupported_functions_have_no_hints(self):
        cases = [
            ('computed-control-flow', insn(10, '(set (pc) (reg:SI 8))', 'jump_insn')),
            ('missing-label', insn(10, '(set (pc) (label_ref 999))', 'jump_insn')),
            ('unknown-jump', insn(10, '(unspec [(reg:SI 8)] 99)', 'jump_insn')),
            ('unresolved-pseudo', insn(10, '(use (reg:SI 25))')),
            ('register-mode:BLK', insn(10, '(use (reg:BLK 0))')),
            ('abnormal-or-asm-function', insn(10, '(asm_operands "nop")')),
            ('abnormal-or-asm-function', insn(10, '(asm_input "nop")')),
            ('abnormal-or-asm-function', insn(10, '(call (mem:QI (symbol_ref "setjmp")) (const_int 0))', 'call_insn')),
            ('abnormal-or-asm-function', insn(10, '(eh_return)')),
            ('abnormal-or-asm-function', insn(10, '(nonlocal_goto)')),
            ('abnormal-or-asm-function', insn(10, '(use (reg:SI 0))', extras='(expr_list:REG_SETJMP (const_int 0) (nil))')),
            ('abnormal-or-asm-function', insn(10, '(call (mem:QI (symbol_ref "nlr_push")) (const_int 0))', 'call_insn')),
            ('exception-region', insn(10, '(use (reg:SI 0))', extras='(expr_list:REG_EH_REGION (const_int 1) (nil))')),
            ('incomplete-RTL', '(insn 10 0 0 (set (reg:SI 0)'),
        ]
        for reason, bad in cases:
            with self.subTest(reason=reason, bad=bad):
                body = function(bad)
                with self.assertRaisesRegex(rtl.Unsupported, '^' + reason + '$'):
                    rtl.parse_function(body)
                # Rejection is per function; a valid neighbor must survive.
                dump = ';; Function bad (bad)\n' + body + '\n;; Function good (good)\n' + function(insn(1, '(return)', 'jump_insn'))
                hints, stats = rtl.analyze(dump, '\tnop\n\trts\n', {0: ('bad', 10), 1: ('good', 1)})
                self.assertEqual(stats['rejected'], {'bad': reason})
                self.assertEqual(set(hints), {1})
        with self.assertRaisesRegex(rtl.Unsupported, '^missing-exit-summary$'):
            rtl.parse_function(insn(10, '(return)', 'jump_insn'))

    def test_linux_pointer_return_contract(self):
        dump = ';; Function address (address)\n' + function(
            insn(1, '(set (mem:SI (pre_dec:SI (reg:SI 15))) (reg:SI 13))'),
            insn(2, '(set (reg:SI 8) (mem:SI (reg:SI 13)))'),
            insn(3, '(set (reg:SI 0) (reg:SI 8))'),
            insn(4, '(set (reg:SI 13) (mem:SI (post_inc:SI (reg:SI 15))))'),
            insn(5, '(return)', 'jump_insn'), exits='0 [%d0] 8 [%a0] 15 [%sp]')
        assembly = ('\t.type address,@function\naddress:\n'
                    '\tmove.l %a5,-(%sp) | 1 [pattern]\n'
                    '\tmove.l global@GOT(%a5),%a0 | 2 [pattern]\n'
                    '\tmove.l %a0,%d0 | 3 [pattern]\n'
                    '\tmove.l (%sp)+,%a5 | 4 [pattern]\n'
                    '\trts | 5 [pattern]\n'
                    '\t.size address,.-address\n')
        actual = analyze(rtl, dump, assembly)
        self.assertTrue(verify_capture(rtl, dump, actual))
        # An ABI result cannot become a scratch register at the copy/return.
        site = next(i for i, hint in actual['hints'].items() if hint['uid'] == 3)
        bad = deepcopy(actual)
        bad['hints'][site]['free'].append(8)
        with self.assertRaises(AssertionError):
            verify_capture(rtl, dump, bad)

    def test_capture_checks_detect_injected_bad_facts(self):
        root = Path(__file__).resolve().parent / 'captures' / 'production' / '13.1'
        directory = root / 'memory'
        dump = (directory / 'final.rtl').read_text()
        actual = analyze(rtl, dump, (directory / 'original.s').read_text())
        self.assertTrue(verify_capture(rtl, dump, actual))
        site = next(i for i, hint in actual['hints'].items()
                    if hint['function'] == 'address' and hint['uses'] == mask('a5'))
        for field, wrong in [('uses', 0), ('defs', mask('a0')),
                             ('after', 0), ('free', [0, 1, 8, 9])]:
            with self.subTest(field=field):
                bad = deepcopy(actual)
                bad['hints'][site][field] = wrong
                with self.assertRaises(AssertionError):
                    verify_capture(rtl, dump, bad)
        directory = root / 'smoke'
        dump = (directory / 'final.rtl').read_text()
        actual = analyze(rtl, dump, (directory / 'original.s').read_text())
        self.assertTrue(verify_capture(rtl, dump, actual))
        body = dump.split(';; Function probe ', 1)[1].split('\n', 1)[1]
        nodes = rtl.parse_function(body)
        uid = next(uid for uid, node in nodes.items() if '(if_then_else' in node['raw'])
        for field, wrong in [('succ', []), ('uses', 0), ('before', 0), ('after', 0)]:
            with self.subTest(field=field):
                bad = deepcopy(nodes)
                bad[uid][field] = wrong
                with patch.object(rtl, 'parse_function', return_value=bad):
                    with self.assertRaises(AssertionError):
                        verify_capture(rtl, dump, actual)

    def test_mapping_ambiguity_and_late_mismatch(self):
        body = function(insn(10, '(set (reg:SI 0) (reg:SI 1))'),
                        insn(20, '(return)', 'jump_insn'))
        dump = ';; Function good (good)\n' + body
        hints, stats = rtl.analyze(dump, '\tmove.l %d1,%d0\n\tnop\n\trts\n',
                                  {0: ('good', 10), 1: ('good', 10), 2: ('good', 20)})
        self.assertEqual(set(hints), {0,1,2})
        self.assertEqual(hints[0]['before'], mask(P+' d1'))
        self.assertEqual(hints[0]['after'], mask(P+' d0'))
        self.assertEqual(hints[1]['before'], mask(P+' d0'))
        self.assertEqual(hints[1]['after'], mask(P+' d0'))
        self.assertEqual(hints[0]['group_size'], 2)
        # An unreviewed physical effect still cannot authorize group hints.
        opaque, _ = rtl.analyze(dump, '\tmove.l %d1,%d0\n\tbset #0,%d0\n\trts\n',
                                {0:('good',10),1:('good',10),2:('good',20)})
        self.assertEqual(set(opaque),{2})
        self.assertEqual(stats['rejected'], {})
        for line, reason in [('\tmove.l %a0,%d0', 'unaccounted-assembly-register'),
                             ('\trte', 'non-C-return')]:
            with self.subTest(line=line):
                hints, stats = rtl.analyze(dump, '\tmove.l %d1,%d0\n' + line + '\n',
                                          {0: ('good', 10), 1: ('good', 20)})
                self.assertEqual(hints, {})  # revoke earlier good facts, too
                self.assertEqual(stats['rejected'], {'good': reason})


if __name__ == '__main__':
    unittest.main()
