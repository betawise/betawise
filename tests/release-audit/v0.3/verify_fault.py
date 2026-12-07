"""Verify the address-error frame against the shipped instruction and placement."""
import argparse,hashlib,json,sys
from pathlib import Path
from elftools.elf.elffile import ELFFile
HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
sys.path.insert(0,str(REPO/'tests/mame/asneo'))
from neo_reader import stable_read
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--fault-run',type=Path,default=HERE/'runtime-rgb565-odd')
parser.add_argument('--controls',type=Path,default=HERE/'runtime-byte-buffers')
args=parser.parse_args()
out=args.fault_run
records=[json.loads(x)for x in (out/'address-errors.jsonl').read_text().splitlines()]
assert len(records)==1
r=records[0];assert r['vector']==3 and r['instruction']==0x3030
images=HERE/'images';image=images/'MicroPython-extra.OS3KApp'
base=0x400000+0x70000+(REPO.parent/'Ghidra/Alphasmart Neo/SmartApplets/alphawordplus.os3kapp').stat().st_size+(images/'HelloWorld.OS3KApp').stat().st_size
pc=r['stacked_pc']-2;offset=pc-base
code=image.read_bytes()[offset:offset+4]
assert code==bytes.fromhex('30300800') # move.w (a0,d0.l),d0
assert r['fault_address']==((r['a0']+r['d0'])&0xffffffff)
assert r['fault_address']%2==1
elf=HERE/'symbols/build-extra/MicroPython-extra.elf'
with elf.open('rb')as f:
    e=ELFFile(f);fn=next(s for s in e.get_section_by_name('.symtab').iter_symbols()if s.name=='rgb565_getpixel')
    assert fn['st_value']<=offset<fn['st_value']+fn['st_size']
reading,selected=stable_read([out/'terminal/checkpoint-01.lcd.json'])
assert '64'in reading.text.splitlines()
controls=json.loads((args.controls/'terminal/results.json').read_text());assert len(controls)==6
report=dict(status='confirmed-address-error',image_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),image_base=base,instruction_address=pc,image_offset=offset,function=fn.name,instruction_bytes=code.hex(),instruction='move.w (a0,d0.l),d0',exception=r,baseline_checks=6,offset_memoryview_capture=str(selected),offset_memoryview_text=reading.text,causality='unchecked typed uint16_t buffer access; not a consequence of Ubuntu strict-alignment setting')
(HERE/'alignment-finding.json').write_text(json.dumps(report,indent=2)+'\n')
print('CONFIRMED rgb565_getpixel: odd word read',hex(r['fault_address']),'at shipped image offset',hex(offset))
