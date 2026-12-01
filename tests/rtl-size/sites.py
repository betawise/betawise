#!/usr/bin/env python3
"""Attribute final live transformations to the saved RTL/assembly proofs."""
import gzip,json,struct,subprocess
from pathlib import Path
from elftools.elf.elffile import ELFFile
HERE=Path(__file__).resolve().parent
ART=HERE/'build/artifacts';WORK=HERE/'build/source'

def image_info(path):
    with path.open('rb')as f:
        e=ELFFile(f);symbols=list(e.get_section_by_name('.symtab').iter_symbols())
        values={s.name:s['st_value']for s in symbols}
        funcs=[(s['st_value'],s['st_value']+s['st_size'],s.name)for s in symbols if s['st_info']['type']=='STT_FUNC'and s['st_size']]
        sections=[(s['sh_addr'],s.data())for s in e.iter_sections()if s['sh_flags']&2 and s['sh_type']!='SHT_NOBITS']
    return values,funcs,sections

def read_bytes(sections,addr,n=16):
    for start,data in sections:
        if start<=addr<start+len(data):return data[addr-start:addr-start+n]
    return b''

def selected(mode,row,records):
    path=ART/mode/row['image'];values,funcs,sections=image_info(path)
    folds={};pushes={}
    for record in records.values():
        for site in record['sites']:
            label=site['label']
            if label not in values:continue
            address=values[label]
            function=next((name for a,b,name in funcs if a<=address<b),None)
            details=dict(label=label,object=str(Path(record['object']).relative_to(WORK)),target=site['target'],register=site.get('register'),function=function,address=address,original=site.get('original',''),bytes_at_site=read_bytes(sections,address).hex())
            if site.get('fold') and label+'__ea'in values:
                folds[label]=dict(details,proof=site['fold']['proof'],fold=site['fold'])
            if site.get('push_math') and read_bytes(sections,address,2)in [b'\x48\x7a',b'\x48\x6d']:
                pushes[label]=details
    # The authoritative cleanup report already filters discarded/fallback sites.
    report=json.loads(Path(str(path)+'.calls.json').read_text())
    cleanup=report.get('tst_cleanup',{});scratch={};all_scratch={}
    for site in cleanup.get('asm_liveness',{}).get('sites',[]):
        if site.get('scratch'):all_scratch[site['label']]=site
        if site.get('scratch') and site['proof'].get(site['scratch'])=='rtl-free':scratch[site['label']]=site
    return dict(folds=folds,pushes=pushes,scratch=scratch,all_scratch=all_scratch,cleanup=cleanup)

def main():
    comparison=json.loads((HERE/'results.json').read_text());records={}
    for mode in ['off','on']:
        with gzip.open(ART/mode/'records.json.gz','rt')as f:records[mode]=json.load(f)
    result=[]
    for row in comparison['images']:
        # Fonts deliberately bypass the PIC adapter and have no call report.
        if not Path(str(ART/'on'/row['image'])+'.calls.json').exists():continue
        x=selected('off',row,records['off']);y=selected('on',row,records['on'])
        rtl_folds=[v for v in y['folds'].values()if v['proof']=='rtl-dead-after']
        assert len(rtl_folds)==row['rtl_fold_proofs'],(row['image'],len(rtl_folds),row['rtl_fold_proofs'])
        assert len(y['scratch'])==row['rtl_stack_pairs']
        for site in rtl_folds:assert site['label']not in x['folds'],site
        extra_pushes=[v for label,v in y['pushes'].items()if label not in x['pushes']]
        a5x=x['cleanup'].get('a5_cleanup',{});a5y=y['cleanup'].get('a5_cleanup',{})
        entry=dict(image=row['image'],rtl_only_folds=rtl_folds,rtl_only_scratch=list(y['scratch'].values()),
            new_rtl_scratch=[v for k,v in y['scratch'].items()if k not in x['all_scratch']],
            already_optimized_rtl_scratch=[v for k,v in y['scratch'].items()if k in x['all_scratch']],
            additional_address_push_folds=extra_pushes,selected_push_folds=dict(off=len(x['pushes']),on=len(y['pushes'])),
            a5_delta={k:a5y.get(k,0)-a5x.get(k,0)for k in ['accepted_functions','removed_instructions','adjusted_offsets']})
        result.append(entry)
        print(row['image'],len(rtl_folds),'RTL folds',len(y['scratch']),'RTL scratch',len(extra_pushes),'additional pushes',entry['a5_delta'])
    (HERE/'sites.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
