"""Tie published bytes to recovered symbols and enumerate alignment candidates.

This is a static triage pass, not an all-input pointer-alignment proof.
Embedded switch data is recorded separately rather than called executable code.
"""
import hashlib,json,re,shutil,struct,subprocess
from pathlib import Path
from elftools.elf.elffile import ELFFile
HERE=Path(__file__).resolve().parent
BUILD=Path('/tmp/alphasmart-v03-audit/applets')
rows=[]
def sha(b):return hashlib.sha256(b).hexdigest()
for image in sorted((HERE/'images').glob('*.OS3KApp')):
    rebuilt=next(BUILD.glob('*/'+image.name))
    if image.name.startswith('MicroPython-'):
        level=image.stem.split('-')[1];elf=BUILD/'MicroPython'/('build-'+level)/'MicroPython.elf'
    else:elf=rebuilt.with_suffix('.elf')
    assert image.read_bytes()==rebuilt.read_bytes(),image
    dest=HERE/'symbols'/elf.parent.name/(image.stem+'.elf');dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(elf,dest)
    with elf.open('rb')as f:
        e=ELFFile(f);syms=e.get_section_by_name('.symtab')
        functions=[dict(name=s.name,start=s['st_value'],size=s['st_size'])for s in syms.iter_symbols()if s['st_info']['type']=='STT_FUNC' and s['st_size']]
        rom=e.get_section_by_name('.rom');romaddr=rom['sh_addr'];rombytes=rom.data()
    disasm=subprocess.check_output(['m68k-linux-gnu-objdump','-d',str(elf)],text=True)
    disasm_path=HERE/'disassembly'/(image.stem+'.txt');disasm_path.parent.mkdir(exist_ok=True);disasm_path.write_text(disasm)
    instructions=[]
    for line in disasm.splitlines():
        m=re.match(r'\s*([0-9a-f]+):\s+((?:[0-9a-f]{4} )+)\s*([^\s]+)\s*(.*)',line)
        if m:instructions.append(dict(pc=int(m[1],16),mnemonic=m[3],operands=m[4],line=line.strip()))
    tables=[]
    for i,item in enumerate(instructions):
        m=re.search(r'%pc@\(([0-9a-f]+) [^,]*,%d\d:w\)$',item['operands'])
        if item['mnemonic']!='jmp' or not m:continue
        start=int(m[1],16)
        history=instructions[max(0,i-16):i]
        bounds=[]
        for n,prior in enumerate(history):
            c=re.match(r'#(\d+),%d\d$',prior['operands'])
            if prior['mnemonic'] in ('cmpib','cmpiw','cmpil') and c:bounds.append(int(c[1]))
            c=re.match(r'(%d\d),(%d\d)$',prior['operands'])
            if prior['mnemonic']=='cmpl' and c:
                for earlier in reversed(history[:n]):
                    q=re.match(r'#(\d+),'+c[2]+'$',earlier['operands'])
                    if earlier['mnemonic']=='moveq' and q:
                        bounds.append(int(q[1]));break
        if not bounds or bounds[-1]>4096:continue
        count=bounds[-1]+1;data=rombytes[start-romaddr:start-romaddr+2*count]
        if len(data)!=2*count:continue
        targets=[start+x[0]for x in struct.iter_unpack('>h',data)]
        fn=next((f for f in functions if f['start']<=item['pc']<f['start']+f['size']),None)
        if not fn or not all(fn['start']<=t<fn['start']+fn['size'] and t%2==0 for t in targets):continue
        tables.append(dict(start=start,end=start+2*count,targets=targets))
    candidates=[];wide_count=0;decoded=0
    for ins in instructions:
        pc=ins['pc'];fn=next((f for f in functions if f['start']<=pc<f['start']+f['size']),None)
        if not fn or any(t['start']<=pc<t['end']for t in tables):continue
        decoded+=1
        if not ins['mnemonic'].endswith(('w','l')) or '@'not in ins['operands']:continue
        wide_count+=1
        # Includes byte/long arithmetic with word displacements; width comes
        # from the mnemonic, never from the extension/displacement length.
        odd=[int(x)for x in re.findall(r'%(?:a[0-7]|sp|fp)@\((-?\d+)(?:\)|,)',ins['operands'])if int(x)%2]
        if odd:candidates.append(dict(function=fn['name'],**ins,odd_displacements=odd))
    row=dict(image=image.name,bytes=image.stat().st_size,sha256=sha(image.read_bytes()),reconstructed_exact=True,elf=str(dest.relative_to(HERE)),elf_sha256=sha(dest.read_bytes()),functions=len(functions),linear_decoded_function_instructions=decoded,wide_memory_candidates=wide_count,switch_tables=tables,odd_displacement_candidates=candidates)
    rows.append(row);print(image.name,'EXACT',len(functions),'functions',wide_count,'wide memory candidates',len(candidates),'odd displacements')
(HERE/'static-results.json').write_text(json.dumps(dict(status='triage-complete',scope='byte-exact images, recovered function ranges, switch-table exclusion; not an all-input proof',images=rows),indent=2)+'\n')
