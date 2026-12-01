#!/usr/bin/env python3
"""Capture CE m68k final RTL once; replay parser checks offline by default."""
import argparse
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / 'tools'))
import rtl_hints
from semantic_checks import verify_capture

VERSIONS = '13.1 13.2 13.3 13.4 14.1 14.2 14.3 14.4 15.1 15.2 15.3 16.1 16.2'.split()
PROFILES = {
    'o2': '-O2 -m68000 -msep-data -ffixed-a5 -fomit-frame-pointer',
    'production': '-Os -m68000 -msoft-float -msep-data -fomit-frame-pointer '
                  '-fshort-enums -fno-store-merging -U_FORTIFY_SOURCE '
                  '-D_FORTIFY_SOURCE=0 -ffunction-sections -fdata-sections',
}
DUMP_FLAGS = ' -g0 -fno-verbose-asm -dP'


def request(source, flags):
    return {'source': source, 'options': {
        'userArguments': flags,
        'compilerOptions': {'produceGccDump': {
            'opened': True, 'treeDump': False, 'ipaDump': False, 'rtlDump': True,
            'pass': {'name': 'final (rtl)', 'filename_suffix': 'r.final',
                     'command_prefix': '-fdump-rtl-final'}}},
        'filters': {k: False for k in ('binary', 'binaryObject', 'commentOnly',
            'demangle', 'directives', 'execute', 'intel', 'labels', 'libraryCode',
            'trim', 'debugCalls')}}}


