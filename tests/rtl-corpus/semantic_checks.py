"""Hand-specified expectations; never generated from reader output or baselines."""
import re

# GCC m68k hard-register numbers. Keep this oracle independent of rtl_hints.
REGISTERS = {**{f'd{i}': i for i in range(8)},
             **{f'a{i}': i + 8 for i in range(8)}, 'cc': 32}
PRESERVED = 'd2 d3 d4 d5 d6 d7 a2 a3 a4 a5 a6 a7'
FUNCTIONS = {
    'calls': {'direct', 'indirect', 'tail'},
    'control': {'loop', 'dispatch'},
    'memory': {'address', 'indexed', 'walk'},
    'opaque': {'opaque', 'abnormal'},
    'smoke': {'probe'},
    'values': {'narrow', 'wide', 'partial'},
}


def mask(names):
    return sum(1 << REGISTERS[name] for name in set(names.split()))


def verify_capture(module, dump, actual, probe_name=None):
    """Check architectural facts on selected real compiler instructions.

    The ELF address probe loads &global into D0; Linux returns it in A0/D0.
    A5 is restored from the private stack afterward, so incoming A5 is dead
    after the GOT load. Expectations below were written from those sequences,
    not copied from analysis.json.
    """
    checked = []
    if probe_name is not None:
        names = re.findall(r'^;; Function ([^ (]+) ', dump, flags=re.M)
        assert len(names) == len(set(names))
        assert set(names) == FUNCTIONS[probe_name], ('missing/extra functions', names)
        checked.append('functions: exact source-defined function set')
    if ';; Function address ' in dump:
        lines = actual['clean'].splitlines()
        sites = [(i, match[1]) for i, line in enumerate(lines)
                 if (match := re.fullmatch(r'\s*move\.l\s+global@GOT\(%a5\),%(d0|a0)', line))
                 and actual['mapping'].get(i, (None,))[0] == 'address']
        assert len(sites) == 1, ('address GOT load missing/ambiguous', sites)
        site, destination = sites[0]
        hint = actual['hints'][site]
        if destination == 'a0':
            # Linux m68k pointer returns use both A0 and D0. The local compiler
            # loads A0, then copies it to D0; neither result may be borrowed.
            assert re.fullmatch(r'\s*move\.l\s+%a0,%d0', lines[site + 1])
            copy = actual['hints'][site + 1]
            for field, value in {
                'uses': mask('a0'), 'defs': mask('d0'), 'free': [1, 9],
                'before': mask(PRESERVED.replace('a5', '') + ' a0'),
                'after': mask(PRESERVED.replace('a5', '') + ' d0 a0'),
            }.items():
                assert copy[field] == value, ('address pointer copy', field, copy[field], value)
            free = [0, 1, 9]
        else:
            free = [1, 8, 9]
        expected = {
            'function': 'address', 'uses': mask('a5'), 'defs': mask(destination),
            'before': mask(PRESERVED),
            'after': mask(PRESERVED.replace('a5', '') + ' ' + destination),
            'call_usage': 0, 'call': False, 'free': free,
            'cc_live_out': False,
        }
        for field, value in expected.items():
            assert hint[field] == value, ('address', field, hint[field], value)
        checked.append('address: GOT effects, live result, restored A5, free scratch')
    if ';; Function probe ' in dump:
        # The source compares x in D0 against 3 in D1. Only D0 is needed
        # afterward; the global path still needs incoming A5. The conditional
        # expands to CMP+JLE. The physical group must retain both CFG edges
        # and expose only the separately verified per-instruction GP facts.
        body = re.split(r'^;; Function probe [^\n]*\n', dump, flags=re.M)[1]
        nodes = module.parse_function(body)
        uids = list(nodes)
        input_uids = [int(uid) for uid in re.findall(
            r'^\((?:insn|jump_insn|call_insn|code_label|barrier)(?:/\w+)* (\d+)\b',
            body, flags=re.M)]
        assert uids == input_uids, ('lost or reordered function nodes', uids, input_uids)
        branches = [n for n in nodes.values() if '(if_then_else' in n['raw']]
        assert len(branches) == 1, ('probe conditional missing/ambiguous', branches)
        node = branches[0]
        targets = re.findall(r'\(label_ref(?::SI)? (\d+)\)', node['raw'])
        assert len(targets) == 1
        expected_successors = [int(targets[0]), uids[uids.index(node['uid']) + 1]]
        assert [uids[i] for i in node['succ']] == expected_successors
        for field, value in {
            'uses': mask('d0 d1'), 'defs': 0,
            'before': mask(PRESERVED + ' d0 d1'),
            'after': mask(PRESERVED + ' d0'),
        }.items():
            assert node[field] == value, ('probe branch', field, node[field], value)
        mapped = [line for line, pair in actual['mapping'].items()
                  if pair == ('probe', node['uid'])]
        assert len(mapped) == 2, ('CMP+JLE expansion lost', mapped)
        first, last = [actual['hints'][line] for line in sorted(mapped)]
        for facts, before, uses, flags in [
            (first, PRESERVED + ' d0 d1', 'd0 d1', 'write'),
            (last, PRESERVED + ' d0', '', 'read'),
        ]:
            assert facts['group_size'] == 2 and facts['uid'] == node['uid']
            assert facts['before'] == mask(before)
            assert facts['after'] == mask(PRESERVED + ' d0')
            assert facts['uses'] == mask(uses) and facts['defs'] == 0
            assert facts['free'] == [8, 9] and facts['group_flags'] == flags
        returns = [n for n in nodes.values() if '(return)' in n['raw']]
        assert returns
        for node in returns:
            assert node['succ'] == []
            assert node['before'] == node['after'] == mask(PRESERVED + ' d0')
        checked.append('probe: branch edges/liveness, return exits, verified CMP+JLE group')
    if ';; Function opaque ' in dump:
        assert actual['stats']['rejected'] == {
            'opaque': 'abnormal-or-asm-function',
            'abnormal': 'abnormal-or-asm-function',
        }
        assert not actual['hints']
        checked.append('opaque/abnormal: exact rejection and no hints')
    return checked
