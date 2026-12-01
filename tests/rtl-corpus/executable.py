#!/usr/bin/env python3
"""Execute saved Godbolt m68k assembly through the real adapter, offline.

This is a test-only consumer of RTL facts. It never calls compiler_driver or
changes its GCC qualification gate. Every optimized image uses compile_record.
"""
import argparse
from copy import deepcopy
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / 'tools'))
import relative_calls as adapter
import asm_liveness
import rtl_hints
from run import VERSIONS, PROFILES, DUMP_FLAGS, analyze, request
from semantic_checks import verify_capture

BASE = 0x80000000
STACK = 0x80006000
INPUTS = 0x80001100
ARRAY = [-7, 0, 13, 1024, -5, 99]
GLOBAL = 0x12345678
SENTINELS = [0x22334400 + i * 0x101 for i in range(11)]
SAVED = ['d2', 'd3', 'd4', 'd5', 'd6', 'd7', 'a2', 'a3', 'a4', 'a5', 'a6']
TEXT_TARGETS = {'callee', 'callback', 'a', 'b', 'c', 'd', 'e', 'setjmp'}
MODES = ['original', 'assembly', 'rtl', 'full']
EXPECTED_PATH = ROOT / 'expected.json'
# One record: case, input CCR, D0, D1 (wide only), output CCR, SP,
# eleven callee-preserved registers, helper count/id/five args, global,
# six array words, two stack guards, five incoming argument slots.
FIELDS = ['case', 'input_ccr', 'd0', 'wide_d1', 'output_ccr', 'sp',
          *SAVED, 'helper_count', 'helper_id',
          *[f'helper_arg{i}' for i in range(5)], 'global',
          *[f'array{i}' for i in range(6)], 'low_guard', 'high_guard',
          *[f'caller_arg{i}' for i in range(5)]]
WORDS = len(FIELDS)


def word(value):
    return value & 0xffffffff


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + '\n')


def canonical(assembly):
    """Normalize whitespace only, preserving line positions for RTL UIDs.

    CE expands tabs for presentation. The real record matcher consumes GCC's
    tab/mnemonic/space/operand convention. No instructions or operands change.
    """
    lines = []
    for line in assembly.splitlines():
        match = re.fullmatch(r'\s+([.A-Za-z][\w.]*)(?:\s+(.*?))?\s*', line)
        if match:
            line = '\t' + match[1] + (' ' + match[2].strip() if match[2] else '')
        lines.append(line)
    return '\n'.join(lines) + '\n'


def cases():
    result = []

    def add(name, args, value, *, wide=False, event=0, event_args=()):
        result.append(dict(name=name, args=list(args), value=value, wide=wide,
                           event=event, event_args=list(event_args)))

    for x in [-100, -1, 0, 1, 3, 4, 17, 123]:
        add('probe', [x], GLOBAL + x if x > 3 else x - 1)
        add('direct', [x], 2*x + 54, event=1, event_args=[x, 2, 3, 4, 5])
        add('tail', [x], x + 54, event=1, event_args=[x, 2, 3, 4, 5])
        add('indirect', ['callback', x], 4*x + 7, event=7, event_args=[x])
        add('opaque', [x], x)
    add('address', [], 'global')
    for i, value in enumerate(ARRAY):
        add('indexed', ['inputs', i], value + GLOBAL)
    for n in range(len(ARRAY) + 1):
        add('walk', ['inputs', n], sum(ARRAY[:n]))
    for x in [-3, 0, 1, 2, 3, 7, 31, 63]:
        add('loop', [x], sum(i ^ x for i in range(max(0, x))))
    for n in [0, 1, 2, 3, 4, 5, 99, 0xffffffff]:
        for x in [-17, 0, 31]:
            event = n + 2 if n < 4 else 6
            add('dispatch', [n, x], x + 11*(event-1), event=event, event_args=[x])
    for a in [0, 1, 127, 128, 255]:
        for b in [-32768, -1, 0, 32767]:
            add('narrow', [a, b], a + b)
    for x in [0, 0xffffffff, 0x12345678, 0x80000000]:
        for y in [0, 1, 127, 255]:
            add('partial', [x, y], (x & ~255) | y)
    for a, b in [(0, 0), (1, -1), (0xffffffff, 1),
                 (0x7fffffffffffffff, -1), (-0x8000000000000000, 1),
                 (0x123456789, 0x7ffffff), (-0x123456789, 0x77777777)]:
        add('wide', [word(a >> 32), word(a), word(b >> 32), word(b)], a+b, wide=True)
    add('abnormal', ['inputs'], -17, event=8, event_args=['inputs'])
    return result


