#!/usr/bin/env python3
"""Read-only island estimates for native images; never rewrites target code.

Decode only compiler-group R_68K_NONE sites whose final encoding proves an
8/10-byte relative call/jump. Reuse the production Python network planner with
native per-site savings, no GOT/RAM credit, and function-boundary locations.
Results use fixed input geometry: not a rebuilt or range-validated image size.
"""
import argparse
from collections import defaultdict,Counter
from io import BytesIO
import json
from pathlib import Path
import struct
import sys
from elftools.elf.elffile import ELFFile

OPAQUE=set()
HERE=Path(__file__).resolve().parents[1]
SDK=HERE.parents[2]
sys.path.insert(0,str(SDK/'tools'))
import pc_islands


def s16(data,at):return struct.unpack_from('>h',data,at)[0]
def u16(data,at):return struct.unpack_from('>H',data,at)[0]
def s32(data,at):return struct.unpack_from('>i',data,at)[0]


def read(path):
    image=ELFFile(BytesIO(path.read_bytes()));rom=image.get_section_by_name('.rom')
    data=rom.data();base=rom['sh_addr'];end=base+len(data)
    syms=list(image.get_section_by_name('.symtab').iter_symbols())
    names={s['st_value']:s.name for s in syms if s.name and s['st_info']['type']=='STT_FUNC'}
    boundaries=sorted({s['st_value'] for s in syms if s['st_info']['type']=='STT_FUNC' and s['st_size']
                       and base<=s['st_value']<end}
                      | {s['st_value']+s['st_size'] for s in syms if s['st_info']['type']=='STT_FUNC' and s['st_size']
                         and base<s['st_value']+s['st_size']<end})
    sites=set()
    for section in image.iter_sections():
        if section['sh_type']=='SHT_RELA':
            sites.update(r['r_offset'] for r in section.iter_relocations()
                         if r['r_info_type']==0 and base<=r['r_offset']<end)
    calls=[];addresses=[];unfused=Counter();padded=0
    for source in sorted(sites):
        at=source-base
        if at+8>len(data):continue
        first=u16(data,at);reg=(first>>9)&7
        length=0;target=None;tail=False
        if first&0xf1ff==0x207c and at+10<=len(data) and u16(data,at+8)==0x8800|(reg<<12):
            op=u16(data,at+6)
            if op in (0x4ebb,0x4efb):
                length=10;target=(source+8+s32(data,at+2))&0xffffffff;tail=op==0x4efb
        elif first&0xf1ff==0x41fa:
            op=u16(data,at+4)
            if op==(0xd1fc|(reg<<9)) and at+10<=len(data):
                address=(source+2+s16(data,at+2)+s32(data,at+6))&0xffffffff
                if base<=address<end:addresses.append(dict(source=source,pc=source+2,target=address))
            if op in (0x4ea8|reg,0x4ee8|reg):
                length=8;target=source+2+s16(data,at+2)+s16(data,at+6);tail=op==(0x4ee8|reg)
            elif op==(0xd1fc|(reg<<9)) and at+12<=len(data) and u16(data,at+10) in (0x4e90|reg,0x4ed0|reg):
                unfused['12-byte materialize-then-call']+=1;unfused[f'A{reg} target register']+=1
            elif op==(0xd0fc|(reg<<9)) and at+10<=len(data) and u16(data,at+8) in (0x4e90|reg,0x4ed0|reg):
                unfused['10-byte materialize-then-call']+=1;unfused[f'A{reg} target register']+=1
            elif u16(data,at+4) in (0x4e90|reg,0x4ed0|reg):
                unfused['6-byte materialize-then-call']+=1;unfused[f'A{reg} target register']+=1
        if not length or not base<=target<end or target&1:continue
        # Fixed-footprint opaque groups cannot earn instruction-byte savings.
        # A following NOP is a conservative indicator; a genuine following
        # standalone NOP can make this exclude an otherwise useful site.
        if at+length+2<=len(data) and u16(data,at+length)==0x4e71:
            padded+=1;continue
        calls.append(dict(pc=source+2,target=target,site={'call_saved':length-4},
                          source=source,length=length,tail=tail,name=names.get(target,hex(target))))
    values={s.name:s['st_value'] for s in syms}
    return calls,boundaries,unfused,padded,values,addresses,syms,data,base


