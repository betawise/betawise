#!/usr/bin/env python3
"""Measure a lossless foreground-cache encoding; never emit vendor word text."""
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[2]
ALPHABET = b'\0abcdefghijklmnopqrstuvwxyz -\'.'
assert len(ALPHABET) == 31 and len(set(ALPHABET)) == 31
CODES = {value: code for code, value in enumerate(ALPHABET)}
ESCAPE = 31


def pack(data):
    output = bytearray()
    pending = width = 0
    for value in data:
        code = CODES.get(value)
        if code is None:
            pending = (pending << 13) | (ESCAPE << 8) | value
            width += 13
        else:
            pending = (pending << 5) | code
            width += 5
        while width >= 8:
            width -= 8
            output.append((pending >> width) & 255)
        pending &= (1 << width) - 1
    if width:
        output.append(pending << (8 - width))
    return bytes(output)


def unpack(data, length):
    output = bytearray()
    bit = 0

    def read(width):
        nonlocal bit
        value = 0
        for _ in range(width):
            if bit >= 8 * len(data):
                raise ValueError('truncated packed word list')
            value = (value << 1) | ((data[bit // 8] >> (7 - bit % 8)) & 1)
            bit += 1
        return value

    for _ in range(length):
        code = read(5)
        output.append(read(8) if code == ESCAPE else ALPHABET[code])
    return bytes(output)


def main():
    source = HERE / 'thesaurus-resources.py'
    spec = importlib.util.spec_from_file_location('packing_resource_reader', source)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    # Exercise every byte value and varied final-byte padding, including escapes.
    for length in range(257):
        data = bytes(range(256))[:length]
        assert unpack(pack(data), length) == data
    results = []
    for run in json.loads((HERE / 'results-summary.json').read_text())['runs']:
        if 'thesaurus' not in Path(run['image']).name.lower():
            continue
        original = (WORKSPACE / run['image']).read_bytes()
        assert hashlib.sha256(original).hexdigest() == run['sha256']
        thesaurus = reader.Thesaurus(original)
        largest_raw = largest_packed = largest_terms = 0
        for group in thesaurus.groups:
            raw = b''.join(thesaurus.words[word] + b'\0' for word in group[4])
            encoded = pack(raw)
            assert unpack(encoded, len(raw)) == raw, 'word-list round trip'
            assert len(encoded) == (sum(5 if byte in CODES else 13 for byte in raw) + 7) // 8
            largest_raw = max(largest_raw, len(raw))
            largest_packed = max(largest_packed, len(encoded))
            largest_terms = max(largest_terms, len(group[4]))
        assert largest_raw <= 1024, 'proposed native-output stack buffer too small'
        assert largest_packed + 80 <= 896, 'packed list plus one display row does not fit'
        results.append(dict(image=run['image'], sha256=run['sha256'],
                            groups=len(thesaurus.groups), max_raw=largest_raw,
                            max_packed=largest_packed, max_terms=largest_terms))
    print(json.dumps(dict(alphabet_bytes=len(ALPHABET), escape=ESCAPE,
                          escape_literal_bits=8, editions=results), indent=2))


if __name__ == '__main__':
    main()