def literal(value):
    return value if isinstance(value, str) else str(word(value))


def driver(testcases):
    lines = ['.section .driver,"ax",@progbits', '.globl _start', '_start:',
             f' lea {STACK},%sp', ' move.l #reports,cursor']
    for index, case in enumerate(testcases):
        lines += [' clr.w input_ccr', f'case_{index}:',
                  ' clr.l event_count', ' clr.l event_id']
        lines += [f' clr.l event_args+{i*4}' for i in range(5)]
        # Caller arguments are right-justified 32-bit slots; 64-bit words are
        # high then low in memory. Push in reverse order for the m68k C ABI.
        lines += [f' move.l #{literal(arg)},-(%sp)' for arg in reversed(case['args'])]
        for register, value in zip(SAVED, SENTINELS):
            if register == 'a5':
                value = BASE
            lines.append(f' move.l #{value},%{register}')
        lines += [' move.l #0x13579bdf,%d0', ' move.l #0x2468ace0,%d1',
                  ' move.l #0x10203040,%a0', ' move.l #0x50607080,%a1',
                  ' move.w input_ccr,%ccr', f' jsr {case["name"]}',
                  ' move.w %sr,output_ccr',
                  ' movem.l %d0-%d7/%a0-%a7,registers', ' move.l cursor,%a0',
                  f' move.l #{index},(%a0)+',
                  ' moveq #0,%d0', ' move.w input_ccr,%d0', ' move.l %d0,(%a0)+',
                  ' move.l registers,(%a0)+']
        lines += [' move.l registers+4,(%a0)+' if case['wide'] else ' clr.l (%a0)+']
        lines += [' moveq #0,%d0', ' move.w output_ccr,%d0', ' and.l #31,%d0',
                  ' move.l %d0,(%a0)+', ' move.l registers+60,(%a0)+']
        for i in [2, 3, 4, 5, 6, 7, 10, 11, 12, 13, 14]:
            lines.append(f' move.l registers+{i*4},(%a0)+')
        lines += [' move.l event_count,(%a0)+', ' move.l event_id,(%a0)+']
        lines += [f' move.l event_args+{i*4},(%a0)+' for i in range(5)]
        lines += [' move.l global,(%a0)+']
        lines += [f' move.l inputs+{i*4},(%a0)+' for i in range(len(ARRAY))]
        lines += [' move.l low_guard,(%a0)+', ' move.l high_guard,(%a0)+']
        lines += [f' move.l {i*4}(%sp),(%a0)+' if i < len(case['args'])
                  else ' clr.l (%a0)+' for i in range(5)]
        lines += [' move.l %a0,cursor']
        if case['args']:
            lines.append(f' lea {4*len(case["args"])}(%sp),%sp')
        lines += [' addq.w #1,input_ccr', ' cmp.w #32,input_ccr', f' bne case_{index}']
    size = len(testcases) * 32 * WORDS * 4
    lines += [' moveq #4,%d0', ' moveq #1,%d1', ' move.l #reports,%d2',
              f' move.l #{size},%d3', ' trap #0', ' moveq #1,%d0',
              ' moveq #0,%d1', ' trap #0', '.section .helpers,"ax",@progbits']
    for name, event in [('callee', 1), ('a', 2), ('b', 3), ('c', 4),
                        ('d', 5), ('e', 6), ('callback', 7), ('setjmp', 8)]:
        lines += [f'.globl {name}', f'{name}:', ' addq.l #1,event_count',
                  f' move.l #{event},event_id']
        for i in range(5 if name == 'callee' else 1):
            lines += [f' move.l {4+i*4}(%sp),%d0', f' move.l %d0,event_args+{i*4}']
        if name == 'callee':
            lines += [' move.l 4(%sp),%d0']
            for i in range(1, 5):
                lines += [f' move.l {4+i*4}(%sp),%d1', f' muls.w #{i+1},%d1', ' add.l %d1,%d0']
        elif name == 'callback':
            lines += [' move.l 4(%sp),%d0', ' move.l %d0,%d1',
                      ' add.l %d1,%d0', ' add.l %d1,%d0', ' addq.l #7,%d0']
        elif name == 'setjmp':
            lines += [' moveq #-17,%d0']
        else:
            lines += [' move.l 4(%sp),%d0', f' add.l #{11*(event-1)},%d0']
        lines += [' rts']
    lines += ['.section .fixture,"a",@progbits', '.globl global',
              f'global: .long {GLOBAL}', '.section .inputs,"aw",@progbits',
              '.globl inputs', 'inputs: .long ' + ','.join(map(str, ARRAY)),
              '.section .state,"aw",@nobits', 'cursor: .space 4',
              'input_ccr: .space 2', 'output_ccr: .space 2',
              'registers: .space 64', 'event_count: .space 4',
              'event_id: .space 4', 'event_args: .space 20',
              '.section .stack,"aw",@progbits', 'low_guard: .long 0x31415926',
              '.space 4096', 'high_guard: .long 0x27182818',
              '.section .reports,"aw",@nobits', f'reports: .space {size}',
              '.section .note.GNU-stack,"",@progbits']
    return '\n'.join(lines) + '\n'