def estimate(path,depths):
    calls,positions,unfused,padded,values,addresses,syms,data,base=read(path)
    boundaries=[dict(address=x,padding=0) for x in positions]
    adjacency=pc_islands._adjacency(boundaries,512)
    groups=defaultdict(list)
    for c in calls:groups[c['target']].append(c)
    # Relative ROM pool: LEA entry(PC),An; ADDA.L (An),An = six code
    # bytes plus a shared four-byte target-entry word. Existing full address
    # groups take ten code bytes. The target and CCR effects are unchanged.
    pool=Counter();by_target=defaultdict(list)
    opaque=[]
    for sym in syms:
        if sym['st_info']['type']=='STT_FUNC' and sym['st_size'] and sym.name in OPAQUE:
            opaque.append((sym['st_value'],sym['st_value']+sym['st_size']))
    for a in addresses:
        if any(lo<=a['source']<hi for lo,hi in opaque):pool['opaque_excluded']+=1;continue
        by_target[a['target']].append(a['pc']);pool['sites']+=1
    for target,pcs in by_target.items():
        remaining=set(range(len(pcs)))
        while remaining:
            choices=[]
            for at in positions:
                covered={i for i in remaining if -32768+512<=at-pcs[i]<=32767-512}
                if len(covered)>1:choices.append((len(covered),-sum(abs(at-pcs[i]) for i in covered),-at,covered))
            if not choices:break
            count,_,_,covered=max(choices,key=lambda x:x[:3])
            pool['entries']+=1;pool['covered']+=count;pool['net_bytes']+=4*count-4
            remaining-=covered
    result=dict(image=str(path),rom=values['__os3k_rom_size'],sites=len(calls),
                gross_ceiling=sum(c['length']-4 for c in calls),padded_excluded=padded,
                lengths=dict(Counter(c['length'] for c in calls)),unfused=dict(unfused),relative_pool=dict(pool),plans={})
    for depth in depths:
        totals=Counter()
        for target,group in sorted(groups.items()):
            plan=pc_islands._network_candidates(group,True,boundaries,adjacency,512,0,depth)
            if not plan:continue
            totals['net_bytes']+=plan['rom'];totals['islands']+=len(plan['parents'])
            totals['calls']+=len(plan['assignments']);totals['targets']+=1
            totals['extra_hops']+=sum(plan['depths'][i] for i in plan['assignments'].values())
        result['plans'][str(depth)]=dict(totals)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts',type=Path,required=True)
    parser.add_argument('--depths',type=int,nargs='+',default=[2,8])
    parser.add_argument('--output',type=Path)
    parser.add_argument('--objects',type=Path,help='compiled source tree for opaque-function exclusions')
    args=parser.parse_args();rows=[]
    if args.objects:
        for path in args.objects.rglob('*.o'):
            try:
                e=ELFFile(BytesIO(path.read_bytes()));meta=e.get_section_by_name('.os3k.opaque')
                if not meta:continue
                index=e.get_section_index('.os3k.opaque')
                for relsec in e.iter_sections():
                    if relsec['sh_type']!='SHT_RELA' or relsec['sh_info']!=index:continue
                    table=e.get_section(relsec['sh_link'])
                    for rel in relsec.iter_relocations():
                        sym=table.get_symbol(rel['r_info_sym']);name=sym.name
                        if sym['st_info']['type']=='STT_SECTION':
                            sec=e.get_section(sym['st_shndx']);name=sec.name.removeprefix('.text.')
                        OPAQUE.add(name)
            except (ValueError,KeyError):continue
    for path in sorted(args.artifacts.glob('applets/**/build/**/*.elf')):
        row=estimate(path,args.depths);row['image']=str(path.relative_to(args.artifacts));rows.append(row)
        print(json.dumps(row),flush=True)
    if not rows:raise FileNotFoundError(args.artifacts)
    if args.output:args.output.write_text(json.dumps(rows,indent=2)+'\n')


if __name__=='__main__':main()