def analyze(module, dump, asm):
    clean, mapping = module.strip_debug(asm)
    hints, stats = module.analyze(dump, clean, mapping)
    return {'hints': hints, 'stats': stats, 'mapping': mapping, 'clean': clean}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--profile', choices=PROFILES, default='production')
    ap.add_argument('--refresh', action='store_true', help='replace existing API captures')
    ap.add_argument('--record-baseline', action='store_true', help='freeze expectations using --baseline reader')
    ap.add_argument('--fetch', action='store_true', help='submit public probes to godbolt.org')
    ap.add_argument('--versions', nargs='+', default=VERSIONS)
    ap.add_argument('--baseline', type=Path)
    ap.add_argument('--local-cc', help='capture with a local compiler instead of CE')
    args = ap.parse_args()
    if args.refresh and not args.fetch:
        ap.error('--refresh requires --fetch')
    flags = PROFILES[args.profile] + DUMP_FLAGS
    if args.record_baseline and not args.baseline:
        ap.error('--record-baseline requires an independent --baseline reader')
    expected_path = ROOT / 'expected.json'
    expected = json.loads(expected_path.read_text())
    baseline = None
    if args.baseline:
        spec = importlib.util.spec_from_file_location('baseline', args.baseline)
        baseline = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(baseline)
    if args.local_cc:
        version = subprocess.check_output([args.local_cc, '-dumpfullversion'], text=True).strip()
        for probe in sorted((ROOT / 'probes').glob('*.c')):
            dest = ROOT / 'local-captures' / args.profile / version / probe.stem
            dest.mkdir(parents=True, exist_ok=True)
            asm = dest / 'original.s'
            dump = dest / 'final.rtl'
            command = [args.local_cc, *flags.split(), '-S',
                       '-fdump-rtl-final=' + str(dump), str(probe), '-o', str(asm)]
            result = subprocess.run(command, capture_output=True, text=True)
            (dest / 'command.json').write_text(json.dumps({
                'command': command, 'version': version, 'stdout': result.stdout,
                'stderr': result.stderr, 'returncode': result.returncode}, indent=2) + '\n')
            result.check_returncode()
            actual = analyze(rtl_hints, dump.read_text(), asm.read_text())
            semantics = verify_capture(rtl_hints, dump.read_text(), actual, probe.stem)
            if baseline:
                assert actual == analyze(baseline, dump.read_text(), asm.read_text())
            (dest / 'analysis.json').write_text(json.dumps(actual, indent=2) + '\n')
            (dest / 'semantics.json').write_text(json.dumps(semantics, indent=2) + '\n')
            print(version, probe.stem, actual['stats'])
        return
    results = []
    for version in args.versions:
        compiler = 'cm68kg' + version.replace('.', '') + '0'
        for probe in sorted((ROOT / 'probes').glob('*.c')):
            dest = ROOT / 'captures' / args.profile / version / probe.stem
            dest.mkdir(parents=True, exist_ok=True)
            req = request(probe.read_text(), flags)
            if args.fetch and (args.refresh or not (dest / 'response.json.gz').exists()):
                (dest / 'request.json').write_text(json.dumps(req, indent=2) + '\n')
                subprocess.run(['curl', '--fail', '--silent', '--show-error',
                    '--max-time', '60', '-H', 'Accept: application/json',
                    '-H', 'Content-Type: application/json', '--data-binary',
                    '@' + str(dest / 'request.json'),
                    f'https://godbolt.org/api/compiler/{compiler}/compile',
                    '-o', str(dest / 'response.json')], check=True)
            assert json.loads((dest / 'request.json').read_text()) == req, 'stale source or flags'
            raw = dest / 'response.json'
            packed = dest / 'response.json.gz'
            if raw.exists():
                data = raw.read_bytes()
                with gzip.GzipFile(filename=str(packed), mode='wb', mtime=0) as stream:
                    stream.write(data)
                raw.unlink()
            response = json.loads(gzip.decompress(packed.read_bytes()))
            assert response['code'] == 0 and not response.get('truncated') and not response.get('timedOut'), (version, probe, response.get('stderr'))
            asm = '\n'.join(x['text'] for x in response['asm']) + '\n'
            dump = response['gccDumpOutput']['currentPassOutput']
            assert response['gccDumpOutput']['selectedPass']['filename_suffix'] == 'r.final'
            assert ';; Function' in dump and 'exit block uses' in dump
            assert '|(insn' in asm and '.type' in asm and '.size' in asm
            assert f' {version}.0' in asm, (version, 'compiler identity missing')
            # Catch accidental CE filtering before treating this as a fixture.
            assert response.get('filteredCount', 0) == 0, response.get('filteredCount')
            (dest / 'original.s').write_text(asm)
            (dest / 'final.rtl').write_text(dump)
            actual = analyze(rtl_hints, dump, asm)
            if baseline:
                assert actual == analyze(baseline, dump, asm), (version, probe.stem, 'baseline changed')
            semantics = verify_capture(rtl_hints, dump, actual, probe.stem)
            digest = hashlib.sha256(json.dumps(actual, sort_keys=True).encode()).hexdigest()
            key = args.profile + '/' + version + '/' + probe.stem
            if args.record_baseline:
                expected[key] = digest
            assert digest == expected[key], (version, probe.stem, 'frozen baseline changed')
            stats = actual['stats']
            if probe.stem == 'opaque':
                assert not actual['hints'] and len(stats['rejected']) == 2, stats
            else:
                assert not stats['rejected'] and stats['mapped_instructions'] > 0, stats
            entry = {'semantic_checks': semantics, 'profile': args.profile, 'version': version, 'compiler': compiler, 'probe': probe.stem,
                'sha256': {name: hashlib.sha256((dest/name).read_bytes()).hexdigest()
                           for name in ('request.json', 'response.json.gz', 'original.s', 'final.rtl')},
                **stats}
            (dest / 'analysis.json').write_text(json.dumps(actual, indent=2) + '\n')
            (dest / 'semantics.json').write_text(json.dumps(semantics, indent=2) + '\n')
            results.append(entry)
            print(version, probe.stem, stats, flush=True)
    if args.record_baseline:
        expected_path.write_text(json.dumps(expected, indent=2) + '\n')
    (ROOT / ('results-' + args.profile + '.json')).write_text(json.dumps(results, indent=2) + '\n')


if __name__ == '__main__':
    main()
