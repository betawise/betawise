"""Check the executable harness's normalization and observation contracts."""
from copy import deepcopy
import struct
import unittest

import executable as execution


class Harness(unittest.TestCase):
    def test_canonicalization_preserves_operands_strings_and_line_numbers(self):
        source = ('        .type   f, @function\nf:\n'
                  '        move.l  g@GOT(%a5),%d0   \n'
                  '        .ascii  "keep   spaces | 12 [text]" \n')
        expected = ('\t.type f, @function\nf:\n'
                    '\tmove.l g@GOT(%a5),%d0\n'
                    '\t.ascii "keep   spaces | 12 [text]"\n')
        self.assertEqual(execution.canonical(source), expected)
        self.assertEqual(len(source.splitlines()), len(expected.splitlines()))

    def snapshot(self):
        case = dict(name='probe', args=[4], value=execution.GLOBAL + 4,
                    wide=False, event=0, event_args=[])
        rows = []
        # Explicit snapshot layout, independent of expected_row().
        saved = [execution.BASE if name == 'a5' else value
                 for name, value in zip(execution.SAVED, execution.SENTINELS)]
        for ccr in range(32):
            rows.append([0, ccr, execution.GLOBAL + 4, 0, ccr, execution.STACK-4,
                         *saved, 0, 0, 0, 0, 0, 0, 0, execution.GLOBAL,
                         *map(execution.word, execution.ARRAY),
                         0x31415926, 0x27182818, 4, 0, 0, 0, 0])
        return [case], rows

    def pack(self, rows):
        return b''.join(struct.pack('>' + 'I'*len(row), *row) for row in rows)

    def test_independent_observations_detect_corruption(self):
        cases, rows = self.snapshot()
        data = self.pack(rows)
        execution.validate(data, cases, {})
        for field in ['d0', 'sp', 'd2', 'a5', 'helper_count', 'helper_arg0',
                      'global', 'array0', 'low_guard', 'high_guard']:
            with self.subTest(field=field):
                bad = deepcopy(rows)
                bad[0][execution.FIELDS.index(field)] ^= 1
                with self.assertRaises(AssertionError):
                    execution.validate(self.pack(bad), cases, {})
        with self.assertRaisesRegex(AssertionError, 'incomplete output'):
            execution.validate(data[:-4], cases, {})

    def test_ccr_and_reused_argument_slots_are_compared_differentially(self):
        cases, rows = self.snapshot()
        reference = self.pack(rows)
        for field in ['output_ccr', 'caller_arg0']:
            with self.subTest(field=field):
                bad = deepcopy(rows)
                bad[0][execution.FIELDS.index(field)] ^= 1
                changed = self.pack(bad)
                # C has no return-CCR contract and may reuse incoming slots.
                execution.validate(changed, cases, {})
                with self.assertRaisesRegex(AssertionError, field):
                    execution.compare(reference, changed, cases)
        execution.compare(reference, reference, cases)

    def test_all_captured_functions_have_runtime_cases(self):
        self.assertEqual({case['name'] for case in execution.cases()},
                         {'probe', 'direct', 'indirect', 'tail', 'loop', 'dispatch',
                          'address', 'indexed', 'walk', 'narrow', 'wide', 'partial',
                          'opaque', 'abnormal'})
        self.assertEqual(set(execution.MODES), {'original', 'assembly', 'rtl', 'full'})


if __name__ == '__main__':
    unittest.main()
