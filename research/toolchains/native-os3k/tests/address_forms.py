#!/usr/bin/env python3
"""Bounded 68000 constant-builder audit, checked by stock GAS and QEMU.

Enumerate MOVEQ followed by each useful two-byte, single-known-D-register
operation that preserves X. Final MOVE.L memory loads replace NZVC, so these
four-byte builders can replace a six-byte long-immediate load without an extra
scratch register. This is a bounded instruction-family audit, not an unbounded
superoptimizer. Memory constants, shared bases and unknown register inputs are
outside this search. Generated assembly and executables are disposable.
"""
import argparse
from bisect import bisect_left
from io import BytesIO
from pathlib import Path
import struct
import subprocess
import tempfile
from elftools.elf.elffile import ELFFile

MASK = 0xffffffff


def signed(x, bits=32):
    x &= (1 << bits)-1
    return x-(1 << bits) if x & (1 << (bits-1)) else x


def transforms():
    yield 'swap %d0', lambda x: ((x << 16) | (x >> 16)) & MASK
    for width, suffix in ((8,'b'),(16,'w'),(32,'l')):
        mask=(1 << width)-1
        yield f'clr.{suffix} %d0', lambda x,m=mask: x & (MASK ^ m)
        yield f'not.{suffix} %d0', lambda x,m=mask: x ^ m
        yield f'eor.{suffix} %d0,%d0', lambda x,m=mask: x & (MASK ^ m)
        for count in range(1,9):
            def rol(x,w=width,n=count,m=mask):
                low=x&m
                return (x & (MASK ^ m)) | (((low << n) | (low >> (w-n))) & m)
            def ror(x,w=width,n=count,m=mask):
                low=x&m
                return (x & (MASK ^ m)) | (((low >> n) | (low << (w-n))) & m)
            yield f'rol.{suffix} #{count},%d0', rol
            yield f'ror.{suffix} #{count},%d0', ror
        # Register-count rotates also have two-byte encodings. The original
        # destination supplies the count when source and destination coincide.
        def rol_self(x,w=width,m=mask):
            n=(x&63)%w;low=x&m
            return (x & (MASK ^ m)) | (((low << n) | (low >> (w-n))) & m)
        def ror_self(x,w=width,m=mask):
            n=(x&63)%w;low=x&m
            return (x & (MASK ^ m)) | (((low >> n) | (low << (w-n))) & m)
        yield f'rol.{suffix} %d0,%d0', rol_self
        yield f'ror.{suffix} %d0,%d0', ror_self
    yield 'ext.w %d0', lambda x: (x & 0xffff0000) | (signed(x,8) & 0xffff)
    yield 'ext.l %d0', lambda x: signed(x,16) & MASK
    yield 'tas %d0', lambda x: x | 0x80
    yield 'bchg %d0,%d0', lambda x: x ^ (1 << (x&31))
    yield 'bset %d0,%d0', lambda x: x | (1 << (x&31))
    yield 'bclr %d0,%d0', lambda x: x & (MASK ^ (1 << (x&31)))
    yield 'mulu.w %d0,%d0', lambda x: (x & 0xffff)**2
    yield 'muls.w %d0,%d0', lambda x: signed(x,16)**2
    # All Scc inputs are known after MOVEQ (C=V=0, N/Z follow the seed).
    conditions={'t':lambda n,z:True,'f':lambda n,z:False,
                'hi':lambda n,z:not z,'ls':lambda n,z:z,
                'cc':lambda n,z:True,'cs':lambda n,z:False,
                'ne':lambda n,z:not z,'eq':lambda n,z:z,
                'vc':lambda n,z:True,'vs':lambda n,z:False,
                'pl':lambda n,z:not n,'mi':lambda n,z:n,
                'ge':lambda n,z:not n,'lt':lambda n,z:n,
                'gt':lambda n,z:not n and not z,'le':lambda n,z:n or z}
    for cc,condition in conditions.items():
        yield f's{cc} %d0', lambda x,c=condition: (x & 0xffffff00) | (255 if c(signed(x)<0,x==0) else 0)
    # DIV by zero traps; nonzero self DIVS is 1, self DIVU is 1 or overflows
    # without changing the destination. Neither adds a far constant. AND/OR,
    # MOVE to self, BTST, EXG to self and NOP likewise add no useful constants.


def candidates():
    return [(seed,op,model(seed & MASK) & MASK)
            for seed in range(-128,128) for op,model in transforms()]


