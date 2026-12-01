#!/usr/bin/env python3
"""Decode raw linked bytes, avoiding provenance symbols inside EA extensions."""
import json,subprocess
from pathlib import Path
from sites import HERE,ART,image_info,read_bytes
rows=json.loads((HERE/'sites.json').read_text());out=[]
for row in rows:
    choices=[]
    for kind,key in [('operand','rtl_only_folds'),('push','additional_address_push_folds'),('scratch','rtl_only_scratch')]:
        if row[key]:choices.append((kind,row[key][0]))
    for kind,site in choices:
        blocks={};encoded={}
        for mode in ['off','on']:
            elf=ART/mode/row['image'];values,functions,sections=image_info(elf);address=values[site['label']]
            data=read_bytes(sections,address,16)
            binary=HERE/'build/examples'/(row['image'].replace('/','-')+'-'+kind+'-'+mode+'.bin');binary.parent.mkdir(exist_ok=True);binary.write_bytes(data)
            blocks[mode]=subprocess.check_output(['m68k-linux-gnu-objdump','-D','-b','binary','-m','m68k:68000','--adjust-vma='+str(address),str(binary)],text=True)
            encoded[mode]=dict(address=address,hex=data.hex())
        out.append(dict(image=row['image'],kind=kind,site=site,bytes=encoded,disassembly=blocks))
(HERE/'examples.json').write_text(json.dumps(out,indent=2)+'\n')
print('Decoded',len(out),'before/after examples')
