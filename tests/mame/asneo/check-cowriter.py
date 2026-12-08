#!/usr/bin/env python3
"""Original AlphaWord plus CoWriter BetaWise: RAM/cursor and exact LCD checks."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image, ImageChops
from check import prepare_session
from screen_bitmap import compare

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
APP = ROOT / 'betawise/applets/CoWriterBetaWise'
RESEARCH = ROOT / 'betawise/research/markdown'
ap = argparse.ArgumentParser()
ap.add_argument('--app-source',type=Path,help='isolated applet source for mutation/replay tests')
ap.add_argument('--app-build', type=Path, help='test a prebuilt CoWriterBetaWise ELF/image pair unchanged')
ap.add_argument('--output', required=True, type=Path)
ap.add_argument('--case', choices=['hybrid-memory-rejection', 'native-tools-blocked', 'clear-recovery', 'find-hidden-gap', 'find-history', 'find-replace-blocked', 'minimal-caret', 'inline-caret', 'backspace-repeat', 'backspace-stress', 'backspace-phrase', 'viewport-wrap', 'viewport', 'context', 'markdown', 'punctuation', 'editing', 'navigation', 'lists', 'wrap', 'large', 'font-system', 'undo', 'pressure', 'memory', 'bench', 'reject', 'typing', 'replay-bytes'], default='markdown')
ap.add_argument('--history', choices=['none','journal','inline','hybrid'], default='journal')
ap.add_argument('--corpus',type=Path,help='Chromium-verified replay JSON; enables plain editing build')
ap.add_argument('--profile',action='store_true')
ap.add_argument('--optimized', action='store_true', help='exercise default optimizer and packaging')
ap.add_argument('--companion-disabled',action='store_true')
ap.add_argument('--history-budget',type=int,default=16384)
ap.add_argument('--sdk-lib',type=Path)
ap.add_argument('--font-image',type=Path)
ap.add_argument('--fuzz-build',action='store_true',help='retain test-only batched guest driver; implies plain mode')
ap.add_argument('--prepare-only', action='store_true')
a = ap.parse_args()
if a.case == 'reject' and a.history_budget != 256:
    ap.error('--case reject requires --history-budget 256 and a matching build')
if a.app_source: APP=a.app_source.resolve()
elif a.history in ('inline','hybrid'): APP=RESEARCH/'history-prototypes'
out = a.output.resolve()
out.mkdir(parents=True, exist_ok=False)
built=out/'build'
if a.app_build:
    if a.corpus or a.fuzz_build or a.profile:
        ap.error('--app-build cannot request corpus, fuzz or profile build changes')
    built.mkdir()
    for suffix in ('elf', 'OS3KApp'):
        shutil.copyfile(a.app_build/f'CoWriterBetaWise.{suffix}', built/f'CoWriterBetaWise.{suffix}')
if a.companion_disabled and a.history!='none': ap.error('--companion-disabled requires --history none')
sdk_lib=a.sdk_lib.resolve() if a.sdk_lib else ROOT/'betawise/os3k/build/libos3k.a'
with (out / 'build.log').open('w') as log:
    for command in [['make', '-C', str(APP), 'BUILD_DIR='+str(built), 'HISTORY='+a.history, 'HISTORY_TEST=1', 'PLAIN='+str(int(a.corpus is not None or a.fuzz_build)), 'FUZZ_TEST='+str(int(a.fuzz_build)), 'PROFILE='+str(int(a.profile)), 'HISTORY_BUDGET='+str(a.history_budget), 'OS3K_FIXUPS='+str(int(a.optimized)),'OS3K_LIB='+str(sdk_lib)], ['make', '-C', str(ROOT / 'betawise/fonts'), 'READER_FAMILY=Sans', 'READER_LINES=5', 'OS3K_FIXUPS=0']]:
        if a.app_build and str(APP) in command: continue
        if a.font_image and str(ROOT/'betawise/fonts') in command: continue
        subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
firmware = ROOT / 'Ghidra/Alphasmart Neo/SmartApplets'
mame = ROOT / 'mame/mame'
prepare_session(out, firmware, 'extra', mame)
font = a.font_image.resolve() if a.font_image else ROOT / 'betawise/fonts/build/BetaWiseSans-Small/BetaWiseSans-Small.OS3KApp'
images = [firmware / 'alphawordplus.os3kapp', font, built/'CoWriterBetaWise.OS3KApp']
(out/'sources').mkdir()
source_inputs=list(APP.glob('*.c'))+list(APP.glob('*.inc'))+[APP/'Makefile',Path(__file__),RESEARCH/'EditorHarness.lua',HERE/'NeoLCD.lua']
shutil.copyfile(sdk_lib,out/'sources/libos3k.a')
shutil.copyfile(ROOT/'betawise/os3k/os3k.lds',out/'sources/os3k.lds')
for p in source_inputs:
    shutil.copyfile(p,out/'sources'/p.name)
shutil.copyfile(built/'CoWriterBetaWise.elf',out/'CoWriterBetaWise.elf')
flash = bytearray((out / 'nvram/asneo/flashnv').read_bytes())
flash[0x70000:] = b'\xff' * (len(flash) - 0x70000)
offset = 0x70000
(out / 'artifacts').mkdir()
for image in images:
    data = image.read_bytes()
    flash[offset:offset+len(data)] = data
    offset += len(data)
    shutil.copyfile(image, out / 'artifacts' / image.name)
(out / 'nvram/asneo/flashnv').write_bytes(flash)
if a.prepare_only:
    print('Prepared CoWriter BetaWise:', out)
    sys.exit(0)

def typing(text):
    mapping = {' ': 'Space', '\n': 'Enter', '\r': 'Enter', '*': ['Left Shift', '8'], '_': ['Left Shift', 'Minus'],
               '#': ['Left Shift', '3'], '>': ['Left Shift', 'Period'], '+': ['Left Shift', 'Equals'],
               '-': 'Minus', '.': 'Period', ',': 'Comma', '`': 'Grave', '\\': 'Backslash',
               '"': ['Left Shift', 'Quote'], "'": 'Quote', ':': ['Left Shift', 'Semicolon'],
               '/': 'Slash', '@': ['Left Shift', '2'], '(': ['Left Shift', '9'], ')': ['Left Shift', '0']}
    return [mapping.get(c, ['Left Shift', c] if c.isupper() else c.upper()) for c in text]

def native(text):
    return text.encode('cp1252').decode('latin1')

checks = []
def check(name, keys, text, render=None, **kw):
    c = dict(name=name, keys=keys, command=10, automatic=True, text=native(text)[:255], full_source=native(text), **kw)
    if render is not None:
        c['render'] = [(native(t), f) for t, f in render]
    checks.append(c)

if a.case == 'hybrid-memory-rejection':
    if a.history!='hybrid':ap.error('hybrid-memory-rejection requires --history hybrid')
    keys=[]
    for i in range(11):keys+=typing('abcd')+['Left','Right']
    text='abcd'*11
    check('Build hybrid history before RAM exhaustion',keys,text,[(text,0)])
    check('Fixed reservation rejects safely',typing('z'),text,[(text,0)],pressure_keep=1050,expected_error=0x01000001,reclaimed=True)
    check('Release pressure and resume typing',typing('z'),text+'z',[(text+'z',0)],release_pressure=True)
    check('Undo new edit after rejection',[['Left Ctrl','Z']],text,[(text,0)])
    check('Redo new edit after rejection',[['Left Ctrl','Y']],text+'z',[(text+'z',0)])
elif a.case == 'native-tools-blocked':
    check('Seed history before native tools',typing('good bad'),'good bad',[('good bad',0)])
    check('Retain deleted dictionary word',['Backspace']*3,'good ',[('good ',0)])
    check('Block spell check',['Spell Check'],'good ',[('good ',0)],hotkeys=1)
    check('Block selected-range spell check',[['Left Ctrl','Spell Check']],'good ',[('good ',0)],hotkeys=2)
    check('Block thesaurus',[['Left Ctrl','T']],'good ',[('good ',0)],hotkeys=3)
    check('Block command thesaurus',[['Command','T']],'good ',[('good ',0)],hotkeys=4)
    check('Typing stays in document',typing('x'),'good x',[('good x',0)])
    check('Undo new typing',[['Left Ctrl','Z']],'good ',[('good ',0)])
    check('Undo retained deletion',[['Left Ctrl','Z']],'good bad',[('good bad',0)])
    check('Redo deletion',[['Left Ctrl','Y']],'good ',[('good ',0)])
    check('Redo typing',[['Left Ctrl','Y']],'good x',[('good x',0)])
elif a.case == 'clear-recovery':
    check('Prepare clearable unnamed file',typing('one deleted'),'one deleted',[('one deleted',0)])
    check('Retain deletion before clearing',['Backspace']*7,'one ',[('one ',0)])
    check('Cancel Clear File',['Clear File','N'],'one ',[('one ',0)])
    check('Clear unnamed workspace',['Clear File','Y'],'',[],empty_file=True)
    check('Undo does not recover cleared file',[['Left Ctrl','Z']],'',[],empty_file=True)
    check('Native recovery restores text and history',[['Left Alt','Command','R']],'one ',[('one ',0)],caret_chars=0,expected_caret_source=0)
    check('Undo deletion after native recovery',[['Left Ctrl','Z']],'one deleted',[('one deleted',0)])
    check('Redo deletion after native recovery',[['Left Ctrl','Y']],'one ',[('one ',0)])
    check('Clear again and start fresh',['Clear File','Y']+typing('x'),'x',[('x',0)])
    check('Undo only new typing',[['Left Ctrl','Z']],'',[])
    check('No previous-file undo survives clearing',[['Left Ctrl','Z']],'',[])
elif a.case == 'find-hidden-gap':
    check('Seed text with middle deletion',typing('pad caZZt ghost'),'pad caZZt ghost',[('pad caZZt ghost',0)])
    check('Delete middle of search word',['Home']+['Right']*6+[['Left Shift','Right'],['Left Shift','Right'],'Delete'],'pad cat ghost',[('pad cat ghost',0)],caret_chars=6)
    check('Find through hidden deleted span',['Home','Find','Clear File']+typing('cat')+['Enter','Escape'],'pad cat ghost',[('pad cat ghost',0)],caret_chars=4,expected_caret_source=4,same_body_as=2,same_history_as=2)
    check('Do not find hidden middle text',['Find','Clear File']+typing('zz')+['Enter','Escape'],'pad cat ghost',[('pad cat ghost',0)],caret_chars=4,expected_caret_source=4,same_body_as=3,same_history_as=3)
    check('Undo deletion after middle search',[['Left Ctrl','Z'],'End'],'pad caZZt ghost',[('pad caZZt ghost',0)])
    check('Find restored deleted text',['Home','Find','Clear File']+typing('zz')+['Enter','Escape'],'pad caZZt ghost',[('pad caZZt ghost',0)],caret_chars=6,expected_caret_source=6)
    check('Redo middle deletion',[['Left Ctrl','Y']],'pad cat ghost',[('pad cat ghost',0)],caret_chars=6)
    check('Find through hidden span after redo',['Home','Find','Clear File']+typing('cat')+['Enter','Escape'],'pad cat ghost',[('pad cat ghost',0)],caret_chars=4,expected_caret_source=4,same_body_as=7,same_history_as=7)
elif a.case == 'find-history':
    check('Seed word and contiguous journal search payload',['File 2']+typing('ghost')+[['Left Ctrl','A'],['Left Ctrl','C']]+['File 1']+typing('pad ct tail ')+[['Left Ctrl','V']],'pad ct tail ghost',[('pad ct tail ghost',0)],clip='ghost')
    check('Insert inside search word',['Home']+['Right']*5+typing('a'),'pad cat tail ghost',[('pad cat tail ghost',0)],caret_chars=6)
    check('Retain deleted word',['End']+['Backspace']*6,'pad cat tail',[('pad cat tail',0)])
    check('Find across revision boundaries',['Home','Find','Clear File']+typing('cat')+['Enter','Escape'],'pad cat tail',[('pad cat tail',0)],caret_chars=4,expected_caret_source=4,same_body_as=3,same_history_as=3)
    check('Find later visible word',['Find','Clear File']+typing('tail')+['Enter','Escape'],'pad cat tail',[('pad cat tail',0)],caret_chars=8,expected_caret_source=8,same_body_as=4,same_history_as=4)
    check('Find excludes retained deletion',['Find','Clear File']+typing('ghost')+['Enter','Escape'],'pad cat tail',[('pad cat tail',0)],caret_chars=8,expected_caret_source=8,same_body_as=5,same_history_as=5)
    check('Type after unsuccessful search',typing('x'),'pad cat xtail',[('pad cat xtail',0)],caret_chars=9)
    check('Undo typing after searches',[['Left Ctrl','Z']],'pad cat tail',[('pad cat tail',0)],caret_chars=8)
    check('Undo deletion after searches',[['Left Ctrl','Z']],'pad cat tail ghost',[('pad cat tail ghost',0)],caret_chars=18)
    check('Find in redo state',['Home','Find','Clear File']+typing('cat')+['Enter','Escape'],'pad cat tail ghost',[('pad cat tail ghost',0)],caret_chars=4,expected_caret_source=4)
    check('Redo deletion after search',[['Left Ctrl','Y']],'pad cat tail',[('pad cat tail',0)],caret_chars=12)
    check('Find excludes redo insertion',[['Left Ctrl','Y'],['Left Ctrl','Z'],'Home','Find','Clear File']+typing('xtail')+['Enter','Escape'],'pad cat tail',[('pad cat tail',0)],caret_chars=0,expected_caret_source=0)
elif a.case == 'find-replace-blocked':
    check('Seed visible and future deleted matches',typing('cat cat'),'cat cat',[('cat cat',0)])
    check('Retain deleted match',['Backspace']*3,'cat ',[('cat ',0)])
    check('Block native Find Replace',[['Left Ctrl','Find']],'cat ',[('cat ',0)],hotkeys=1)
    check('Block Cmd Find variant',[['Command','Find']],'cat ',[('cat ',0)],hotkeys=2)
    check('Block shifted Ctrl Find',[['Left Ctrl','Left Shift','Find']],'cat ',[('cat ',0)],hotkeys=3)
    check('Typing remains in document',typing('x'),'cat x',[('cat x',0)])
    check('Undo typing after blocked replace',[['Left Ctrl','Z']],'cat ',[('cat ',0)])
    check('Undo retained deletion',[['Left Ctrl','Z']],'cat cat',[('cat cat',0)])
    check('Redo retained deletion',[['Left Ctrl','Y']],'cat ',[('cat ',0)])
    check('Redo subsequent typing',[['Left Ctrl','Y']],'cat x',[('cat x',0)])
    check('Select before blocked replacement',[['Left Ctrl','A']],'cat x',selection=True)
    check('Block replacement with selection',[['Left Ctrl','Find']],'cat x',selection=True,hotkeys=4,same_body_as=11,same_history_as=11)
    check('Selection remains usable',['End'],'cat x',[('cat x',0)])
elif a.case == 'minimal-caret':
    check('Type a',typing('a'),'a',[('a',0)])
    check('Move before a',['Left'],'a',[('a',0)],caret_chars=0)
    check('Insert a without jumping to EOF',typing('a'),'aa',[('aa',0)],caret_chars=1,expected_caret_source=1,require_gap_sentinel=True)
elif a.case == 'inline-caret':
    check('Prepare penultimate insertion',typing('When, in the course of h'),'When, in the course of h',[('When, in the course of h',0)])
    check('Move before final h',['Left'],'When, in the course of h',[('When, in the course of h',0)],caret_chars=23)
    check('Insert u before h',typing('u'),'When, in the course of uh',[('When, in the course of uh',0)],caret_chars=24)
    check('Continue typing before h',typing('man'),'When, in the course of umanh',[('When, in the course of umanh',0)],caret_chars=27)
    check('Undo middle insertion',[['Left Ctrl','Z']],'When, in the course of h',[('When, in the course of h',0)],caret_chars=23)
    check('Redo middle insertion',[['Left Ctrl','Y']],'When, in the course of umanh',[('When, in the course of umanh',0)],caret_chars=27)
    base='When, in the course of umanh'
    check('Prepare two-character clipboard',['File 2']+typing('xy')+[['Left Ctrl','A'],['Left Ctrl','C']],'xy',selection=True,clip='xy')
    check('Return two characters before EOF',['File 1','End','Left','Left'],base,[(base,0)],caret_chars=len(base)-2)
    pasted=base[:-2]+'xy'+base[-2:]
    check('Paste ending at former EOF ordinal',[['Left Ctrl','V']],pasted,[(pasted,0)],caret_chars=len(base))
    check('Undo penultimate paste',[['Left Ctrl','Z']],base,[(base,0)],caret_chars=len(base)-2)
    check('Redo penultimate paste',[['Left Ctrl','Y']],pasted,[(pasted,0)],caret_chars=len(base))
    for c in checks:
        if 'render' in c:
            c['expected_caret_source']=c.get('caret_chars',len(c['full_source']))
            c['require_gap_sentinel']=True
elif a.case == 'backspace-repeat':
    sentence='When in the course of human events, it becomes'
    check('Type sentence before held Backspace',typing(sentence),sentence,[(sentence,0)])
    check('Held Backspace drains source safely',[dict(names=['Backspace'],frames=400)],'',[],empty_file=True)
    check('Type after held deletion',typing('x'),'x',[('x',0)])
    check('Undo new typing',[['Left Ctrl','Z']],'',[])
    check('Undo held deletion',[['Left Ctrl','Z']],sentence,[(sentence,0)])
    check('Redo held deletion',[['Left Ctrl','Y']],'',[])
    check('Redo new typing',[['Left Ctrl','Y']],'x',[('x',0)])
elif a.case == 'backspace-stress':
    sentence='When in the course of human events, it becomes'
    check('Type sentence for full-gap deletion',typing(sentence),sentence,[(sentence,0)])
    for n in range(1,len(sentence)+1):
        text=sentence[:-n]
        check('Delete through gap boundary '+str(n),['Backspace'],text,[(text,0)])
    check('Retype after clearing source',typing(sentence),sentence,[(sentence,0)])
    for cycle in range(3):
        for n in range(1,12):
            text=sentence[:-n]
            check('Repeated suffix deletion '+str(cycle)+'/'+str(n),['Backspace'],text,[(text,0)])
        check('Restore suffix '+str(cycle),typing(' it becomes'),sentence,[(sentence,0)])
elif a.case == 'backspace-phrase':
    sentence='When in the course of human events, it becomes'
    check('Type reported sentence',typing(sentence),sentence,[(sentence,0)])
    for n in range(1,len(sentence)-sentence.index(',')):
        text=sentence[:-n]
        check('Backspace toward comma '+str(n),['Backspace'],text,[(text,0)])
    text=sentence[:sentence.index(',')+1]
    check('Type after deleting to comma',typing(' it becomes'),sentence,[(sentence,0)])
    check('Undo retyped suffix',[['Left Ctrl','Z']],text,[(text,0)])
    check('Undo deletion group',[['Left Ctrl','Z']],sentence,[(sentence,0)])
    check('Redo deletion group',[['Left Ctrl','Y']],text,[(text,0)])
    check('Redo retyped suffix',[['Left Ctrl','Y']],sentence,[(sentence,0)])
elif a.case == 'viewport-wrap':
    prefix='pad\r'*1500;body='x'*120
    small=[('pad\r'*2+'x'*44+'\r'+'x'*44+'\r'+'x'*32,0)]
    large=[(('x'*44+'\r')*4+'x'*20,0)]
    check('Seed wrapped source at viewport edge',['End'],prefix+body,small,seed_text=prefix+body,expected_viewport_source=5992)
    check('Open source file for wrapped paste',['File 2'],'',[],empty_file=True)
    check('Copy wrapped source for bulk insertion',[['Left Ctrl','A'],['Left Ctrl','C']],body,seed_text=body,selection=True,clip=body)
    check('Paste scrolls to new wrapped EOF',['File 1',['Left Ctrl','V']],prefix+body*2,large,expected_viewport_source=6044)
    check('Undo wrapped paste restores source and cursor',[['Left Ctrl','Z']],prefix+body,small,expected_viewport_source=5992)
    check('Redo wrapped paste scrolls incrementally',[['Left Ctrl','Y']],prefix+body*2,large,expected_viewport_source=6044)
elif a.case == 'viewport':
    prefix='pad\r'*1500
    check('Seed viewport before local plain edits',typing('hello'),prefix+'hello',[('pad\r'*4+'hello',0)],seed_text=prefix,expected_viewport_source=5984)
    check('Local plain backspace',['Backspace','Backspace'],prefix+'hel',[('pad\r'*4+'hel',0)],same_viewport_as=1)
    check('Undo preserves viewport source anchor',[['Left Ctrl','Z']],prefix+'hello',[('pad\r'*4+'hello',0)],same_viewport_as=1)
    check('Redo preserves viewport source anchor',[['Left Ctrl','Y']],prefix+'hel',[('pad\r'*4+'hel',0)],same_viewport_as=1)
    check('Fresh file for style changes',['File 2'],'',[],empty_file=True)
    check('Seed viewport before local styled edits',typing('**bold**'),prefix+'**bold**',[('pad\r'*4+'**',0),('bold',1),('**',0)],seed_text=prefix,expected_viewport_source=5984)
    check('Local styled backspace',['Backspace','Backspace'],prefix+'**bold',[('pad\r'*4+'**',0),('bold',1)],same_viewport_as=6)
    check('Undo style delimiter preserves viewport',[['Left Ctrl','Z']],prefix+'**bold**',[('pad\r'*4+'**',0),('bold',1),('**',0)],same_viewport_as=6)
    check('Redo style delimiter preserves viewport',[['Left Ctrl','Y']],prefix+'**bold',[('pad\r'*4+'**',0),('bold',1)],same_viewport_as=6)
elif a.case == 'context':
    prefix='pad\r'*1500
    fenced=prefix+'```\rcode\r'
    check('Adopt file inside a fenced block',typing('**x**'),fenced+'**x**',[('pad\r'*2+'```\rcode\r**x**',0)],seed_text=fenced)
    check('Close inherited fence and format next paragraph',['Enter']+typing('```')+['Enter']+typing('**b**'),fenced+'**x**\r```\r**b**',[('```\rcode\r**x**\r```\r**',0),('b',1),('**',0)])
    if a.history!='none':
        check('Undo styled paragraph after fence',[['Left Ctrl','Z']],fenced+'**x**\r```\r',[('```\rcode\r**x**\r```\r',0)])
        check('Redo styled paragraph after fence',[['Left Ctrl','Y']],fenced+'**x**\r```\r**b**',[('```\rcode\r**x**\r```\r**',0),('b',1),('**',0)])
elif a.case == 'undo':
    check('Grouped typing', typing('hello'), 'hello', [('hello',0)])
    check('Undo typing group', [['Left Ctrl','Z']], '', [])
    check('Redo typing group', [['Left Ctrl','Y']], 'hello', [('hello',0)])
    check('New paragraph and automatic list', ['Enter']+typing('- first')+['Enter'], 'hello\r- first\r- ', [('hello\r- first\r- ',0)])
    check('Undo automatic list with Enter', [['Left Ctrl','Z']], 'hello\r- first', [('hello\r- first',0)])
    check('Redo automatic list with Enter', [['Left Ctrl','Y']], 'hello\r- first\r- ', [('hello\r- first\r- ',0)])
    check('Other file owns independent history', ['File 2']+typing('other'), 'other', [('other',0)])
    check('Undo in other file', [['Left Ctrl','Z']], '', [])
    check('Return to first file and undo', ['File 1',['Left Ctrl','Z']], 'hello\r- first', [('hello\r- first',0)])
    check('Redo survives file switch', [['Left Ctrl','Y']], 'hello\r- first\r- ', [('hello\r- first\r- ',0)])
    check('Selection replacement', [['Left Ctrl','A']]+typing('new'), 'new', [('new',0)])
    check('Undo replacement typing group', [['Left Ctrl','Z']], 'hello\r- first\r- ', selection=True)
    check('Redo replacement', [['Left Ctrl','Y']], 'new', [('new',0)])
    check('Undo then branch', [['Left Ctrl','Z'],'End']+typing('x'), 'hello\r- first\r- x', [('hello\r- first\r- x',0)])
    check('Redo branch was discarded', [['Left Ctrl','Y']], 'hello\r- first\r- x', [('hello\r- first\r- x',0)])
    check('Smart dash is part of typing group', ['File 3']+typing('one--two '), 'one—two ', [('one—two ',0)])
    check('Undo smart dash with source typing', [['Left Ctrl','Z']], '', [])
    check('Redo restores transformed punctuation', [['Left Ctrl','Y']], 'one—two ', [('one—two ',0)])
    check('Styled text before deletion', ['File 4']+typing('**bold**'), '**bold**', [('**',0),('bold',1),('**',0)])
    check('Grouped backspace', ['Backspace','Backspace'], '**bold', [('**',0),('bold',1)])
    check('Undo backspace group', [['Left Ctrl','Z']], '**bold**', [('**',0),('bold',1),('**',0)])
    check('Redo backspace group with shifted Z', [['Left Ctrl','Left Shift','Z']], '**bold', [('**',0),('bold',1)])
    check('Prepare interior insertion', ['File 5']+typing('abcdef'), 'abcdef', [('abcdef',0)])
    check('Insert inside older run', ['Home','Right','Right','Right']+typing('XY'), 'abcXYdef', [('abcXYdef',0)],caret_chars=5)
    check('Undo interior insertion', [['Left Ctrl','Z']], 'abcdef', [('abcdef',0)],caret_chars=3)
    check('Redo interior insertion', [['Left Ctrl','Y']], 'abcXYdef', [('abcXYdef',0)],caret_chars=5)
    check('Copy for paste', [['Left Ctrl','A'],['Left Ctrl','C']], 'abcXYdef', selection=True,clip='abcXYdef')
    check('Paste replaces selection', [['Left Ctrl','V']], 'abcXYdef', [('abcXYdef',0)])
    check('Undo paste restores selection', [['Left Ctrl','Z']], 'abcXYdef', selection=True)
    check('Redo paste', [['Left Ctrl','Y']], 'abcXYdef', [('abcXYdef',0)])
elif a.case == 'replay-bytes':
    source='a§¨°±b'*16
    check('Seed literal reserved bytes', ['End'], source,seed_text=native(source))
    check('Replace source containing reserved bytes', [['Left Ctrl','A']]+typing('new'), 'new',[('new',0)])
    check('Bulk undo preserves literal reserved bytes', [['Left Ctrl','Z']],source,selection=True)
    check('Bulk redo preserves replacement', [['Left Ctrl','Y']],'new',[('new',0)])
elif a.case == 'typing':
    check('Steady typing in a 6 KiB file',typing('x'*80),'pad\r'*1500+'x'*80,[('pad\r'*3+'x'*44+'\r'+'x'*36,0)],seed_text='pad\r'*1500,typing_limit=True)
    check('Switch before larger typing workload',['File 2'],'',[],empty_file=True)
    check('Steady typing in an 18 KiB file',typing('x'*80),'pad\r'*4500+'x'*80,[('pad\r'*3+'x'*44+'\r'+'x'*36,0)],seed_text='pad\r'*4500,typing_limit=True)
    if a.history!='none':
        check('Warm reopen of owned 6 KiB document',['File 1'],'pad\r'*1500+'x'*80,[('pad\r'*3+'x'*44+'\r'+'x'*36,0)],unchanged_parse=True)
        check('Warm reopen of owned 18 KiB document',['File 2'],'pad\r'*4500+'x'*80,[('pad\r'*3+'x'*44+'\r'+'x'*36,0)],unchanged_parse=True)
elif a.case == 'reject':
    check('Prepare selection larger than undo budget', ['End'], 'a'*400, seed_text='a'*400)
    check('Reject edit that cannot retain undo', [['Left Ctrl','A']]+typing('x'), 'a'*400, expected_error=0x01000001,selection=True)
    check('Rejected edit creates no undo transaction', [['Left Ctrl','Z']], 'a'*400,selection=True)
elif a.case == 'bench':
    prefix='pad\r'*1500
    check('Append in a 6 KiB file',typing('hello'),prefix+'hello', [('pad\r'*4+'hello',0)],seed_text=native(prefix))
    check('Backspace in a 6 KiB file',['Backspace','Backspace'],prefix+'hel', [('pad\r'*4+'hel',0)])
    check('Undo backspace in a 6 KiB file',[['Left Ctrl','Z']],prefix+'hello', [('pad\r'*4+'hello',0)])
    check('Redo backspace in a 6 KiB file',[['Left Ctrl','Y']],prefix+'hel', [('pad\r'*4+'hel',0)])
    check('Replace a 6 KiB selection',[['Left Ctrl','A']]+typing('new'),'new',[('new',0)])
    check('Undo a 6 KiB replacement',[['Left Ctrl','Z']],prefix+'hel',selection=True,wait_frames=3600)
    check('Redo a 6 KiB replacement',[['Left Ctrl','Y']],'new',[('new',0)])
elif a.case == 'memory':
    keys=[]
    for i in range(11): keys+=typing('abcd')+['Left','Right']
    source='abcd'*11
    rows='abcdefghijklmnop'*12
    # Source/cursor/font assertions; no guessed bitmap wrap layout.
    check('Build reclaimable history before actual RAM pressure',keys,source)
    check('Reclaim history after firmware RAM allocation',typing('z'),source+'z',pressure_keep=1050,reclaimed=True)
    check('Release disposable pressure allocation', ['Left','Right'],source+'z',release_pressure=True)
    check('Latest successful edit is undoable', [['Left Ctrl','Z']],source)
    check('Latest successful edit is redoable', [['Left Ctrl','Y']],source+'z')
elif a.case == 'pressure':
    keys=[]
    for i in range(24):keys+=typing('x')+['Left','Right']
    check('Retire oldest of more than sixteen transactions', keys, 'x'*24, [('x'*24,0)],reclaimed=True)
    if a.history_budget>=16384:
        check('Undo all sixteen retained transactions', [['Left Ctrl','Z']]*16, 'x'*8, [('x'*8,0)])
        check('Oldest retained boundary is stable', [['Left Ctrl','Z']], 'x'*8, [('x'*8,0)])
        check('Redo all retained transactions', [['Left Ctrl','Y']]*16, 'x'*24, [('x'*24,0)])
    check('Latest edit remains undoable under budget pressure', typing('z'), 'x'*24+'z', [('x'*24+'z',0)])
    check('Undo latest edit after reclamation', [['Left Ctrl','Z']], 'x'*24, [('x'*24,0)])
    check('Redo latest edit after reclamation', [['Left Ctrl','Y']], 'x'*24+'z', [('x'*24+'z',0)])
elif a.case == 'font-system':
    check('System font survives ordinary typing', typing('plain'), 'plain')
    check('System font survives Markdown formatting', typing(' **bold** *italic*'), 'plain **bold** *italic*')
    check('System font survives smart punctuation', typing(' "quote"'), 'plain **bold** *italic* “quote”')
    check('System font survives file switch', ['File 2']+typing('# title'), '# title')
    check('System font survives returning to styled file', ['File 1']+typing('x'), 'plain **bold** *italic* “quote”x')
elif a.case == 'markdown':
    source = '**bold** plain *italic* ***both***'
    render = [('**', 0), ('bold', 1), ('** plain *', 0), ('italic', 2), ('* ***', 0), ('both', 3), ('***', 0)]
    check('Visible emphasis markers and all four faces', typing(source), source, render)
    check('Typing after a closing marker', typing(' next'), source+' next', render+[(' next', 0)])
    check('Underscore markers remain visible', ['File 2']+typing('_italic_ __bold__'), '_italic_ __bold__', [('_', 0), ('italic', 2), ('_ __', 0), ('bold', 1), ('__', 0)])
    check('Heading keeps its prefix', ['File 3']+typing('# title'), '# title', [('# title', 1)])
    check('Quote prefix remains visible', ['Enter']+typing('> words'), '# title\r> words', [('# title', 1), ('\r> ', 0), ('words', 2)])
    check('Copy source markers', ['File 1', ['Left Ctrl', 'A'], ['Left Ctrl', 'C']], source+' next', clip=native(source+' next'), selection=True)
    check('Delete entire styled source', ['Delete'], '', [], empty_file=True)
    check('Code keeps markup literal', typing('`**code**` snake_case_name'), '`**code**` snake_case_name', [('`**code**` snake_case_name', 0)])
elif a.case == 'punctuation':
    check('Curly double quotes', typing('"hello"'), '“hello”', [('“hello”', 0)])
    check('Apostrophe in a contraction', typing(" don't"), '“hello” don’t', [('“hello” don’t', 0)])
    check('Single quoted word', typing(" 'word'"), '“hello” don’t ‘word’', [('“hello” don’t ‘word’', 0)])
    check('Leading elision', ['File 2']+typing("'tis "), '’tis ', [('’tis ', 0)])
    check('Leading abbreviated year', typing("'90s "), '’tis ’90s ', [('’tis ’90s ', 0)])
    check('Spaced hyphen becomes en dash', ['File 3']+typing('one - two '), 'one – two ', [('one – two ', 0)])
    check('Unspaced double hyphen becomes em dash', ['File 4']+typing('one--two '), 'one—two ', [('one—two ', 0)])
    check('Numeric range becomes en dash', ['File 5']+typing('1--10 '), '1–10 ', [('1–10 ', 0)])
    check('Compound word and minus stay literal', typing('well-known -3 '), '1–10 well-known -3 ', [('1–10 well-known -3 ', 0)])
    check('Code punctuation stays literal', ['File 6']+typing('`"hello" a--b` '), '`"hello" a--b` ', [('`"hello" a--b` ', 0)])
    check('URL punctuation stays literal', ['File 7']+typing('https://example--test '), 'https://example--test ', [('https://example--test ', 0)])
    check('Quote toggle', ['File 8', ['Left Ctrl', 'Left Alt', 'Q']]+typing('"plain"'), '"plain"', [('"plain"', 0)])
    check('Dash toggle', [['Left Ctrl', 'Left Alt', 'D']]+typing(' a--b '), '"plain" a--b ', [('"plain" a--b ', 0)])
    check('Quotes within visible emphasis', [['Left Ctrl', 'A'], 'Delete', ['Left Ctrl', 'Left Alt', 'Q']]+typing('**"bold"**'), '**“bold”**', [('**', 0), ('“bold”', 1), ('**', 0)])
    check('Nested single and double quotes', [['Left Ctrl', 'A'], 'Delete']+typing('"\'word\'"'), '“‘word’”', [('“‘word’”', 0)])
    check('Copy keeps smart punctuation bytes', [['Left Ctrl', 'A'], ['Left Ctrl', 'C']], '“‘word’”', clip=native('“‘word’”'), selection=True)
    check('Escaped quote stays straight', [['Left Ctrl', 'A'], 'Delete']+typing('\\"literal'), '\\"literal', [('\\"literal', 0)])
elif a.case == 'editing':
    check('Prepare selection', typing('one two'), 'one two', [('one two', 0)])
    check('Reverse selection', [['Left Shift', 'Left']]*3, 'one two', selection=True)
    check('Typing replaces reverse selection', typing('new'), 'one new', [('one new', 0)])
    check('Forward selection', ['Home']+[['Left Shift', 'Right']]*3, 'one new', selection=True)
    check('Typing replaces forward selection', typing('a'), 'a new', [('a new', 0)], caret_chars=1)
    check('Replace complete document with styled source', [['Left Ctrl', 'A']]+typing('**bold**'), '**bold**', [('**', 0), ('bold', 1), ('**', 0)])
    check('Select just styled letters', ['Home', 'Right', 'Right']+[['Left Shift', 'Right']]*4, '**bold**', selection=True)
    check('Replace selected styled letters', typing('new'), '**new**', [('**', 0), ('new', 1), ('**', 0)], caret_chars=5)
    check('Enter replaces selection', [['Left Ctrl', 'A'], 'Enter'], '\r', [('\r', 0)])
    check('Retype and cut', typing('text')+[['Left Ctrl', 'A'], ['Left Ctrl', 'X']], '', [], clip='\rtext', empty_file=True)
    check('Native paste retains source', [['Left Ctrl', 'V']], '\rtext', [('\rtext', 0)])
elif a.case == 'navigation':
    check('Prepare native navigation', typing('one two three'), 'one two three', [('one two three', 0)])
    check('Native Alt Left moves by word', [['Left Alt', 'Left']], 'one two three', [('one two three', 0)], caret_chars=8)
    check('Native Alt Left reaches preceding word', [['Left Alt', 'Left']], 'one two three', [('one two three', 0)], caret_chars=4)
    check('Native Home reaches document start', ['Home'], 'one two three', [('one two three', 0)], caret_chars=0)
    check('Native End reaches document end', ['End'], 'one two three', [('one two three', 0)])
    check('Native Ctrl Left still moves by sentence', [['Left Ctrl', 'Left']], 'one two three', [('one two three', 0)], caret_chars=0)
    check('Native Ctrl Backspace remains forward Delete', [['Left Ctrl', 'Backspace']], 'ne two three', [('ne two three', 0)], caret_chars=0)
    check('Prepare native line navigation', ['File 2']+typing('one\ntwo\nthree'), 'one\rtwo\rthree', [('one\rtwo\rthree', 0)])
    check('Native Command Left reaches line start', [['Command', 'Left']], 'one\rtwo\rthree', [('one\rtwo\rthree', 0)], caret_chars=8)
    check('Native Command Right reaches line end', [['Command', 'Right']], 'one\rtwo\rthree', [('one\rtwo\rthree', 0)])
    check('Native Shift selection retained', [['Left Shift', 'Left']]*5, 'one\rtwo\rthree', selection=True)
    check('Typing replaces native selection', typing('new'), 'one\rtwo\rnew', [('one\rtwo\rnew', 0)])
elif a.case == 'lists':
    check('Bullet source', typing('- first'), '- first', [('- first', 0)])
    check('Continue bullet', ['Enter']+typing('second'), '- first\r- second', [('- first\r- second', 0)])
    check('New empty item', ['Enter'], '- first\r- second\r- ', [('- first\r- second\r- ', 0)])
    check('Enter exits empty item', ['Enter'], '- first\r- second\r', [('- first\r- second\r', 0)])
    check('Numbered item', ['File 2']+typing('9. nine'), '9. nine', [('9. nine', 0)])
    check('Increment numbered item', ['Enter']+typing('ten'), '9. nine\r10. ten', [('9. nine\r10. ten', 0)])
    check('Indented plus item', ['File 3']+typing('  + first'), '  + first', [('  + first', 0)])
    check('Continue indentation', ['Enter']+typing('second'), '  + first\r  + second', [('  + first\r  + second', 0)])
    check('Fence disables lists', ['File 4']+typing('```\n- first\nsecond'), '```\r- first\rsecond', [('```\r- first\rsecond', 0)])
elif a.case == 'wrap':
    # 11 regular "word " units are too wide; authored expected break after 9.
    source='word '*12
    check('Wrapped plain source', typing(source), source, [('word '*9+'\n'+'word '*3, 0)])
    check('Emphasis after soft wrap', typing('**bold**'), source+'**bold**', [('word '*9+'\n'+'word '*3+'**', 0), ('bold', 1), ('**', 0)])
    check('Delete after soft wrap', ['Backspace'], source+'**bold*', [('word '*9+'\n'+'word '*3+'**', 0), ('bold', 1), ('*', 0)])

elif a.case == 'large':
    prefix='pad\r'*1500
    # Native AlphaWord has height 66/layout 65 here: five 13px rows on the panel.
    check('Format after 6000-byte prefix', typing('**bold**'), prefix+'**bold**', [('pad\r'*4+'**', 0), ('bold', 1), ('**', 0)], seed_text=native(prefix))
    check('Ordinary append does not reparse a large document', typing('x'), prefix+'**bold**x', [('pad\r'*4+'**', 0), ('bold', 1), ('**x', 0)], unchanged_work=True)
    check('Fresh file for a long paragraph', ['File 2'], '', [], empty_file=True)
    paragraph='a'*9000
    # Body a is five pixels: 52 columns and the same native row origins.
    rows=('a'*52+'\r')*4+'a'*(9000%52)
    check('Format inside a 9000-byte paragraph', typing('**bold**'), paragraph+'**bold**', [(rows+'**', 0), ('bold', 1), ('**', 0)], seed_text=paragraph)
    check('Long paragraph ordinary append stays local', typing('x'), paragraph+'**bold**x', [(rows+'**', 0), ('bold', 1), ('**x', 0)], unchanged_work=True)
    check('Replace selection spanning more than 4 KiB', [['Left Ctrl', 'A']]+typing('new'), 'new', [('new', 0)])

if a.corpus:
    replay=json.loads(a.corpus.read_text())
    checks=[]
    shutil.copyfile(a.corpus,out/'corpus.json')
    for c in replay['checks']:
        text=c['text'].replace('\n','\r')
        render=[(text,0)] if '\r' not in text and len(text)<=35 else None
        extra={'seed_text':c['seed_text'].replace('\n','\r')} if 'seed_text' in c else {}
        check(c['name'],c['keys'],text,render,**extra,caret_chars=c['caret'],require_gap_sentinel=True,expected_caret_source=c['caret'])

if a.case.startswith('backspace-'):
    for c in checks: c['require_gap_sentinel']=True

if a.case=='bench':
    for c in checks: c['wait_frames']=3600;c['key_deadline']=3600

if a.history=='none' and a.case=='bench':
    checks=[c for c in checks if not c['name'].startswith(('Undo ','Redo '))]

spec = importlib.util.spec_from_file_location('fontgen', ROOT / 'betawise/fonts/fontgen.py')
fontgen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fontgen)
glyphs = [fontgen.load(ROOT / f'betawise/fonts/build/bdf/BetaWiseSans/BetaWiseSans-Small-{face}.bdf', 'iso8859-1', 0x3f)
          for face in ['Regular', 'Bold', 'Italic', 'BoldItalic']]
height = glyphs[0][0].height
assert height == 13
for i, c in enumerate(checks, 1):
    if 'render' not in c:
        continue
    ref = Image.new('1', (264, 65))
    x = y = count = 0
    caret = c.get('caret_chars', sum(len(t) for t, _ in c['render']))
    cx = cy = 0
    for text, face in c['render']:
        for ch in text:
            if ch in '\r\n':
                x = 0; y += height
            else:
                glyph = glyphs[face][ord(ch)]
                if x + glyph.width > 264:
                    x = 0; y += height
                ref.paste(glyph, (x, y))
                x += glyph.width
            count += 1
            if count == caret:
                cx, cy = x, y
    c['x'], c['y'] = cx, cy
    ImageChops.invert(ref.convert('L')).save(out / f'expected-{i:02d}.png')

def lua(v):
    if isinstance(v, str):
        return '"'+''.join('\\%03d' % b for b in v.encode('latin1'))+'"'
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, (list, tuple)):
        return '{'+','.join(lua(x) for x in v)+'}'
    if isinstance(v, dict):
        return '{'+','.join('['+lua(k)+']='+lua(x) for k, x in v.items())+'}'
    raise TypeError(v)

symbols = {line.split()[2]: int(line.split()[0], 16) & 0x7fffffff
           for line in subprocess.check_output(['m68k-linux-gnu-nm', str(out / 'CoWriterBetaWise.elf')], text=True).splitlines() if len(line.split()) == 3}
config = dict(lcd_module=str(HERE / 'NeoLCD.lua'), capture_directory=str(out), font_height=height,
              work_offset=symbols.get('g_work_phase',0), probe_offset=symbols['g_probe'], private_probe_id=0xA101, shortcut_mode=False,
              source_from_file=True, companion_disabled=a.companion_disabled, select_system_font=a.case=='font-system', preserve_fonts=True, system_font=a.case=='font-system', file_bound=65536, cache_offset=symbols.get('cache_literal',False), history_offset=symbols.get('g_history',0), history_phase_offset=symbols.get('g_history_phase',0), stop_offset=symbols.get('HistoryTestStop',0), pressure_offset=symbols.get('HistoryTestPressure',0), release_offset=symbols.get('HistoryTestRelease',0), perf_offset=symbols['g_perf'], seed_offset=symbols.get('g_seed_length',0), checks=checks)
script='\n'.join('local '+k+'='+lua(v) for k, v in config.items())+'\n'+(RESEARCH / 'EditorHarness.lua').read_text()
(out / 'run.lua').write_text(script)
(out / 'checks.json').write_text(json.dumps(checks, indent=2)+'\n')
with (out / 'mame.log').open('w') as log:
    subprocess.run([str(mame), 'asneo', '-rompath', str(out / 'roms'), '-nvram_directory', str(out / 'nvram'),
                    '-cfg_directory', str(out / 'cfg'), '-video', 'none', '-sound', 'none', '-nothrottle',
                    '-seconds_to_run', '300', '-autoboot_delay', '0', '-autoboot_script', str(out / 'run.lua'), '-noreadconfig'],
                   stdout=log, stderr=subprocess.STDOUT, env={**os.environ, 'SDL_VIDEODRIVER': 'dummy'}, timeout=240, check=True, cwd=out.resolve())
log = (out / 'mame.log').read_text(errors='backslashreplace')
assert 'PASS AlphaWord companion editor suite' in log and 'FAIL ' not in log, log[-2500:]
results=[]
for i,c in enumerate(checks,1):
    state=json.loads((out/f'state-{i:02d}.json').read_text())
    r=dict(name=c['name'],state=state)
    if 'hotkeys' in c: assert state['hotkeys']==c['hotkeys'], c['name']+' filter not invoked'
    if c.get('reclaimed'): assert int.from_bytes((out/f'history-{i:02d}.bin').read_bytes()[8:12],'big')>0, 'No history reclamation'
    if 'render' in c:
        r['bitmap']=compare([out/f'checkpoint-{i:02d}.lcd.json'],out/f'expected-{i:02d}.png',out/f'comparison-{i:02d}',screen_size=(264,65))
    raw=(out/f'file-{i:02d}.bin').read_bytes()
    assert 0<=state['gap_start']<=state['gap_end']<=len(raw),c['name']+' invalid gap bounds'
    if c.get('require_gap_sentinel'):
        assert state['gap_start']<state['gap_end'], c['name']+' exhausted native gap'
        assert set(raw[state['gap_start']:state['gap_end']])=={0xa7}, c['name']+' damaged native gap sentinel'
    raw=raw[:state['gap_start']]+raw[state['gap_end']:]
    if c.get('same_body_as') or c.get('same_history_as'):
        prior_index=c.get('same_body_as',c.get('same_history_as'))
        prior=(out/f'file-{prior_index:02d}.bin').read_bytes()
        ps=results[prior_index-1]['state'];prior=prior[:ps['gap_start']]+prior[ps['gap_end']:]
        def split_history(data):
            assert data[-61:-58]==b'\xbf=R'
            size=int.from_bytes(data[-54:-50],'big')
            return data[:-size],data[-size:-61]
        body,history=split_history(raw);prior_body,prior_history=split_history(prior)
        if c.get('same_body_as'): assert body==prior_body,c['name']+' changed retained document bytes'
        if c.get('same_history_as'): assert history==prior_history,c['name']+' changed undo payloads'
    # Independent host decoder verifies the complete file, not the 255-byte
    # diagnostic prefix. It retains all visible punctuation and soft spaces.
    decoded=bytearray();j=0;flags=0;viewport_source=None;caret_source=None;open_run=None
    paired=raw[-61:-54] in (b'\xbf=RBWI6',b'\xbf=RBWH1')
    vp=state['viewport'] if state['viewport']<state['gap_start'] else max(state['gap_start'],state['viewport']-(state['gap_end']-state['gap_start']))
    cp=state['caret'] if state['caret']<state['gap_start'] else max(state['gap_start'],state['caret']-(state['gap_end']-state['gap_start']))
    while j<len(raw):
        if caret_source is None and j>=cp: caret_source=len(decoded)
        if viewport_source is None and j>=vp: viewport_source=len(decoded)
        ch=raw[j]
        if ch==0xbf:
            size=raw[j+1];assert size>=4 and raw[j+size-2]==size and raw[j+size-1]==0xbf
            if paired and raw[j+2] in (ord('N'),ord('E')):
                assert size==13,c['name']+' invalid inline boundary'
                identity=raw[j+3:j+11]
                if raw[j+2]==ord('N'):
                    assert open_run is None,c['name']+' nested inline run'
                    open_run=identity
                else:
                    assert open_run==identity,c['name']+' mismatched inline boundary IDs'
                    open_run=None
            j+=size
        elif ch in (0xb1,0xb2):
            assert j+2<len(raw) and raw[j+2]==ch
            flags=(flags|raw[j+1]) if ch==0xb1 else (flags&~raw[j+1])
            j+=3
        elif ch==0xb0:
            assert j+2<len(raw) and raw[j+2]==ch
            if not flags&1: decoded.append(raw[j+1])
            j+=3
        elif ch==0x8f:
            j+=1
        else:
            if not flags&1: decoded.append(32 if ch==0x81 else ch)
            j+=1
    assert open_run is None,c['name']+' unclosed inline run'
    r['viewport_source']=len(decoded) if viewport_source is None else viewport_source
    if 'expected_viewport_source' in c:
        assert r['viewport_source']==c['expected_viewport_source'], c['name']+' has wrong viewport source anchor'
    if c.get('same_viewport_as'):
        assert r['viewport_source']==results[c['same_viewport_as']-1]['viewport_source'], c['name']+' moved viewport source anchor'
    if 'expected_caret_source' in c:
        assert (len(decoded) if caret_source is None else caret_source)==c['expected_caret_source'],c['name']+' source caret differs'
    assert decoded==c['full_source'].encode('latin1'),c['name']+' full source differs'
    if a.history=='hybrid' and raw[-61:-54]==b'\xbf=RBWH1':
        root=__import__('struct').unpack('>14I',raw[-58:-2]);assert root[1]==1085
        used=0;unused=False
        for slot in range(16):
            packet=raw[-1085+64*slot:-1085+64*(slot+1)]
            assert len(packet)==64 and packet[0]==191
            if packet[2]==ord('T'):
                assert not unused and packet[1]==49 and packet[47:52]==bytes([49,191,191,15,ord('P')]) and packet[-2:]==bytes([15,191]);used+=1
            else:assert packet[2]==ord('P') and packet[1]==64 and packet[-2:]==bytes([64,191]);unused=True
        assert used==root[6], c['name']+' fixed slot count mismatch'
    if a.history!='none' and len(raw)>=61 and raw[-61:-58]==bytes([0xbf,61,ord('R')]):
        assert int.from_bytes(raw[-22:-18],'big')==len(decoded), c['name']+' persistent source count differs'
    if c.get('unchanged_parse'):
        before=(out/f'perf-{i-1:02d}.bin').read_bytes();after=(out/f'perf-{i:02d}.bin').read_bytes()
        assert before[16:20]==after[16:20], 'Warm reopen reparsed owned file'
    if c.get('unchanged_work'):
        before=(out/f'perf-{i-1:02d}.bin').read_bytes();after=(out/f'perf-{i:02d}.bin').read_bytes()
        assert before[4:8]==after[4:8], 'Ordinary append rewrote metadata'
        assert before[16:20]==after[16:20], 'Ordinary append reparsed text'
    results.append(r)
if any(c.get('typing_limit') for c in checks):
    import statistics
    durations={};pending=None
    for point in json.loads((out/'history-timings.json').read_text()):
        if point['phase']==1: pending=point
        elif point['phase']==2:
            assert pending
            if pending['message']==0x1000001:durations.setdefault(pending['check'],[]).append(1000*(point['time']-pending['time']))
            pending=None
    for i,c in enumerate(checks,1):
        if c.get('typing_limit'):
            warm=durations[i][1:]
            assert len(warm)==79
            assert statistics.median(warm)<100, (c['name'],statistics.median(warm))
            assert max(warm)<150, (c['name'],max(warm))
(out/'results.json').write_text(json.dumps(results,indent=2)+'\n')
inputs=list((out/'sources').iterdir())+list((out/'artifacts').iterdir())+[out/'CoWriterBetaWise.elf']
(out/'evidence-manifest.json').write_text(json.dumps([dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in inputs],indent=2)+'\n')
print('PASS CoWriter BetaWise',a.case,len(checks),'checkpoints',out)