def verify(cases):
    with tempfile.TemporaryDirectory(prefix='os3k-address-audit-') as temp:
        root=Path(temp);source=root/'audit.s';obj=root/'audit.o';exe=root/'audit'
        lines=['.text','.globl _start','_start:']
        for number,(seed,op,value) in enumerate(cases):
            for x in (0,16):
                label=f'case_{number}_{x}'
                lines += [f'move.l #{number},%d2', f'move.w #{x},%ccr',
                          label+':',f'moveq #{seed},%d0',op,label+'_end:',
                          'move.w %sr,%d1','and.l #16,%d1',f'cmp.l #{x},%d1',
                          'jne audit_fail',f'cmp.l #0x{value:08x},%d0','jne audit_fail']
        address_cases=[('lea (0xffff).w,%a0',4,'0xffffffff'),
                       ('lea 0xffff,%a0',6,'65535'),
                       ('movea.w #0xffff,%a0',4,'0xffffffff'),
                       ('movea.l #0xffff,%a0',6,'65535'),
                       ('suba.l %a0,%a0',2,'0'),
                       ('movea.l #0x12340000,%a0',6,'0x12340000'),
                       ('lea 32767(%a5),%a0\nadda.w #32767,%a0',8,'0x10fffe'),
                       ('lea 32767(%a5),%a0\naddq.l #1,%a0',6,'0x108000')]
        lines += ['movea.l #0x100000,%a5']
        for n,(ops,size,value) in enumerate(address_cases):
            for flags in range(32):
                label=f'address_{n}_{flags}'
                lines += [f'move.w #{flags},%ccr',label+':',ops,label+'_end:',
                          'move.w %sr,%d1','and.l #31,%d1',f'cmp.l #{flags},%d1',
                          'jne audit_fail',f'cmpa.l #{value},%a0','jne audit_fail']
        lines += ['moveq #0,%d1','bra audit_exit','audit_fail:',
                  'move.l %d2,failure','moveq #4,%d0','moveq #2,%d1',
                  'move.l #failure,%d2','moveq #4,%d3','trap #0',
                  'moveq #1,%d1','audit_exit:','moveq #1,%d0','trap #0',
                  '.data','failure: .long 0']
        source.write_text('\n'.join(lines)+'\n')
        subprocess.run(['m68k-linux-gnu-as','-m68000',str(source),'-o',str(obj)],check=True)
        image=ELFFile(BytesIO(obj.read_bytes()))
        symbols={s.name:s['st_value'] for s in image.get_section_by_name('.symtab').iter_symbols()}
        for n in range(len(cases)):
            for x in (0,16):
                label=f'case_{n}_{x}'
                assert symbols[label+'_end']-symbols[label]==4,(cases[n],'not four bytes')
        for n,(_,size,_) in enumerate(address_cases):
            for flags in range(32):
                label=f'address_{n}_{flags}'
                assert symbols[label+'_end']-symbols[label]==size,(label,'wrong size')
        illegal=['lea 300(%pc,%a0.l),%a0','lea 300(%a5,%a0.l),%a0',
                 'lea (0,%pc,%a0.l*2),%a0','lsl.l #8,%a0','swap %a0','moveq #0,%a0','andi.l #65535,%a0']
        for instruction in illegal:
            invalid=root/'invalid.s';invalid.write_text('.text\n'+instruction+'\n')
            result=subprocess.run(['m68k-linux-gnu-as','-m68000',str(invalid),'-o',str(root/'invalid.o')],capture_output=True)
            assert result.returncode,(instruction,'unexpectedly accepted on 68000')
        subprocess.run(['m68k-linux-gnu-ld','-static',str(obj),'-o',str(exe)],check=True)
        p=subprocess.run(['qemu-m68k','-cpu','m68000',str(exe)],capture_output=True,timeout=120)
        if p.returncode:
            case=struct.unpack('>I',p.stderr[:4])[0] if len(p.stderr)>=4 else None
            raise AssertionError((p.returncode,case,cases[case] if case is not None else p.stderr))
    print(f'PASS {len(cases)} four-byte builders: exact GAS sizes and QEMU values/X for both X inputs')
    print('PASS absolute-word/long, sign extension, zeroing, split and quick forms: all 32 CCR states; seven illegal-form rejections')


