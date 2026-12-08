#!/usr/bin/env python3
"""Replay reproducible GtkSourceView transactions through BetaWriter's real editor."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
from PIL import Image,ImageChops
from check import prepare_session
from neo_reader import FONT
from screen_bitmap import compare
from writer_history import split,validate_source

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
WORKSPACE=REPO.parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--specs',type=Path)
parser.add_argument('--count',type=int,default=1000)
parser.add_argument('--carry-history',action='store_true')
parser.add_argument('--offset',type=int,default=0)
parser.add_argument('--seed',type=int,default=20261203)
parser.add_argument('--build',type=Path,required=True)
args=parser.parse_args()
out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
rng=random.Random(args.seed)
# Same position bias and edit/undo/redo structure as the original fast-check
# corpus. Exclude '-' because the production smart-dash feature intentionally
# differs from GtkSourceView; Markdown formatting itself remains enabled.
alphabet='ab huxy.*_`#9'
def action(walk=False):
    return dict(kind=rng.randrange(5) if walk else rng.randint(1,3),pos=rng.randrange(1001),n=rng.randint(1,3),text=''.join(rng.choice(alphabet)for _ in range(rng.randint(1,3))))
oracle=subprocess.Popen(['/usr/bin/python3',str(HERE/'editor-fuzz/gtk-oracle.py')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
cases=[]
specs=json.loads(args.specs.read_text())['cases']if args.specs else None
try:
    for index in range(len(specs)if specs else args.offset+args.count):
        spec=specs[index]['spec']if specs else dict(edits=[action()for _ in range(rng.randint(2,5))],walk=[action(True)for _ in range(rng.randrange(6))])
        oracle.stdin.write(json.dumps(spec)+'\n');oracle.stdin.flush()
        result=json.loads(oracle.stdout.readline());assert result['ok'],result
        if index>=args.offset:cases.append(dict(spec=spec,steps=result['steps']))
finally:
    oracle.stdin.close();oracle.wait(timeout=30)
(out/'cases.json').write_text(json.dumps(dict(seed=args.seed,reference='GtkSourceView 4',cases=cases)))
font=REPO/'fonts/build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.OS3KApp'
image=args.build.resolve()/'BetaWriter.OS3KApp'
prepare_session(out,WORKSPACE/'Ghidra/Alphasmart Neo/SmartApplets','extra',WORKSPACE/'mame/mame',images=[image,font])
elf=args.build.resolve()/'BetaWriter.elf';shutil.copyfile(elf,out/elf.name)
symbols={line.split()[2]:int(line.split()[0],16)&0x7fffffff for line in subprocess.check_output(['m68k-linux-gnu-nm',str(elf)],text=True).splitlines()if len(line.split())==3}
def selected(case):
    history=[];current=0;selection=False
    for step in case['steps']:
        kind=step['kind']
        if kind==0:history=[];current=0;selection=False
        elif kind in (1,2,5):history=history[:current]+[kind==5];current+=1;selection=False
        elif kind==3 and current:current-=1;selection=history[current]
        elif kind==4 and current<len(history):current+=1;selection=False
    return selection
eligible=[i for i,c in enumerate(cases,1)if not selected(c)]
samples={min(eligible,key=lambda n:abs(n-target))for target in [1,2,3,len(cases)//2+1,len(cases)]}if eligible else set()
glyphs=Image.open(FONT).convert('L')
for index,case in enumerate(cases,1):
    batch=bytearray()
    for step in case['steps']:
        text=step['text'].encode('ascii');payload=step['payload'].encode('ascii')
        batch+=struct.pack('>BHHBBHH',step['kind'],step['pos'],int(args.carry_history)if step['kind']==0 else step['n'],len(payload),len(text),step['caret'],step['caret']*6)+payload+text
    assert len(batch)<2048
    (out/f'batch-{index}.bin').write_bytes(batch)
    if index in samples:
        expected=Image.new('L',(264,65),255)
        for column,character in enumerate(case['steps'][-1]['text']):expected.paste(glyphs.crop((ord(character)*6,0,ord(character)*6+6,8)),(column*6,0))
        expected.save(out/f'expected-{index}.png')
config=dict(directory=str(out),lcd_module=str(HERE/'NeoLCD.lua'),count=len(cases),batch_offset=symbols['HistoryTestBatch'],probe_offset=symbols['g_writer_magic'],fuzz_offset=symbols['g_fuzz'],got_size=symbols['__os3k_got_size'],workspace_offset=symbols['g_workspaces'])
script='\n'.join('local '+key+'='+json.dumps(value)for key,value in config.items())+'\nlocal sample_cases={'+','.join('['+str(i)+']=true'for i in sorted(samples))+'}\n'+(HERE/'WriterHistoryFuzz.lua').read_text()
(out/'run.lua').write_text(script)
with (out/'mame.log').open('w')as log:
    subprocess.run([str(WORKSPACE/'mame/mame'),'asneo','-rompath',str(out/'roms'),'-nvram_directory',str(out/'nvram'),'-cfg_directory',str(out/'cfg'),'-video','none','-sound','none','-nothrottle','-seconds_to_run','15000','-autoboot_delay','0','-autoboot_script',str(out/'run.lua'), '-noreadconfig'],stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},timeout=7200,check=True, cwd=out.resolve())
log=(out/'mame.log').read_text();assert f'PASS guest fuzz {len(cases)}'in log and 'FAIL 'not in log,log[-3000:]
reports=[json.loads(line)for line in (out/'steps.jsonl').read_text().splitlines()]
assert len(reports)==len(cases)
for report,case in zip(reports,cases):assert report['error']==0 and report['steps']==len(case['steps']),report
with (out/'records.bin').open('rb')as records:
    for index,case in enumerate(cases,1):
        number,length=struct.unpack('>II',records.read(8));assert number==index
        editor=records.read(94);data=records.read(length)
        assert bool(int.from_bytes(editor[54:56],'big'))==selected(case)
        gap_start=int.from_bytes(editor[40:44],'big');gap_end=int.from_bytes(editor[44:48],'big')
        assert 0<=gap_start<gap_end<=length and set(data[gap_start:gap_end])=={0xa7}
        body,root=split(data);text=bytearray();offset=0;caret=None;raw_caret=int.from_bytes(editor[36:40],'big')
        while offset<len(body):
            if caret is None and offset>=raw_caret:caret=len(text)
            c=body[offset]
            if c in (0xa7,0x8f):offset+=1;continue
            if c in (0xb1,0xb2):assert body[offset+2]==c;offset+=3;continue
            if c==0xb0:assert body[offset+2]==c;c=body[offset+1];offset+=3
            else:offset+=1
            text.append(32 if c==0x81 else c)
        assert text.decode('ascii')==case['steps'][-1]['text'],index
        assert (len(text)if caret is None else caret)==case['steps'][-1]['caret'],index
        validate_source(text.decode('ascii'),root)
    assert not records.read(1)
for index in samples:compare([out/f'screen-{index}.lcd.json'],out/f'expected-{index}.png',out/f'bitmap-{index}',screen_size=(264,65))
summary=dict(seed=args.seed,offset=args.offset,carry_history=args.carry_history,cases=len(cases),transitions=sum(len(c['steps'])for c in cases),exact_bitmaps=len(samples),reference='GtkSourceView 4; production Markdown path enabled')
(out/'results.json').write_text(json.dumps(summary)+'\n');print('PASS Writer journal fuzz',summary)
