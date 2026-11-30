"""Original three-restart section-order search, without NumPy or layout seeds.

The model, fixed PCG64 stream, proposals, temperature and acceptance rules match
research/function-placement-extra/experiment.py. The integer scorer is host C;
Python retains model extraction, search policy, and all normal GNU ld checks.
"""
from array import array
import bisect
import collections
from contextlib import contextmanager
from contextvars import ContextVar
import ctypes
import hashlib
from io import BytesIO
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import time

from elftools.elf.elffile import ELFFile
from elf_reader import Image, GOT_OFFSETS, R_68K_PC16

_ACTIVE = ContextVar('os3k_original_search', default=None)


def current():
    return _ACTIVE.get()


@contextmanager
def phase(value):
    token = _ACTIVE.set(value)
    try:
        yield value
    finally:
        _ACTIVE.reset(token)


class PCG64:
    """The original default_rng(20261129) stream, including uint32 buffering.

    State/increment are SeedSequence's fixed initialization for that constant;
    no state, order, or hint is loaded from an earlier build.
    """
    MASK64 = (1 << 64)-1
    MASK128 = (1 << 128)-1
    MULTIPLIER = 47026247687942121848144207491837523525

    def __init__(self):
        self.state = 242106002664366203731052903796176466439
        self.increment = 89981743096724463404878770633146734693
        self.buffer = None

    def raw(self):
        self.state = (self.state*self.MULTIPLIER+self.increment)&self.MASK128
        value = ((self.state >> 64)^self.state)&self.MASK64
        rotation = self.state >> 122
        return ((value >> rotation)|(value << ((-rotation)&63)))&self.MASK64

    def random(self):
        return (self.raw() >> 11) * (1.0/(1 << 53))

    def uint32(self):
        if self.buffer is not None:
            value,self.buffer = self.buffer,None
            return value
        value = self.raw()
        self.buffer = value >> 32
        return value & 0xffffffff

    def integer(self, low, high):
        # NumPy's bounded int64 path uses buffered uint32 Lemire draws for
        # these small positive ranges. A singleton consumes no randomness.
        size = high-low
        if size <= 0:
            raise ValueError('empty integer range')
        if size == 1:
            return low
        threshold = (1 << 32) % size
        while True:
            product = self.uint32()*size
            if product & 0xffffffff >= threshold:
                return low+(product >> 32)


class UnsupportedLayout(ValueError):
    pass