def scan(root,cases):
    constants={}
    for seed,op,value in cases:
        # Favor elementary operations over multiply when multiple recipes match.
        cost=100 if op.startswith('mul') else 0
        key=signed(value)
        if key not in constants or cost < constants[key][0]: constants[key]=(cost,seed,op)
    ordered=sorted(constants)
    def best(desired):
        i=bisect_left(ordered,desired-127);recipes=[]
        while i<len(ordered) and ordered[i]<=desired+128:
            value=ordered[i];cost,seed,builder=constants[value]
            displacement=desired-value
            if -128<=displacement<=127: recipes.append((cost,abs(displacement),seed,builder,displacement))
            i+=1
        return min(recipes) if recipes else None
    found=[];total_calls=0;total_addresses=0;total_quick=0
    paths=sorted(root.glob('applets/**/build/**/*.elf'))
    if not paths: raise FileNotFoundError(f'No applet ELFs under {root}')
    for path in paths:
        image=ELFFile(BytesIO(path.read_bytes()));rom=image.get_section_by_name('.rom')
        if not rom: continue
        data=rom.data();base=rom['sh_addr']
        symbols=list(image.get_section_by_name('.symtab').iter_symbols())
        offsets=set()
        for sym in symbols:
            if sym['st_info']['type']=='STT_FUNC' and sym['st_size']:
                start=sym['st_value']-base
                if start>=0: offsets.update(range(start,min(len(data)-9,start+sym['st_size']-9),2))
        hits=[];call_hits=[];address_hits=[];indexed=0;calls=0;quick_hits=[]
        for at in sorted(offsets):
            first=struct.unpack_from('>H',data,at)[0]
            # Address-only signed-word splits can occasionally use a two-byte
            # ADDQ/SUBQ in place of four-byte ADDA.W, just beyond word reach.
            if first & 0xf1ff in (0x41fa,0x41ed):
                nxt=struct.unpack_from('>H',data,at+4)[0]
                reg=(first>>9)&7
                if first & 0xf1ff==0x41fa and nxt==(0xd1fc|(reg<<9)):
                    d=struct.unpack_from('>h',data,at+2)[0]+struct.unpack_from('>i',data,at+6)[0]
                    recipe=best(signed(d-4))
                    if recipe: address_hits.append((base+at,recipe))
                if nxt==(0xd0fc|(reg<<9)):
                    d=struct.unpack_from('>h',data,at+2)[0]+struct.unpack_from('>h',data,at+6)[0]
                    if 32768<=d<=32775 or -32776<=d<=-32769: quick_hits.append(base+at)
            if first & 0xf1ff != 0x207c: continue
            reg=(first>>9)&7
            delta=struct.unpack_from('>I',data,at+2)[0]
            op,ext=struct.unpack_from('>HH',data,at+6)
            if ext != 0x8800 | (reg<<12): continue
            # Only full long data-register loads can consume their own output
            # as a temporary without an extra clobber or partial-register loss.
            load=op>>12==2 and (op>>6)&7==0 and op&63 in (0x3b,0x35)
            call=op in (0x4ebb,0x4efb,0x4eb5,0x4ef5)
            if not load and not call: continue
            if load: indexed+=1
            else: calls+=1
            desired=signed(delta+(2 if op&63==0x3b else 0))
            recipe=best(desired)
            if recipe: (hits if load else call_hits).append((base+at,recipe))
        print(f'{path.relative_to(root)}: {indexed} general indexed long loads; {len(hits)} sparse eight-byte candidates ({2*len(hits)} potential bytes)')
        print(f'  {calls} indexed calls; {len(call_hits)} sparse candidates requiring a new D-register/CCR certificate')
        print(f'  {len(address_hits)} sparse ROM address candidates requiring a new D-register/CCR certificate')
        total_calls+=len(call_hits);total_addresses+=len(address_hits);total_quick+=len(quick_hits)
        print(f'  {len(quick_hits)} address split candidates for six-byte LEA + ADDQ/SUBQ')
        found.extend(hits)
        for address,(_,_,seed,builder,displacement) in (hits+call_hits)[:3]:
            print(f'  {address:#x}: moveq #{seed},Dn; {builder}; indexed operation {displacement}(base,Dn.L)')
    print(f'Potential sparse-call sites: {total_calls}; sparse-address sites: {total_addresses}; quick sites: {total_quick}')
    print(f'Potential sparse-load savings: {2*len(found)} bytes before layout iteration; not an exact rebuilt size')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts',type=Path)
    parser.add_argument('--skip-qemu',action='store_true')
    parser.add_argument('--cheap-only',action='store_true',
                        help='exclude multiply and all rotate recipes; a bounded-work filter, not a cycle benchmark')
    args=parser.parse_args();cases=candidates()
    if args.cheap_only:
        cases=[case for case in cases if not case[1].startswith(('mul','rol.','ror.'))]
    print(f'{len(cases)} recipes; {len({x[2] for x in cases})} distinct constants')
    if not args.skip_qemu: verify(cases)
    if args.artifacts: scan(args.artifacts,cases)


if __name__=='__main__': main()