def linker_script(pc):
    return ('ENTRY(_start)\nSECTIONS {\n'
            ' .text 0x10000 : { *(.helpers) *(.text .text.*) '
            + ('. = 0x6000; *(.fixture) ' if pc else '') + '}\n'
            ' .driver 0x40000 : { *(.driver) }\n'
            ' .got 0x80000000 : { *(.got*) }\n'
            ' .data 0x80001000 : { ' + ('' if pc else '*(.fixture)') + ' }\n'
            ' .inputs 0x80001100 : { *(.inputs) }\n'
            ' .bss 0x80002000 (NOLOAD) : { *(.state) }\n'
            ' .stack 0x80004ffc : { *(.stack) }\n'
            ' .reports 0x81000000 (NOLOAD) : { *(.reports) }\n}\n')


def execute(command, log, *, timeout=30):
    command = list(map(str, command))
    try:
        result = subprocess.run(command, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        write_json(str(log) + '.command.json', dict(command=command, timed_out=True, timeout=timeout))
        Path(str(log) + '.stdout').write_bytes(error.stdout or b'')
        Path(str(log) + '.stderr').write_bytes(error.stderr or b'')
        raise
    write_json(str(log) + '.command.json', dict(command=command, returncode=result.returncode,
                                               stderr=result.stderr.decode(errors='replace')))
    Path(str(log) + '.stdout').write_bytes(result.stdout)
    Path(str(log) + '.stderr').write_bytes(result.stderr)
    if result.returncode:
        raise RuntimeError(f'{command[0]} failed ({result.returncode}): {result.stderr.decode(errors="replace")}')
    return result.stdout


def expected_row(case, index, ccr, symbols):
    resolve = lambda x: symbols[x] if isinstance(x, str) else word(x)
    value = resolve(case['value']) if not case['wide'] else word(case['value'] >> 32)
    low = word(case['value']) if case['wide'] else 0
    saved = [BASE if reg == 'a5' else value for reg, value in zip(SAVED, SENTINELS)]
    args = list(map(resolve, case['args']))
    event_args = list(map(resolve, case['event_args']))
    # Output CCR is compared differentially (no language-level C guarantee).
    return [index, ccr, value, low, None, STACK-4*len(args), *saved,
            int(bool(case['event'])), case['event'], *(event_args + [0]*(5-len(event_args))),
            GLOBAL, *map(word, ARRAY), 0x31415926, 0x27182818, *([None]*len(args) + [0]*(5-len(args)))]


def validate(data, testcases, symbols):
    if len(data) != len(testcases)*32*WORDS*4:
        raise AssertionError(('incomplete output', len(data), len(testcases)*32*WORDS*4))
    rows = list(struct.iter_unpack('>' + 'I'*WORDS, data))
    for n, row in enumerate(rows):
        index, ccr = divmod(n, 32)
        expected = expected_row(testcases[index], index, ccr, symbols)
        assert len(expected) == WORDS
        for field, (actual, wanted) in enumerate(zip(row, expected)):
            if wanted is not None and actual != wanted:
                raise AssertionError((testcases[index], ccr, FIELDS[field], hex(actual), hex(wanted)))
    return rows


def compare(reference, actual, testcases):
    if actual == reference:
        return
    if len(reference) != len(actual):
        raise AssertionError(('differential output lengths', len(reference), len(actual)))
    for index, (before, after) in enumerate(zip(
            struct.iter_unpack('>I', reference), struct.iter_unpack('>I', actual))):
        if before != after:
            row, field = divmod(index, WORDS)
            case, ccr = divmod(row, 32)
            raise AssertionError(('differential mismatch', testcases[case], ccr,
                                  FIELDS[field], hex(before[0]), hex(after[0])))


def load_capture(profile, version, probe):
    capture = ROOT / 'captures' / profile / version / probe.stem
    response = json.loads(gzip.decompress((capture / 'response.json.gz').read_bytes()))
    assert response['code'] == 0 and not response.get('truncated') and not response.get('timedOut')
    assert response.get('filteredCount', 0) == 0
    assert response['gccDumpOutput']['selectedPass']['filename_suffix'] == 'r.final'
    assert json.loads((capture / 'request.json').read_text()) == request(
        probe.read_text(), PROFILES[profile] + DUMP_FLAGS)
    raw = (capture / 'original.s').read_text()
    dump = (capture / 'final.rtl').read_text()
    assert raw == '\n'.join(line['text'] for line in response['asm']) + '\n'
    assert dump == response['gccDumpOutput']['currentPassOutput']
    assert f' {version}.0' in raw
    original = analyze(rtl_hints, dump, raw)
    expected = json.loads(EXPECTED_PATH.read_text())
    digest = hashlib.sha256(json.dumps(original, sort_keys=True).encode()).hexdigest()
    assert expected[f'{profile}/{version}/{probe.stem}'] == digest
    normalized = canonical(original['clean'])
    hints, stats = rtl_hints.analyze(dump, normalized, original['mapping'])
    assert hints == original['hints'] and stats == original['stats'], 'whitespace changed facts'
    actual = dict(clean=normalized, mapping=original['mapping'], hints=hints, stats=stats)
    verify_capture(rtl_hints, dump, actual, probe.stem)
    provenance = {name: sha(capture / name) for name in
                  ['request.json', 'response.json.gz', 'original.s', 'final.rtl']}
    return normalized, hints, stats, provenance


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--versions', nargs='+', choices=VERSIONS, default=VERSIONS)
    ap.add_argument('--profiles', nargs='+', choices=PROFILES, default=list(PROFILES))
    ap.add_argument('--output', type=Path, default=ROOT / 'execution-build')
    ap.add_argument('--expected', type=Path, default=ROOT/'expected.json')
    args = ap.parse_args()
    global EXPECTED_PATH
    EXPECTED_PATH = args.expected.resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / 'results.json', dict(status='running', profiles=args.profiles, versions=args.versions))
    write_json(ROOT / 'execution-results.json', dict(status='running', profiles=args.profiles, versions=args.versions))
    testcases = cases()
    write_json(out / 'cases.json', testcases)
    write_json(out / 'tools.json', {tool: subprocess.check_output([tool, '--version'], text=True)
                                  for tool in [adapter.CC, adapter.LD, 'qemu-m68k']})
    (out / 'driver.s').write_text(driver(testcases))
    execute([adapter.CC, '-m68000', '-c', out / 'driver.s', '-o', out / 'driver.o'], out / 'driver-assemble')
    summaries = []
    env = dict(OS3K_CLEANUP='1', OS3K_ASM_LIVENESS='1', OS3K_ASM_CFG='1',
               OS3K_A5_CLEANUP='1', OS3K_TST_CLEANUP='1', ORDER_ASM_CACHE='')
    with patch.dict(os.environ, env):
        for profile in args.profiles:
            for version in args.versions:
                directory = out / profile / version
                directory.mkdir(parents=True, exist_ok=True)
                records = {}
                provenance = {}
                for probe in sorted((ROOT / 'probes').glob('*.c')):
                    normalized, hints, stats, provenance[probe.stem] = load_capture(profile, version, probe)
                    records[probe.stem] = (normalized, hints, stats)
                    (directory / (probe.stem + '.canonical.s')).write_text(normalized)
                write_json(directory / 'inputs.json', provenance)
                for pc in [False, True]:
                    placement = directory / ('pc' if pc else 'a5')
                    placement.mkdir(exist_ok=True)
                    (placement / 'test.lds').write_text(linker_script(pc))
                    outputs = {}
                    reports = {}
                    all_labels = set()
                    for mode in MODES:
                        build = placement / mode
                        build.mkdir(exist_ok=True)
                        objects = []
                        mode_reports = []
                        for name, (text, hints, stats) in records.items():
                            obj = build / (name + '.o')
                            if mode == 'original':
                                source = build / (name + '.s')
                                source.write_text(text)
                                execute([adapter.CC, '-m68000', '-c', source, '-o', obj], build / (name + '-assemble'))
                            else:
                                with patch.dict(os.environ, dict(
                                    OS3K_RTL_HINTS='0' if mode == 'assembly' else '1',
                                    OS3K_FOLD='1' if mode == 'full' else '0',
                                    OS3K_POST_CLEANUP='1' if mode == 'full' else '0')):
                                    record = adapter.make_record(text, build / (name + '.input.o'),
                                                                 {} if mode == 'assembly' else hints)
                                    record['asm_allowed'] = ['%a0', '%a1']
                                    record['input_sha256'] = hashlib.sha256(text.encode()).hexdigest()
                                    rom = {site['label'] for site in record['sites']
                                           if site['target'] in TEXT_TARGETS or pc}
                                    result = adapter.compile_record(record, obj, set(), rom)
                                    write_json(build / (name + '.record.json'), record)
                                    write_json(build / (name + '.compile.json'), dict(
                                        returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
                                    assert result.returncode == 0, result.stderr
                                    details = deepcopy(asm_liveness.REPORTS.get(record['object'], []))
                                    sites = {site['label']: site for site in record['sites']}
                                    for detail in details:
                                        site = sites[detail['label']]
                                        hint = site.get('rtl', {})
                                        detail.update(probe=name, function=hint.get('function'),
                                                      uid=hint.get('uid'), target=site['target'])
                                        if detail['scratch'] and 'rtl-free' in detail['proof'].values():
                                            assert hint['function'] in {case['name'] for case in testcases}
                                    mode_reports.extend(details)
                                    all_labels.update(site['label'] for site in record['sites'])
                            objects.append(obj)
                        write_json(build / 'scratch-proofs.json', mode_reports)
                        elf = build / 'test.elf'
                        execute([adapter.LD, '-T', placement / 'test.lds', out / 'driver.o',
                                 *objects, '--emit-relocs', '-o', elf], build / 'link')
                        assert not adapter.overflow_sites(elf, all_labels), 'unchecked relocation'
                        image = adapter.Image(elf)
                        data = execute(['qemu-m68k', '-cpu', 'm68000', elf], build / 'qemu')
                        validate(data, testcases, image.values)
                        outputs[mode] = data
                        reports[mode] = mode_reports
                        if mode != 'original':
                            compare(outputs['original'], data, testcases)
                        write_json(build / 'assertions.json', dict(status='passed',
                            independent_rows=len(testcases)*32,
                            differential_rows=len(testcases)*32 if mode != 'original' else 0))
                    assert not any('rtl-free' in r['proof'].values() for r in reports['assembly'])
                    rtl_proofs = [r for r in reports['rtl'] if 'rtl-free' in r['proof'].values() and r['scratch']]
                    assert rtl_proofs, (profile, version, pc, 'no RTL-authorized rewrite exercised')
                    # An assembly-only run with hints absent must retain at least
                    # one of the stack transfers accepted only with RTL facts.
                    rtl_sources = '\n'.join(p.read_text() for p in sorted((placement/'rtl').glob('*.o.s')))
                    asm_sources = '\n'.join(p.read_text() for p in sorted((placement/'assembly').glob('*.o.s')))
                    assert rtl_sources.count('\tpea ') < asm_sources.count('\tpea '), 'RTL mode did not change transfers'
                    summary = dict(profile=profile, version=version, placement='pc' if pc else 'a5',
                                   states=len(testcases)*32, modes=MODES, rtl_scratch_proofs=rtl_proofs,
                                   output_sha256={mode: hashlib.sha256(data).hexdigest()
                                                  for mode, data in outputs.items()},
                                   inputs=provenance, status='passed')
                    write_json(placement / 'result.json', summary)
                    summaries.append(summary)
                    print(profile, version, summary['placement'], summary['states'], 'states PASS', flush=True)
    result = dict(status='passed', profiles=args.profiles, versions=args.versions,
                  expected_sha256=sha(EXPECTED_PATH),
                  inputs=len(testcases), states_per_image=len(testcases)*32,
                  configurations=len(summaries), images=len(summaries)*len(MODES),
                  differential_rows=len(summaries)*(len(MODES)-1)*len(testcases)*32,
                  production_gate_changed=False, fields=FIELDS,
                  driver_sha256=sha(out/'driver.s'),
                  artifacts=str(out),
                  source_sha256={str(path.relative_to(ROOT.parents[1])): sha(path)
                                 for path in [Path(__file__), ROOT/'semantic_checks.py', ROOT/'run.py',
                                              *sorted((ROOT.parents[1]/'tools').glob('*.py'))]},
                  tools=json.loads((out/'tools.json').read_text()),
                  results=summaries)
    write_json(out / 'results.json', result)
    write_json(ROOT / 'execution-results.json', result)


if __name__ == '__main__':
    main()
