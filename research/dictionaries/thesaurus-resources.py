#!/usr/bin/env python3
"""Independently decode inventoried v4 thesaurus resources; no firmware execution.

Only small ASCII lookup observations and family comparisons are printed. Vendor
corpora are decoded in memory, never written or redistributed. --native checks
fresh original-provider results in automatically removed disposable directories.
"""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

def require(condition, message):
    if not condition:
        raise ValueError(message)

class Bits:
    def __init__(self, data, start):
        self.data, self.start, self.pos = data, start, 8
    def read(self, n):
        require(0 <= n <= 255 and self.start*8+self.pos+n <= len(self.data)*8, 'truncated bit field')
        value = 0
        for _ in range(n):
            absolute = self.start*8+self.pos
            value = (value << 1) | ((self.data[absolute//8] >> (7-absolute%8)) & 1)
            self.pos += 1
        return value
    def integer(self):
        width = self.read(4)
        return self.read(1) if width == 0 else (1 << width) | self.read(width)

class Thesaurus:
    def __init__(self, data):
        require(data[:4] == bytes.fromhex('c0ffeead'), 'not a full OS3K applet')
        require(int.from_bytes(data[4:8], 'big') == len(data), 'applet length')
        require(int.from_bytes(data[0x14:0x16], 'big') == 0xa017 and data[0x16] == 1, 'not inventoried thesaurus header')
        self.version = tuple(data[0x3c:0x3e])
        require(self.version in ((1,0),(1,1)), 'unsupported applet version')
        self.start = 0x53be if self.version == (1,0) else 0x5416
        require(data[self.start] == 4, 'unsupported thesaurus resource version')
        self.data = data
        bits = Bits(data, self.start)
        self.codes = {}
        while True:
            char = bits.read(8)
            if char == 0:
                break
            width = bits.integer()
            require(0 < width <= 63, 'invalid code width')
            code = bits.read(width)
            require((width,code) not in self.codes, 'duplicate Huffman code')
            self.codes[width,code] = char
            require(len(self.codes) <= 255, 'unterminated code table')
        for n,v in self.codes:
            require(not any(m > n and w >> (m-n) == v for m,w in self.codes), 'non-prefix-free code table')
        self.max_code = max(n for n,v in self.codes)
        self.code_end = bits.pos
        width = bits.integer()
        require(0 < width < 100, 'invalid initial word width')
        self.words = [b'']  # IDs are one-based; zero is the native sentinel.
        self.bins = 0
        while True:
            count = bits.integer()
            if count == 0xffff:
                break
            require(width < 256 and len(self.words)+count <= 65536, 'invalid word bin')
            self.bins += 1
            for _ in range(count):
                end = bits.pos+width
                code = used = 0
                word = bytearray()
                while bits.pos < end:
                    code = (code << 1) | bits.read(1)
                    used += 1
                    if (used,code) in self.codes:
                        word.append(self.codes[used,code])
                        code = used = 0
                    require(used <= self.max_code, 'unknown Huffman code')
                require(used == 0 and len(word) > 0, 'incomplete word code')
                self.words.append(bytes(word))
            width += 1
        self.word_end_bits = bits.pos
        cursor = self.groups_start = self.start+((bits.pos+15)//16)*2
        self.groups = []
        def u16(at):
            require(at+2 <= len(data), 'truncated group')
            return int.from_bytes(data[at:at+2], 'big')
        while u16(cursor) != 0:
            require(cursor+6 <= len(data), 'truncated group header')
            head, cls, opposite, count = u16(cursor), data[cursor+2], u16(cursor+3), data[cursor+5]
            end = cursor+6+2*count
            require(end <= len(data), 'truncated group members')
            members = [head]+[u16(p) for p in range(cursor+6,end,2)]
            require(all(0 < i < len(self.words) for i in members), 'invalid member ID')
            require(opposite < len(self.words), 'invalid antonym ID')
            self.groups.append((cursor-self.groups_start,head,cls,opposite,members))
            cursor = end
        self.end = cursor+2
        # Link fields are dictionary word IDs; do not require each to be a headword.
    def lookup(self, word):
        ids = {i for i,w in enumerate(self.words) if w == word}
        return [g for g in self.groups if ids.intersection(g[4])]
    def observe(self, word):
        return [{'headword':self.words[g[1]].decode('ascii'), 'class':g[2],
                 'antonym':self.words[g[3]].decode('ascii') if g[3] else None,
                 'related_sample':[self.words[i].decode('ascii') for i in g[4][:4]]}
                for g in self.lookup(word)]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native', action='store_true')
    args = parser.parse_args()
    summary = json.loads((HERE/'results-summary.json').read_text())
    decoded = {}
    for run in summary['runs']:
        if 'thesaurus' not in Path(run['image']).name.lower():
            continue
        path = ROOT/run['image']
        data = path.read_bytes()
        require(hashlib.sha256(data).hexdigest() == run['sha256'], 'inventory hash differs')
        thes = Thesaurus(data)
        spanish = 'spanish' in path.name.lower()
        family = 'spanish' if spanish else ('small' if 'small' in path.name.lower() else 'large')
        generation = 'old' if 'Alphasmart 3000/' in run['image'] else 'new'
        decoded[family,generation] = thes
        word = b'feliz' if spanish else b'happy'
        result = thes.observe(word)
        require([r['headword'] for r in result] == (['feliz'] if spanish else ['pleasant','cheerful']), 'lookup headword mismatch')
        require([r['antonym'] for r in result] == ([None] if spanish else ['disagreeable','dejected']), 'antonym mismatch')
        require(thes.lookup(b'qzxqzx') == [], 'absent word matched')
        observed = next(o for o in run['observations'] if o.startswith('GROUPS '))
        require(observed == f'GROUPS offset={thes.groups_start:x} count={len(thes.groups)}', 'independent group start/count differs')
        row = dict(family=family, generation=generation, version=list(thes.version),
                   resource_version=4, resource_offset=hex(thes.start), words=len(thes.words)-1,
                   codes=len(thes.codes), groups=len(thes.groups), query=word.decode(), lookup=result)
        print(json.dumps(row), flush=True)
        if args.native:
            with tempfile.TemporaryDirectory(prefix='thesaurus-native-') as tmp:
                subprocess.run([sys.executable,str(HERE/'run-probe.py'),tmp,'--image',run['image'],'--word',word.decode()], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                log = (Path(tmp)/'mame.log').read_text()
                # Fresh native entry IDs/stream offsets and copied headwords,
                # independent of the historical native-count summary above.
                import re
                match = re.search(r'RECORDS query count=(\d+) bytes=([0-9a-f]+)',log)
                require(match is not None and int(match[1]) == len(result), 'native lookup count')
                records = bytes.fromhex(match[2])
                for i,g in enumerate(thes.lookup(word)):
                    entry = records[10*i:10*i+10]
                    require(int.from_bytes(entry[:4],'big') == g[0] and int.from_bytes(entry[4:8],'big') == g[1] and entry[8] == g[2], 'native entry differs')
                    require(f'TEXT query-{i} bytes={thes.words[g[1]].hex()} count={len(thes.words[g[1]])}' in log, 'native text differs')
                    related = b''.join(thes.words[word_id]+b'\0' for word_id in g[4])
                    require(f'RELATED query-{i} count={len(g[4])} bytes={related.hex()}' in log, 'native related words differ')
            print('PASS fresh native comparison',family,generation,flush=True)
    require(len(decoded)==6, 'missing families')
    for family in ('small','large','spanish'):
        old,new = decoded[family,'old'],decoded[family,'new']
        old_words,new_words = set(old.words[1:]),set(new.words[1:])
        print(json.dumps(dict(compare=family,resource_bytes_equal=old.data[old.start:old.end]==new.data[new.start:new.end],
                              entire_resource_tail_equal=old.data[old.start:]==new.data[new.start:],
                              words_added=len(new_words-old_words),words_removed=len(old_words-new_words))),flush=True)
    for run in summary['runs']:
        if 'CW_' not in Path(run['image']).name:
            continue
        data = (ROOT/run['image']).read_bytes()
        require(hashlib.sha256(data).hexdigest() == run['sha256'],'CW hash')
        marker = b'@AlphaROM@' if 'MainDictionary' in run['image'] else b'@TopicROM@'
        require(data[0x106:].startswith(marker),'CW marker')
        print('PASS separate CW resource family',marker.decode(),'offset=0x106')
    # A .bin file is a stripped derivative, not a second serialized format.
    neo = ROOT/'Ghidra/Alphasmart Neo/SmartApplets'
    for name in ('thesaurus_small_usa','thesaurus_large_usa'):
        require((neo/(name+'.os3kapp.bin')).read_bytes()==(neo/(name+'.os3kapp')).read_bytes()[0x94:-4],'stripped derivative mismatch')
    print('PASS six independent v4 decodes, small lookups, family comparisons and stripped-header identities')

if __name__ == '__main__':
    main()
