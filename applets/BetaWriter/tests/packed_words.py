#!/usr/bin/env python3
"""Production C codec versus independent encoding and inventoried word lists."""
import ctypes
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile

APP = Path(__file__).resolve().parents[1]
REPO = APP.parents[1]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Packed(ctypes.Structure):
    _fields_ = [('count', ctypes.c_uint16), ('bits', ctypes.c_uint16),
                ('data', ctypes.c_uint8 * 892)]


class Cursor(ctypes.Structure):
    _fields_ = [('ordinal', ctypes.c_uint16), ('position', ctypes.c_uint16)]


class Guarded(ctypes.Structure):
    _fields_ = [('before', ctypes.c_uint32), ('list', Packed), ('after', ctypes.c_uint32)]


def main():
    reference = load(REPO / 'research/dictionaries/measure-word-packing.py', 'packing_reference')
    reader = load(REPO / 'research/dictionaries/thesaurus-resources.py', 'packing_dictionary')
    with tempfile.TemporaryDirectory(prefix='writer-packed-codec-') as temporary:
        library = Path(temporary) / 'packed.so'
        subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2',
                        '-shared', '-fPIC', str(APP / 'PackedWords.c'), '-o', str(library)], check=True)
        codec = ctypes.CDLL(str(library))
        codec.PackedWordsEncode.argtypes = [ctypes.POINTER(Packed), ctypes.c_char_p,
                                           ctypes.c_size_t, ctypes.c_int]
        codec.PackedWordsRead.argtypes = [ctypes.POINTER(Packed), ctypes.c_uint,
                                         ctypes.c_void_p, ctypes.c_size_t]
        codec.PackedWordsReadFrom.argtypes = [ctypes.POINTER(Packed), ctypes.POINTER(Cursor), ctypes.c_uint, ctypes.c_void_p, ctypes.c_size_t]
        guarded = Guarded(0x57524954, Packed(), 0x45524744)
        maximum = groups = 0

        def encode(raw, expected, wanted=0):
            result = codec.PackedWordsEncode(ctypes.byref(guarded.list), raw, len(raw), expected)
            assert result == wanted, (result, wanted)
            assert guarded.before == 0x57524954 and guarded.after == 0x45524744
            if result:
                assert guarded.list.count == guarded.list.bits == 0, 'partial result exposed'

        def check(words):
            nonlocal maximum
            raw = b'\0'.join(words) + b'\0'
            encode(raw, len(words))
            packed = reference.pack(raw)
            actual = bytes(guarded.list.data)[:(guarded.list.bits + 7) // 8]
            assert actual == packed and guarded.list.count == len(words)
            maximum = max(maximum, len(packed))
            cursor = Cursor()
            for index, wanted in enumerate(words):
                output = ctypes.create_string_buffer(52)
                output[51] = b'!'
                assert codec.PackedWordsRead(ctypes.byref(guarded.list), index, output, 51) == 0
                assert output.value == wanted and output[51] == b'!'
                assert codec.PackedWordsReadFrom(ctypes.byref(guarded.list), ctypes.byref(cursor), index, output, 51) == 0
                assert output.value == wanted
            for index in reversed(range(len(words))):
                assert codec.PackedWordsReadFrom(ctypes.byref(guarded.list), ctypes.byref(cursor), index, output, 51) == 0
                assert output.value == words[index]

        arbitrary = bytes(range(1, 256))
        check([arbitrary[offset:offset + 50] for offset in range(0, 255, 50)])
        for run in json.loads((REPO / 'research/dictionaries/results-summary.json').read_text())['runs']:
            if 'thesaurus' not in Path(run['image']).name.lower():
                continue
            import hashlib
            original = (REPO.parent / run['image']).read_bytes()
            assert hashlib.sha256(original).hexdigest() == run['sha256']
            thesaurus = reader.Thesaurus(original)
            for group in thesaurus.groups:
                check([thesaurus.words[word] for word in group[4]])
                groups += 1
        for source in (b'run\nruin\n', b'run\nruin'):
            encode(source + b'\0', -1)
            assert guarded.list.count == 2
        encode(b'\0', -1)
        assert guarded.list.count == 0
        encode(b'\n\0', -1, 1)
        encode(b'word', 1, 1)
        encode(b'x' * 51 + b'\0', 1, 1)
        encode(b'\0', 129, 1)
        encode((b'X' * 50 + b'\0') * 128, 128, 2)
        check([b'word'])
        output = ctypes.create_string_buffer(4)
        assert codec.PackedWordsRead(ctypes.byref(guarded.list), 0, output, 4) == 1
        assert output.value == b''
        assert codec.PackedWordsRead(ctypes.byref(guarded.list), 1, output, 4) == 1
        guarded.list.bits = 65535
        assert codec.PackedWordsRead(ctypes.byref(guarded.list), 0, output, 4) == 1
        print(f'PASS production packed codec: {groups} group lists, maximum {maximum} bytes; '
              'all nonzero byte values, delimiters, truncation, overflow and canaries')


if __name__ == '__main__':
    main()