class Model:
    def __init__(self, sections, calls, hard, original_slots, other_slots):
        self.sections = sections
        self.calls = calls
        self.hard = hard
        self.original_slots = set(original_slots)
        self.other_slots = set(other_slots)
        self.origin = sections[0]['start']
        self.strides = [(section['size']+1)//2*2 for section in sections]
        self.targets = sorted({call['target'] for call in calls})
        slots = {target:index for index,target in enumerate(self.targets)}
        self.protected = [target in self.other_slots for target in self.targets]
        self.call_rows = [(call['a'],call['b'],call['off'],call['toff'],slots[call['target']]) for call in calls]
        original_span = sections[-1]['start']+sections[-1]['size']-self.origin
        packing = sum(self.strides)-original_span
        old_got_calls = sum(call['oldgot'] for call in calls)
        # Historical search credited four extra bytes per removed slot. Keep
        # its exact ranking (24 weighted bytes), but report only real linked
        # ROM/RAM sizes. This is equivalent to 5*RAM+ROM for slot removals.
        self.constant = packing-2*old_got_calls-24*(len(self.original_slots)-len(self.other_slots))
        self.adj = [collections.Counter() for _ in sections]
        for call in calls:
            a,b = call['a'],call['b']
            if a != b:
                self.adj[a][b] += 1
                self.adj[b][a] += 1
        for a,b,_,_ in hard:
            if a != b:
                self.adj[a][b] += 100
                self.adj[b][a] += 100
        self.degree = [sum(row.values()) for row in self.adj]
        # Preserve insertion order: the original rng.choice(list(adj[a]))
        # depends on it. Sorting these neighbors changes the search trajectory.
        self.neighbors = [list(row) for row in self.adj]

    @classmethod
    def from_elf(cls, path):
        path = Path(path)
        image = Image(path)
        elf = ELFFile(BytesIO(path.read_bytes()))
        rom = elf.get_section_by_name('.rom')
        raw,origin = rom.data(),rom['sh_addr']
        text = Path(str(path)+'.map').read_text().split('\n.rom ',1)[1].split('\n.ram ',1)[0]
        pattern = re.compile(r'^ (\.[\w.$-]+)\s+(?:\n\s*)?0x([0-9a-f]+)\s+0x([0-9a-f]+)\s+([^\n]+)',re.M)
        sections,islands = [],{}
        for match in pattern.finditer(text):
            name,address,size,provider = match.groups()
            address,size = int(address,16),int(size,16)
            if not size or not origin <= address < origin+len(raw):
                continue
            if name.startswith('.bw_pc_island_'):
                if size != 4:
                    raise UnsupportedLayout('unexpected island size')
                islands[address] = name[1:]
            elif name.startswith(('.text','.rodata')):
                sections.append(dict(name=name,start=address,size=size,provider=provider.strip()))
        layout_sections = list(sections)
        sections.sort(key=lambda section:(section['start'],section['name'].startswith('.text')))
        for first,second in zip(sections,sections[1:]):
            first['size'] = min(first['size'],second['start']-first['start'])
        sections = [section for section in sections if section['size']]
        if not sections or sections[0]['name'] != '.text.Os3kEntry':
            raise UnsupportedLayout('original search requires the fixed entry first')
        starts = [section['start'] for section in sections]
        def owner(address):
            index = bisect.bisect_right(starts,address)-1
            return index if index >= 0 and address < starts[index]+sections[index]['size'] else -1
        relocations = {rel.offset:rel for rel in image.relocations}
        destinations = {address:relocations[address+2].target for address in islands}
        def final_target(address):
            seen = set()
            while address in destinations:
                if address in seen:
                    raise UnsupportedLayout('cyclic baseline islands')
                seen.add(address)
                address = destinations[address]
            return address
        def word(address):
            return int.from_bytes(raw[address-origin:address-origin+2],'big')
        labels = {symbol.value+2:symbol.name for symbol in image.symbols
                  if symbol.name.startswith('__bw_call_') and not symbol.name.endswith('__ea')}
        labels.update({symbol.value:symbol.name for symbol in image.symbols
                       if symbol.name.startswith('__bw_call_') and symbol.name.endswith('__ea')})
        calls,hard,original_slots,other_slots = [],[],set(),set()
        for rel in image.relocations:
            if rel.kind in GOT_OFFSETS:
                original_slots.add(rel.target)
            a = owner(rel.offset)
            if a < 0:
                continue
            generated = rel.offset in labels
            branch = rel.kind == R_68K_PC16 and word(rel.offset-2) in (0x6100,0x6000)
            gotcall = rel.kind in GOT_OFFSETS and (word(rel.offset+2)&0xfff8) in (0x4e90,0x4ed0)
            if generated and (branch or gotcall):
                target = final_target(rel.target)
                b = owner(target)
                if b < 0:
                    raise UnsupportedLayout('call target outside movable ROM sections')
                calls.append(dict(a=a,b=b,off=rel.offset-starts[a],toff=target-starts[b],
                                  target=target,oldgot=gotcall,label=labels[rel.offset]))
            elif rel.kind in GOT_OFFSETS:
                other_slots.add(rel.target)
            elif rel.kind == R_68K_PC16 and owner(rel.target) >= 0:
                b = owner(rel.target)
                hard.append((a,b,rel.offset-starts[a],rel.target-starts[b]))
        model = cls(sections,calls,hard,original_slots,other_slots)
        model.layout_sections = layout_sections
        return model

    def graph_order(self):
        remaining = set(range(1,len(self.sections)))
        graph = [0]
        while remaining:
            near = collections.Counter()
            for a in graph[-8:]:
                for b,weight in self.adj[a].items():
                    if b in remaining:
                        near[b] += weight
            key = min(remaining,key=lambda key:(-near[key],-self.degree[key],key))
            graph.append(key)
            remaining.remove(key)
        return graph

    def score(self, order):
        bases = [0]*len(order)
        cursor = self.origin
        for key in order:
            bases[key] = cursor
            cursor += self.strides[key]
        counts = [0]*len(self.targets)
        far = 0
        for a,b,offset,target,slot in self.call_rows:
            distance = bases[b]+target-bases[a]-offset
            if distance < -32256 or distance > 32255:
                far += 1
                counts[slot] += 1
        retained = sum(count and not protected for count,protected in zip(counts,self.protected))
        bad = sum(not -32256 <= bases[b]+target-bases[a]-offset <= 32255
                  for a,b,offset,target in self.hard if a != b)
        return self.constant+2*far+24*retained+100000*bad


class Scorer:
    """A small host-C loop; no compiler/runtime package is installed or fetched."""
    def __init__(self, model):
        self.work = tempfile.TemporaryDirectory(prefix='os3k-search-')
        output = Path(self.work.name)/'score.so'
        source = Path(__file__).with_name('search_score.c')
        command = [*shlex.split(os.environ.get('HOSTCC','cc')),'-O2','-std=c99','-shared','-fPIC',str(source),'-o',str(output)]
        try:
            subprocess.run(command,check=True,capture_output=True,text=True)
            self.library = ctypes.CDLL(str(output))
        except (OSError,subprocess.CalledProcessError) as error:
            self.work.cleanup()
            detail = getattr(error,'stderr',None) or str(error)
            raise RuntimeError('full search needs a working host C compiler (HOSTCC): '+detail) from error
        function = self.library.os3k_search_score
        I32,I64 = ctypes.c_int32,ctypes.c_int64
        function.argtypes = [ctypes.POINTER(I32),I32,ctypes.POINTER(I64),I64,ctypes.POINTER(I64),
                             ctypes.POINTER(I64),I32,ctypes.POINTER(I32),ctypes.POINTER(ctypes.c_uint8),I32,
                             ctypes.POINTER(I64),I32,I64]
        function.restype = I64
        self.function = function
        self.model = model
        self.strides = (I64*len(model.strides))(*model.strides)
        self.bases = (I64*len(model.sections))()
        self.calls = (I64*(5*len(model.call_rows)))(*(value for row in model.call_rows for value in row))
        hard = [row for row in model.hard if row[0] != row[1]]
        self.hard = (I64*(4*len(hard)))(*(value for row in hard for value in row))
        self.nhard = len(hard)
        self.counts = (I32*len(model.targets))()
        self.protected = (ctypes.c_uint8*len(model.targets))(*model.protected)
        if array('i').itemsize != 4:
            raise RuntimeError('host search requires a 32-bit array integer')

    def __call__(self, order):
        packed = array('i',order)
        pointer = (ctypes.c_int32*len(packed)).from_buffer(packed)
        model = self.model
        return self.function(pointer,len(order),self.strides,model.origin,self.bases,
                             self.calls,len(model.call_rows),self.counts,self.protected,len(model.targets),
                             self.hard,self.nhard,model.constant)

    def close(self):
        self.work.cleanup()


def search(model, scorer=None, trace=None):
    started = time.perf_counter()
    scorer = scorer or model.score
    original = list(range(len(model.sections)))
    best = original.copy()
    best_score = scorer(best)
    rng = PCG64()
    summaries = []
    for run,start in enumerate([original,model.graph_order(),original]):
        order = start.copy()
        score = scorer(order)
        for step in range(22000):
            proposal = order.copy()
            n = len(order)
            if rng.random() < .7:
                a,b = rng.integer(1,n),rng.integer(1,n)
                if rng.random() < .5 and model.adj[order[a]]:
                    neighbors = model.neighbors[order[a]]
                    peer = neighbors[rng.integer(0,len(neighbors))]
                    b = max(1,order.index(peer))
                proposal.insert(b,proposal.pop(a))
            else:
                a,b = sorted((rng.integer(1,n),rng.integer(1,n)))
                proposal[a:b+1] = reversed(proposal[a:b+1])
            value = scorer(proposal)
            temperature = max(1,80*(1-step/22000))
            accepted = value < score or (value-score < 1000 and rng.random() < math.exp(min(0,(score-value)/temperature)))
            if accepted:
                order,score = proposal,value
            if score < best_score:
                best,best_score = order.copy(),score
            if trace is not None:
                trace(run,step,proposal,value,accepted,score,best_score)
        summaries.append(dict(run=run,score=score,best_score=best_score))
    return best,dict(algorithm='original-three-restart',proposals=66000,runs=summaries,
                     best_score=best_score,search_seconds=time.perf_counter()-started)


def _publish_baseline(baseline, output, args, reason):
    for path in baseline.parent.glob(baseline.stem+'*'):
        destination = output.parent/(output.stem+path.name[len(baseline.stem):])
        shutil.copy2(path,destination)
    report_path = Path(str(output)+'.calls.json')
    report = json.loads(report_path.read_text()) if report_path.exists() else {}
    report.update(invocation=list(args),original_search=dict(skipped=reason))
    report_path.write_text(json.dumps(report)+'\n')


def optimize(args, callback):
    """Build the baseline used by the original experiment, then search/relink."""
    output = Path(args[args.index('-o')+1]).resolve()
    output.parent.mkdir(parents=True,exist_ok=True)
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix='os3k-full-') as temporary:
        baseline = Path(temporary)/'baseline.elf'
        baseline_args = list(args)
        baseline_args[baseline_args.index('-o')+1] = str(baseline)
        before = time.perf_counter()
        with phase(dict(phase='baseline')):
            status = callback(baseline_args)
        if status:
            return status
        baseline_seconds = time.perf_counter()-before
        state_path = Path(str(baseline)+'.order.json')
        if not state_path.exists():
            _publish_baseline(baseline,output,args,'no compiler placement metadata')
            return 0
        state = json.loads(state_path.read_text())
        if any(group['bulk'] and group['size'] for group in state['groups']):
            _publish_baseline(baseline,output,args,'fixed bulk-resource placement')
            return 0
        try:
            model = Model.from_elf(baseline)
        except UnsupportedLayout as error:
            _publish_baseline(baseline,output,args,str(error))
            return 0
        if len(model.sections) < 2:
            _publish_baseline(baseline,output,args,'no movable section')
            return 0
        before = time.perf_counter()
        scorer = Scorer(model)
        compiler_seconds = time.perf_counter()-before
        try:
            order,report = search(model,scorer)
        finally:
            scorer.close()
        values = Image(baseline).values
        baseline_sizes = {key:values['__os3k_'+key+'_size'] for key in ('rom','ram','got')}
        context = dict(phase='selected',model=model,order=order,parent_order=state['order'],report=report)
        before = time.perf_counter()
        with phase(context):
            status = callback(args)
        if status:
            return status
        values = Image(output).values
        actual = {key:values['__os3k_'+key+'_size'] for key in ('rom','ram','got')}
        report.update(baseline_sizes=baseline_sizes,actual_sizes=actual,host_compile_seconds=compiler_seconds,
                      savings={key:baseline_sizes[key]-actual[key] for key in actual},
                      baseline_seconds=baseline_seconds,relink_seconds=time.perf_counter()-before,
                      total_seconds=time.perf_counter()-started,
                      sections=len(model.sections),calls=len(model.calls),
                      order_sha256=hashlib.sha256(json.dumps(order,separators=(',',':')).encode()).hexdigest())
        report_path = Path(str(output)+'.calls.json')
        linked = json.loads(report_path.read_text())
        linked['original_search'] = report
        report_path.write_text(json.dumps(linked)+'\n')
        return 0
