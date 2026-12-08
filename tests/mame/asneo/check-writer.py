#!/usr/bin/env python3
"""Owned ROM editor/workspace acceptance on disposable Neo 3.15 sessions."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import subprocess

from check import prepare_session
from neo_reader import FONT

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
REPO = ROOT/'betawise'
APP = REPO/'applets/BetaWriter'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output', type=Path)
parser.add_argument('--host-timeout',type=int,default=600)
parser.add_argument('--rom',choices=['neo_3_15','neo_3_01'],default='neo_3_15')
parser.add_argument('--verify-only', type=Path, help='recheck retained RAM/LCD assertions without running the guest')
parser.add_argument('--case', choices=['packed-portable', 'word-limit', 'word-menu', 'catalog', 'catalog-limit', 'fonts', 'fonts-resume', 'fonts-scroll', 'fonts-system', 'fonts-initial', 'fonts-wordtools', 'fonts-fixed', 'fonts-no-providers', 'fonts-usb', 'word-parity', 'word-services', 'word-missing', 'spelling', 'thesaurus', 'thesaurus-spanish', 'history', 'history-pressure', 'history-search', 'history-manager', 'history-memory', 'history-large', 'history-malformed', 'history-bytes', 'history-input', 'history-budget', 'history-recovery', 'history-settings', 'history-resume', 'search', 'foundation', 'files', 'stock', 'adopt', 'rollback', 'resume', 'protected', 'memory', 'viewport', 'usb', 'settings', 'manager', 'markdown', 'lists', 'editing', 'punctuation', 'markdown-edges', 'markdown-large', 'markdown-capacity', 'markdown-incremental', 'splice', 'splice-memory', 'splice-limits', 'splice-long', 'typing-cost', 'wrap-cost', 'scroll-cost', 'prescroll', 'paste-fallback', 'paste-fallback-styled', 'layout'], default='foundation')
parser.add_argument('--session', type=Path, help='clone only a disposable test session, never a user session')
parser.add_argument('--stock',action='store_true',help='use original AlphaWord for the layout comparison')
parser.add_argument('--styled',action='store_true',help='exercise USB/updater transfers with visible Markdown source')
parser.add_argument('--font',choices=['terminal','sans'],default='terminal',help='verified terminal or four-face Sans Small profile')
parser.add_argument('--fixed-font',choices=['Small','Tiny'],default='Tiny')
parser.add_argument('--dictionary',choices=['small','large','spanish','none'],default='small')
parser.add_argument('--private', action='store_true')
parser.add_argument('--image-dir',type=Path,help='reuse an immutable directory containing BetaWriter.elf and BetaWriter.OS3KApp; requires --no-build')
parser.add_argument('--no-build', action='store_true', help='reuse matching existing writer and font builds')
parser.add_argument('--rebuild-registry', action='store_true', help='replace fixture in its original flash slot and invalidate only native A5 initialization; NOT an installer test')
args = parser.parse_args()
if args.verify_only:
    from writer_assertions import verify
    verify(args.verify_only.resolve())
    print('PASS retained native writer assertions', args.verify_only)
    sys.exit(0)
if not args.output: parser.error('--output is required')
out = args.output.resolve()
out.mkdir(parents=True, exist_ok=False)
if args.stock and args.case not in ('layout','typing-cost','wrap-cost','scroll-cost','word-parity'):parser.error('--stock is reserved for layout/typing-cost/wrap-cost/scroll-cost')
if args.case=='word-parity' and not args.stock:parser.error('word-parity requires --stock')
stock = args.case in ('stock', 'rollback') or args.stock
if args.private and stock:
    parser.error('stock fixtures use A000')
legacy_rom=args.rom=='neo_3_01'
if legacy_rom and (args.case not in ('word-menu','packed-portable') or not args.no_build or args.private or args.session):parser.error('Neo 3.01 acceptance currently requires word-menu/packed-portable, --no-build and an immutable portable image')
if args.image_dir and not args.no_build:parser.error('--image-dir requires --no-build')
built = args.image_dir.resolve() if args.image_dir else APP/'build'/('private' if args.private else 'a000')
with (out/'build.log').open('w') as log:
    if not stock and not args.no_build:
        subprocess.run(['make', '-C', str(APP), 'PRODUCTION='+str(int(not args.private))],
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    if not args.no_build: subprocess.run(['make', '-C', str(REPO/'fonts'), *(['READER_FAMILY=Sans','READER_LINES=5'] if args.font=='sans' else ['FONT=Medium']),
                    'build/BetaWiseSans-Small/BetaWiseSans-Small.OS3KApp' if args.font=='sans' else 'build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.OS3KApp'],
                   stdout=log, stderr=subprocess.STDOUT, check=True)
fw = ROOT/'Ghidra/Alphasmart Neo/SmartApplets'
mame = ROOT/'mame/mame'
prepare_session(out, fw, 'extra', mame, images=[])
if legacy_rom:
    entry=next(e for e in json.loads((REPO/'research/abi-audit/rom-inventory.json').read_text())if e['name']=='neo_3_01')
    system=(ROOT/entry['path']).read_bytes();assert hashlib.sha256(system).hexdigest()==entry['sha256']
    small=(ROOT/entry['path']).parent/'SMALLOS3KNeoROM.OS3KOS'
    legacy_flash=bytearray(b'\xff'*0x400000);legacy_flash[:small.stat().st_size]=small.read_bytes()
    legacy_flash[0x1c0000:0x200000]=system[:0x40000]
    legacy_flash[0x6000:0x6014]=system[0x40000:0x40014]
    (out/'nvram/asneo/flashnv').write_bytes(legacy_flash)
    (out/'rom-profile.json').write_text(json.dumps(dict(name=args.rom,sha256=entry['sha256']))+'\n')

if args.session:
    if not (args.session/'checks.json').is_file() or not (args.session/'results.json').is_file():
        parser.error('--session requires a completed disposable writer test')
    shutil.copyfile(args.session/'nvram/asneo/ramnv', out/'nvram/asneo/ramnv')
if args.rebuild_registry:
    if not args.session: parser.error('--rebuild-registry requires a disposable --session')
    ram_path=out/'nvram/asneo/ramnv'
    ram=bytearray(ram_path.read_bytes())
    (out/'input-ram.bin').write_bytes(ram)
    assert ram[0x35f6:0x35f8]==bytes.fromhex('0d89'),'file directory must remain valid'
    ram[0x35f8:0x35fa]=bytes(2)
    ram_path.write_bytes(ram)
    (out/'registry-fixture.json').write_text(json.dumps(dict(
        scope='Test-only in-place flash replacement and A5 initialization invalidation; valid file directory retained; not native installation',
        addresses=[0x35f8],before=(out/'input-ram.bin').read_bytes()[0x35f8:0x35fa].hex(),after='0000'))+'\n')
font = REPO/('fonts/build/BetaWiseSans-Small/BetaWiseSans-Small.OS3KApp' if args.font=='sans' else 'fonts/build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.OS3KApp')
(out/'font-profile.json').write_text(json.dumps(dict(kind='system' if legacy_rom else args.font,height=16 if legacy_rom else 13 if args.font=='sans' else 8))+'\n')
if args.font=='sans':
    (out/'font-bdfs').mkdir()
    for face in ('Regular','Bold','Italic','BoldItalic'):
        name=f'BetaWiseSans-Small-{face}.bdf'
        shutil.copyfile(REPO/'fonts/build/bdf/BetaWiseSans'/name,out/'font-bdfs'/name)

applet = fw/'alphawordplus.os3kapp' if stock else built/'BetaWriter.OS3KApp'
flash = bytearray((out/'nvram/asneo/flashnv').read_bytes())
if not legacy_rom:flash[0x70000:] = b'\xff'*(len(flash)-0x70000)
images = ([fw/'alphawordplus.os3kapp', applet] if args.private else [applet])+[font]
if args.case in ('fonts','fonts-resume','fonts-scroll','fonts-system','fonts-wordtools','fonts-fixed','fonts-no-providers'):
    from bible_fonts import FONT_FILES, font_image
    (out/'font-bdfs').mkdir(exist_ok=True)
    for family in ('Book','Sans','Serif','Mono'):
        for size in ('Large','Medium','Small','Tiny'):
            for face in ('Regular','Bold','Italic','BoldItalic'):
                name=f'BetaWise{family}-{size}-{face}.bdf'
                shutil.copyfile(REPO/'fonts/build/bdf'/f'BetaWise{family}'/name,out/'font-bdfs'/name)
    images=[applet]+sorted(fw.glob('neofont*.os3kapp'))+[font_image(key) for key in FONT_FILES if '_' in key]+[REPO/'fonts/build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.OS3KApp']

if args.case in ('packed-portable','word-limit','word-menu','word-services','spelling','thesaurus','thesaurus-spanish','word-parity','fonts-wordtools') and args.dictionary!='none':
    images += [fw/('spellcheck_large_usa.os3kapp'if args.dictionary=='large'else'spellcheck_small_usa.os3kapp'),fw/('thesaurusspanishtoeng.os3kap'if args.dictionary=='spanish'else'thesaurus_large_usa.os3kapp'if args.dictionary=='large'else'thesaurus_small_usa.os3kapp')]
if args.case=='fonts-fixed':images[-1]=REPO/f'fonts/build/BetaWiseTerminal-{args.fixed_font}/BetaWiseTerminal-{args.fixed_font}.OS3KApp'
if args.case=='fonts-no-providers':images=[applet]
offset = 0x8000 if legacy_rom else 0x70000
if args.rebuild_registry:
    original=(out/'input-ram.bin').read_bytes()
    flash=bytearray((args.session/'nvram/asneo/flashnv').read_bytes())
    headers=[]
    for i in range(1,32):
        address=int.from_bytes(original[0xe0a+4*i:0xe0e+4*i],'big')
        if 0x470000<=address<0x800000: headers.append(address-0x400000)
    slot=next(p for p in headers if int.from_bytes(flash[p+20:p+22],'big')==0xa000)
    end=min([p for p in headers if p>slot]+[len(flash)])
    data=applet.read_bytes()
    if len(data)>end-slot: parser.error('replacement does not fit original fixture flash slot')
    total_ram=sum(int.from_bytes(flash[p+8:p+12],'big') for p in headers if p!=slot)+int.from_bytes(data[8:12],'big')
    assert int.from_bytes(original[0x35de:0x35e2],'big')<=0x7d800-total_ram,'fixture floor too high for replacement'
    flash[slot:end]=b'\xff'*(end-slot)
    flash[slot:slot+len(data)]=data
else:
    for image in images:
        data = image.read_bytes()
        assert data[:4] == bytes.fromhex('c0ffeead') and int.from_bytes(data[4:8], 'big') == len(data)
        flash[offset:offset+len(data)] = data
        offset += len(data)
(out/'nvram/asneo/flashnv').write_bytes(flash)
(out/'artifacts').mkdir()
if args.rebuild_registry:
    artifact_offsets=headers
else:
    artifact_offsets=[];p=0x8000 if legacy_rom else 0x70000
    for image in images: artifact_offsets.append(p);p+=len(image.read_bytes())
for p in artifact_offsets:
    size=int.from_bytes(flash[p+4:p+8],'big');ident=int.from_bytes(flash[p+20:p+22],'big')
    (out/'artifacts'/f'applet-{ident:04x}.OS3KApp').write_bytes(flash[p:p+size])
symbols = {}
if not stock:
    elf = built/'BetaWriter.elf'
    shutil.copyfile(elf, out/elf.name)
    symbols = {line.split()[2]: int(line.split()[0],16)&0x7fffffff
               for line in subprocess.check_output(['m68k-linux-gnu-nm', str(elf)],text=True).splitlines()
               if len(line.split()) == 3}
    assert all(name in symbols for name in ('g_workspaces','g_writer_magic','g_active_slot','g_mode','g_error','g_focus_count'))

def typing(text):
    mapping = {'!': ['Left Shift','1'], '\t': 'Tab', ' ': 'Space', '\n': 'Enter', '\r': 'Enter', '*': ['Left Shift', '8'], '_': ['Left Shift', 'Minus'],
               '#': ['Left Shift', '3'], '>': ['Left Shift', 'Period'], '+': ['Left Shift', 'Equals'],
               '-': 'Minus', '.': 'Period', ',': 'Comma', '`': 'Grave', '\\': 'Backslash',
               '"': ['Left Shift', 'Quote'], "'": 'Quote', ':': ['Left Shift', 'Semicolon'],
               '/': 'Slash', '@': ['Left Shift', '2'], '(': ['Left Shift', '9'], ')': ['Left Shift', '0']}
    return [mapping.get(c, ['Left Shift', c] if c.isupper() else c.upper()) for c in text]

checks=[]
def check(name, keys, text, **kw):
    if args.styled and args.case in ('usb','manager','fonts-usb') and text.startswith('**'):
        end=text.index('**',2)
        styled=[('**',0),(text[2:end],1),(text[end:],0)]
        kw.setdefault('source_render',styled)
        if 'screen' not in kw:kw.setdefault('render',styled)
    if args.font=='terminal' and 'document_font' not in kw and 'caret' in kw and '\t' not in text and '\r' not in text and len(text)<=43:
        kw.setdefault('cursor',[kw['caret']*6,0])
    checks.append(dict(name=name,keys=keys,text=text,mode=kw.pop('mode',0),**kw))

if args.case in ('markdown','lists','editing','punctuation'):
    base_check=check
    def native(text):return text.encode('cp1252').decode('latin1')
    def check(name,keys,text,render=None,**kw):
        text=native(text)
        kw.pop('empty_file',None)
        if 'clip' in kw:kw['clipboard_source']=kw.pop('clip')
        if 'caret_chars' in kw:kw['caret']=kw.pop('caret_chars')
        if render is not None:kw['render']=[(native(t),f)for t,f in render]
        if kw.get('selection'):
            regions={'Reverse selection':[4,7],'Forward selection':[0,3],'Select just styled letters':[2,6]}
            kw['invert']=regions.get(name,[0,len(text)])
            if render is None:
                if name=='Copy source markers':render=[('**',0),('bold',1),('** plain *',0),('italic',2),('* ***',0),('both',3),('*** next',0)]
                elif name=='Select just styled letters':render=[('**',0),('bold',1),('**',0)]
                else:render=[(text,0)]
                kw['render']=[(t,f)for t,f in render]
        base_check(name,keys,text,**kw)
    if args.case == 'markdown':
        source = '**bold** plain *italic* ***both***'
        render = [('**', 0), ('bold', 1), ('** plain *', 0), ('italic', 2), ('* ***', 0), ('both', 3), ('***', 0)]
        check('Visible emphasis markers and all four faces', typing(source), source, render)
        check('Typing after a closing marker', typing(' next'), source+' next', render+[(' next', 0)])
        check('Underscore markers remain visible', ['File 2']+typing('_italic_ __bold__'), '_italic_ __bold__', [('_', 0), ('italic', 2), ('_ __', 0), ('bold', 1), ('__', 0)])
        check('Heading keeps its prefix', ['File 3']+typing('# title'), '# title', [('# title', 1)])
        check('Quote prefix remains visible', ['Enter']+typing('> words'), '# title\r> words', [('# title', 1), ('\r> ', 0), ('words', 2)])
        check('Copy source markers', ['File 1', ['Left Ctrl', 'A'], ['Left Ctrl', 'C']], source+' next', clip=native(source+' next'), selection=True)
        check('Leave styled selection',['File 2'],'_italic_ __bold__',[('_',0),('italic',2),('_ __',0),('bold',1),('__',0)])
        check('Restore styled selection',['File 1'],source+' next',render+[(' next',0)],selection=True)
        check('Delete entire styled source', ['Delete'], '', [], empty_file=True)
        check('Code keeps markup literal', typing('`**code**` snake_case_name'), '`**code**` snake_case_name', [('`**code**` snake_case_name', 0)])
    elif args.case == 'lists':
        check('Bullet source', typing('- first'), '- first', [('- first', 0)])
        check('Continue bullet', ['Enter']+typing('second'), '- first\r- second', [('- first\r- second', 0)])
        check('New empty item', ['Enter'], '- first\r- second\r- ', [('- first\r- second\r- ', 0)])
        check('Enter exits empty item', ['Enter'], '- first\r- second\r', [('- first\r- second\r', 0)])
        check('Numbered item', ['File 2']+typing('9. nine'), '9. nine', [('9. nine', 0)])
        check('Increment numbered item', ['Enter']+typing('ten'), '9. nine\r10. ten', [('9. nine\r10. ten', 0)])
        check('Indented plus item', ['File 3']+typing('  + first'), '  + first', [('  + first', 0)])
        check('Continue indentation', ['Enter']+typing('second'), '  + first\r  + second', [('  + first\r  + second', 0)])
        check('Fence disables lists', ['File 4']+typing('```\n- first\nsecond'), '```\r- first\rsecond', [('```\r- first\rsecond', 0)])
    elif args.case == 'editing':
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
        base_check('Tab replaces selection',[['Left Ctrl','A'],'Tab'],'\t',screen='',caret=1)
    elif args.case == 'punctuation':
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
        check('Quotes within visible emphasis',['File 8']+typing('**"bold"**'),'**“bold”**',[('**',0),('“bold”',1),('**',0)])
        check('Nested single and double quotes',[['Left Ctrl','A'],'Delete']+typing('"\'word\'"'),'“‘word’”',[('“‘word’”',0)])
        check('Copy keeps smart punctuation bytes',[['Left Ctrl','A'],['Left Ctrl','C']],'“‘word’”',clip=native('“‘word’”'),selection=True)
        check('Escaped quote stays straight',[['Left Ctrl','A'],'Delete']+typing('\\"literal'),'\\"literal',[('\\"literal',0)])
elif args.case == 'search':
    source='one ONE stone one'
    check('Search source',typing(source)+[['Left Ctrl','A'],['Left Ctrl','C'],'Right'],source,caret=len(source))
    check('Find wraps case insensitive',[['Left Ctrl','F']]+typing('one')+['Enter'],source,caret=3,selection=True,invert=[0,3])
    check('Find again case insensitive',[['Left Ctrl','G']],source,caret=7,selection=True,invert=[4,7])
    check('Find dialog uses system font',[['Left Ctrl','F']],source,mode=7,ui_cursor=[66,16],screen='Find  Case:off Word:off\nFind:[one                              ]\nCtrl-T:case  Ctrl-W:whole word\nEnter:find Tab:field Esc:cancel')
    check('Cancel leaves selection',['Escape'],source,caret=7,selection=True,invert=[4,7])
    check('Whole word skips substring',[['Left Ctrl','F'],['Left Ctrl','W'],'Enter'],source,caret=17,selection=True,invert=[14,17])
    check('Case sensitive whole word wraps',[['Left Ctrl','F'],['Left Ctrl','T'],'Enter'],source,caret=3,selection=True,invert=[0,3])
    check('Replace all',[['Left Ctrl','Left Shift','F'],'Tab']+typing('two')+['Enter','Down','Down','Enter'], 'two ONE stone two',mode=10,screen='Find / Replace\n2 replacements\n\nEscape:back  Enter:back')
    check('Return to replacement document',['Escape'],'two ONE stone two',caret=17)
    check('Continue editing after replace all',typing('!'),'two ONE stone two!',caret=18)
    check('Prepare styled replacement',['File 2']+typing('**one** one'),'**one** one',render=[('**',0),('one',1),('** one',0)])
    check('Replace styled and plain matches',[['Left Ctrl','Left Shift','F'],'Enter','Down','Down','Enter'],'**two** two',mode=10,screen='Find / Replace\n2 replacements\n\nEscape:back  Enter:back')
    check('Replacement retains source formatting',['Escape'],'**two** two',render=[('**',0),('two',1),('** two',0)])
    check('Find replacement source',[['Left Ctrl','F'],'Clear File']+typing('two')+['Enter'],'**two** two',render=[('**',0),('two',1),('** two',0)],selection=True,invert=[2,5])
    check('Replace selected match and find next',[['Left Ctrl','Left Shift','F'],'Tab','Clear File']+typing('new')+['Enter','Down','Enter'],'**new** two',render=[('**',0),('new',1),('** two',0)],selection=True,invert=[8,11])
    check('Delete matches with empty replacement',[['Left Ctrl','Left Shift','F'],'Tab','Clear File','Enter','Down','Down','Enter'],'**new** ',mode=10,screen='Find / Replace\n1 replacements\n\nEscape:back  Enter:back')
    check('Search failure preserves source',['Escape',['Left Ctrl','F'],'Clear File']+typing('missing')+['Enter'],'**new** ',mode=10,screen='Find / Replace\nNo match found\n\nEscape:back  Enter:back')
    long_query='abcdefghij'*10
    check('100 character field limit',['Escape',['Left Ctrl','F'],'Clear File']+typing(long_query+'EXTRA'),'**new** ',mode=7,screen='Find  Case:on Word:on\nFind:<'+long_query[-32:]+' ]\nCtrl-T:case  Ctrl-W:whole word\nEnter:find Tab:field Esc:cancel')
    check('Cancel long search',['Escape'],'**new** ',render=[('**',0),('new',1),('** ',0)])
    repeated_query='i'*100
    repeated_source=repeated_query+'\r'+repeated_query
    # Terminal forces a 100-character word into 44/44/12 cells. Sans Small's
    # reviewed regular i is two pixels wide, so each query fits one row.
    display_line=repeated_query if args.font=='sans' else 'i'*44+'\r'+'i'*44+'\r'+'i'*12
    display=display_line+'\r'+display_line
    first_end=len(display_line)
    first_cursor=[200,0] if args.font=='sans' else [72,16]
    second_cursor=[200,13] if args.font=='sans' else [72,40]
    long_view=dict(screen=display,source_render=[(repeated_source,0)],viewport=0)
    check('Prepare full matcher ring',['File 3','End'],repeated_source,fixture=dict(slot=3,text=repeated_source),caret=201,cursor=second_cursor,**long_view)
    check('Find full length repeated query',[['Left Ctrl','F'],'Clear File']+typing(repeated_query)+['Enter'],repeated_source,caret=100,selection=True,invert=[0,first_end],cursor=first_cursor,**long_view)
    check('Find again rebuilds borrowed matcher',[['Left Ctrl','G']],repeated_source,caret=201,selection=True,invert=[first_end+1,len(display)],cursor=second_cursor,**long_view)
    check('Native action dialog overwrites matcher storage',[['Left Ctrl','Left Shift','F'],'Enter','Escape'],repeated_source,caret=201,selection=True,invert=[first_end+1,len(display)],cursor=second_cursor,**long_view)
    check('Find again after native table reuse',[['Left Ctrl','G']],repeated_source,caret=100,selection=True,invert=[0,first_end],cursor=first_cursor,**long_view)
elif args.case == 'fonts':
    source='**a** *b*'
    chord=['Left Ctrl','Left Alt','Command','F']
    check('Styled source and old chord ignored',typing(source)+[['Left Ctrl','Left Alt','F']],source,render=[('**',0),('a',1),('** *',0),('b',2),('*',0)],caret=9)
    history_reference=1
    def picker(name,keys,family,ident,target=5):
        check(name,keys,source,mode=13,family_picker=dict(family=family,id=ident,target=target,opened=chord in keys,title='Enter:use  Esc:cancel'),same_transactions_as=history_reference,callback_budget=dict(message=0x21,milliseconds=300))
    picker('Open owned font picker',[chord],4,0xa1f0,8)
    picker('First family closest to eight',['Home'],0,0xaffb,8)
    picker('Five-line Book',['Left'],0,0xaffa,5)
    picker('Four-line Book',['Left'],0,0xaff9,4)
    picker('Three-line Book',['Left'],0,0xaff8,3)
    picker('Keep three lines across family',['Down'],1,0xaffc,3)
    picker('Sans three lines',['Down'],2,0xaff4,3)
    picker('Sans four lines',['Right'],2,0xaff5,4)
    picker('Sans five lines',['Right'],2,0xaff6,5)
    picker('Sans six lines',['Right'],2,0xaff7,6)
    picker('Cancel browsing leaves font',['Escape',chord],4,0xa1f0,8)
    picker('Select System family',['End'],6,0x10000,8)
    picker('System seven lines',['Left','Right'],6,0x10000,7)
    check('Apply System small',['Enter'],source,document_font='system-small',font_height=9,same_transactions_as=1)
    check('Typing after font change',typing('x'),source+'x',document_font='system-small',font_height=9)
    check('Undo after font change',[['Left Ctrl','Z']],source,document_font='system-small',font_height=9,caret=9)
    history_reference=17
    picker('Reopen retained System small',[chord],6,0x10000,7)
    picker('Select fixed System',['Left'],6,0,4)
    check('Apply fixed System',['Enter'],source,document_font='system',font_height=16,same_transactions_as=17)
    picker('Reopen fixed System',[chord],6,0,4)
    picker('Last family',['Home'],0,0xaff9,4)
    picker('Select mixed-face Sans',['Down','Down','Right'],2,0xaff6,5)
    check('Apply five-line Sans',['Enter'],source,document_font='sans_small',font_height=13,same_transactions_as=17)
    check('Selection across faces',[['Left Shift','Home']],source,document_font='sans_small',font_height=13,selection=True,invert=[0,9],caret=0)
    check('Font change preserves selected range',[chord,'Home','Enter'],source,document_font='book_small',font_height=13,selection=True,invert=[0,9],caret=0,same_transactions_as=17)
    check('Selection replacement keeps journal',typing('z'),'z',document_font='book_small',font_height=13)
    check('Undo across font choice',[['Left Ctrl','Z']],source,document_font='book_small',font_height=13,selection=True,invert=[0,9])
    check('Inactive workspace inherits owned font',['File 2']+typing('second'),'second',document_font='book_small',font_height=13)
    check('Returning workspace keeps owned font',['File 1'],source,document_font='book_small',font_height=13,selection=True,invert=[0,9])
    check('Native focus return keeps preference',[],source,document_font='book_small',font_height=13,selection=True,invert=[0,9],fixture=dict(transport=[dict(message=0x1a,reply=0),dict(message=0x19,reply=0)]))
    check('Explicit System font selection',[chord,'End','Left','Enter'],source,document_font='system',font_height=16,selection=True,invert=[0,9])

    matrix_reference=len(checks)
    history_reference=matrix_reference
    for family_index,family in enumerate(('book','mono','sans','serif')):
        for size_index,(size,height) in enumerate((('large',21),('medium',16),('small',13),('tiny',11))):
            keys=[chord,'Home']+['Left']*3+['Down']*family_index+['Right']*size_index+['Enter']
            check(f'Apply {family} {size} with selection',keys,source,document_font=f'{family}_{size}',font_height=height,selection=True,invert=[0,9],same_transactions_as=matrix_reference)
    for step,(name,height) in enumerate((('extra',32),('very',21),('large',16),('medium',13),('small',11))):
        keys=[chord,'End','Up']+['Left']*5+['Right']*step+['Enter']
        check(f'Apply vendor {name} with selection',keys,source,document_font=f'vendor_{name}',font_height=height,selection=True,invert=[0,9],same_transactions_as=matrix_reference)
        if step==0:
            check('Find dialog stays readable with two-line font',[['Left Ctrl','F']],source,mode=7,screen='Find  Case:off Word:off\nFind:[                                 ]\nCtrl-T:case  Ctrl-W:whole word\nEnter:find Tab:field Esc:cancel',document_font='vendor_extra',font_height=32)
            check('Cancel Find retains large-font selection',['Escape'],source,document_font='vendor_extra',font_height=32,selection=True,invert=[0,9],same_transactions_as=matrix_reference)
            check('File dialog stays readable with two-line font',[['Left Ctrl','O']],source,mode=2,screen='Open document\nNo named documents\n\nEscape:cancel',document_font='vendor_extra',font_height=32)
            check('Cancel file list retains large-font selection',['Escape'],source,document_font='vendor_extra',font_height=32,selection=True,invert=[0,9],same_transactions_as=matrix_reference)

    check('Restore owned Book preference',[chord,'Home','Left','Enter'],source,document_font='book_small',font_height=13,selection=True,invert=[0,9])
    check('Disabled provider falls back safely',[],source,document_font='system',font_height=16,selection=True,invert=[0,9],fixture=dict(font_change=True,transport=[dict(provider_mask=0xaffa,disabled=True),dict(command=True,message=0x1b,parameter=0xfc,reply=0)]))
    picker('Disabled provider picker highlights active fallback',[chord],6,0,4)
    check('Cancel retains unavailable provider preference',['Escape'],source,document_font='system',font_height=16,selection=True,invert=[0,9])
    check('Reenabled identity restores preference',[],source,document_font='book_small',font_height=13,selection=True,invert=[0,9],fixture=dict(font_change=True,transport=[dict(provider_mask=0xaffa,disabled=False),dict(command=True,message=0x1b,parameter=0xfc,reply=0)]))
    previous=len(checks)
    check('Font refusal preserves low-memory files',[chord,'End','Enter'],source,mode=5,error=0x01000001,preserve_from=previous,fixture=dict(pressure=True),screen='BetaWriter\nNot enough file memory\n\nEscape:back  File keys:switch')
    check('Release font pressure',[],source,mode=5,fixture=dict(release_pressure=True),screen='BetaWriter\nNot enough file memory\n\nEscape:back  File keys:switch')
    check('Low-memory refusal retains chosen font',['Escape'],source,document_font='book_small',font_height=13,selection=True,invert=[0,9])
elif args.case == 'fonts-scroll':
    chord=['Left Ctrl','Left Alt','Command','F']
    line='a'*20
    source=(line+'\r')*6
    check('Choose Book before scrolling',[chord,'Home','Left','Enter'],'',document_font='book_small',font_height=13)
    check('Scrolled end with five-line font',['File 3','End'],source,fixture=dict(slot=3,text=source),document_font='book_small',font_height=13,screen=(line+'\n')*4,caret=126,viewport=42)
    check('Larger font keeps caret visible',[chord,'Left','Enter'],source,document_font='book_medium',font_height=16,screen=(line+'\n')*3,caret=126,viewport=63)
    check('Smaller font shows more context',[chord,'Right','Right','Enter'],source,document_font='book_tiny',font_height=11,screen=(line+'\n')*5,caret=126,viewport=21)
    check('Typing after scrolled font change',typing('end'),source+'end',document_font='book_tiny',font_height=11,screen=(line+'\n')*5+'end',caret=129,viewport=21)
    check('Undo at scrolled position',[['Left Ctrl','Z']],source,document_font='book_tiny',font_height=11,screen=(line+'\n')*5,caret=126,viewport=21)
    check('Native end redraw has no lost text',['End'],source,document_font='book_tiny',font_height=11,screen=(line+'\n')*5,caret=126,viewport=21)
elif args.case == 'fonts-system':
    chord=['Left Ctrl','Left Alt','Command','F']
    check('Configured editor font is applet-owned',typing('abc'),'abc',document_font='terminal',font_height=8)
    check('Owned choice uses standard shortcut',[chord,'Home','Left','Enter'],'abc',document_font='book_small',font_height=13)
    check('Explicit built-in small choice',[chord,'End','Right','Enter'],'abc',document_font='system-small',font_height=9)
    check('S has no action in font picker',[chord,'S','Escape'],'abc',document_font='system-small',font_height=9)
    check('Refresh does not restore legacy preference',[],'abc',document_font='system-small',font_height=9,fixture=dict(transport=[dict(command=True,message=0x1b,parameter=0xfc,reply=0)]))
    check('Other workspace uses chosen font',['File 2']+typing('next'),'next',document_font='system-small',font_height=9)
elif args.case == 'fonts-initial':
    if not args.private:parser.error('fonts-initial uses the private fixture beside original AlphaWord')
    check('Capture initial non-default ROM preference',typing('abc'),'abc',document_font='terminal',font_height=8)
    check('ROM changes elsewhere do not change BetaWriter',
          ['Applets','Home','Enter',['Left Ctrl','Left Alt','Command','F'],'Home','Enter','Applets','Down','Enter'],
          'abc',document_font='terminal',font_height=8)
    check('New workspace uses captured preference',['File 2']+typing('next'),'next',document_font='terminal',font_height=8)
    check('Return to original captured font',['File 1'],'abc',document_font='terminal',font_height=8)
elif args.case == 'fonts-wordtools':
    chord=['Left Ctrl','Left Alt','Command','F']
    check('Owned font for dictionary workflows',[chord,'Home','Left','Enter'],'',document_font='book_small',font_height=13)
    check('Owned styled spelling source',typing('**runn**'),'**runn**',document_font='book_small',font_height=13,render=[('**',0),('runn',1),('**',0)])
    check('Suggestions retain owned document font',['Spell Check'],'**runn**',mode=12,word_phase=2,screen='Spelling: runn\n> run\nruin\nI:ignore E:edit C:context A:add',document_font='book_small',font_height=13)
    check('Native spelling correction with owned font',['Enter'],'**run**',mode=12,word_phase=10,screen='Spell Check\nSpell check complete\n\nEnter:continue  Escape:back',document_font='book_small',font_height=13)
    check('Return to owned styled document',['Escape'],'**run**',document_font='book_small',font_height=13,render=[('**',0),('run',1),('**',0)])
    check('Undo with owned dictionary font',[['Left Ctrl','Z']],'**runn**',document_font='book_small',font_height=13,selection=True,invert=[2,6],render=[('**',0),('runn',1),('**',0)])
    check('Owned styled thesaurus source',['File 2']+typing('**happy**')+['Home','Right','Right'],'**happy**',document_font='book_small',font_height=13,render=[('**',0),('happy',1),('**',0)])
    check('Thesaurus replacement keeps owned font',[['Left Ctrl','T'],'Enter','Enter','Enter','Enter'],'**pleasant**',document_font='book_small',font_height=13,render=[('**',0),('pleasant',1),('**',0)])
    check('Undo thesaurus in owned font',[['Left Ctrl','Z']],'**happy**',document_font='book_small',font_height=13,selection=True,invert=[2,7],render=[('**',0),('happy',1),('**',0)])
    check('Shared search scratch after dictionary tools',[['Left Ctrl','F']]+typing('happy')+['Enter'],'**happy**',document_font='book_small',font_height=13,selection=True,invert=[2,7],render=[('**',0),('happy',1),('**',0)])
    check('Find Again after shared word storage',[['Left Ctrl','G']],'**happy**',document_font='book_small',font_height=13,selection=True,invert=[2,7],render=[('**',0),('happy',1),('**',0)])
elif args.case == 'fonts-fixed':
    chord=['Left Ctrl','Left Alt','Command','F'];height=7 if args.fixed_font=='Small'else 6
    source='abc'
    check('Inherited fixed font',typing(source),source,document_font='terminal',font_height=height,caret=3)
    check('Fixed font can switch to built-in small',[chord,'End','Enter'],source,document_font='system-small',font_height=9,caret=3)
    check('Fixed font returns through family picker',[chord,'Home']+['Down']*4+['Enter'],source,document_font='terminal',font_height=height,caret=3)
    check('Typing in dense fixed font',typing(' x'),source+' x',document_font='terminal',font_height=height,caret=5)
    check('Undo in dense fixed font',[['Left Ctrl','Z']],source,document_font='terminal',font_height=height,caret=3)
    check('Dense fixed font applies to workspace',['File 2']+typing('next'),'next',document_font='terminal',font_height=height,caret=4)
elif args.case == 'fonts-no-providers':
    chord=['Left Ctrl','Left Alt','Command','F'];source='abc'
    check('Built-in font without providers',typing(source),source,document_font='system',font_height=16,caret=3)
    check('Built-in small without providers',[chord,'Right','Enter'],source,document_font='system-small',font_height=9,caret=3)
    check('Built-in normal without providers',[chord,'End','Left','Enter'],source,document_font='system',font_height=16,caret=3)
    check('Empty family navigation stays bounded',[chord,'Home','Down','Up','Left','Escape'],source,document_font='system',font_height=16,caret=3)
    check('S cannot change built-in selection',[chord,'S','Escape'],source,document_font='system',font_height=16,caret=3)
elif args.case == 'fonts-resume':
    if not args.session:parser.error('fonts-resume requires --session')
    source='**a** *b*'
    check('Owned font survives native restart',[],source,document_font='book_small',font_height=13,selection=True,invert=[0,9])
    check('Font applies to restored second workspace',['File 2'],'second',document_font='book_small',font_height=13)
    for slot in range(3,9):
        check(f'Owned font initializes restored workspace {slot}',[f'File {slot}'],'',document_font='book_small',font_height=13)
    check('Restore source after restart',['File 1'],source,document_font='book_small',font_height=13,selection=True,invert=[0,9])
elif args.case == 'word-parity':
    check('Capitalized word source',typing('Happy')+['Home'],'Happy')
    check('Capitalized thesaurus replacement',[['Left Ctrl','T'],'Enter','Enter','Enter','Enter'],'pleasant')
    check('Selected spelling source',['File 2']+typing('runn cat runn')+[['Left Shift','Left']]*4,'runn cat runn',selection=True,invert=[9,13])
    check('Selection replace-all policy',[['Left Ctrl','Spell Check'],['Left Ctrl','Enter']],'runn cat runn',native_dialog=True,screen='\"runn\" occurs 1 more time in this\nselection.  Replace all occurrences\nwith \"run\"?\n     (Press y for yes)(Press n for no)')
    check('Confirm original replace-all',typing('y')+['Escape'],'runn cat run')
elif args.case == 'word-missing':
    check('Source without dictionary providers',typing('runn'),'runn')
    check('Missing spell provider',['Spell Check'],'runn',mode=12,word_phase=10,screen='Spell Check\nSpellCheck SmartApplet not found\n\nEnter:continue  Escape:back')
    check('Cancel missing spelling service',['Escape'],'runn')
    check('Missing thesaurus provider',[['Left Ctrl','T']],'runn',mode=12,word_phase=10,screen='Thesaurus\nThesaurus SmartApplet not found\n\nEnter:continue  Escape:back')
    check('Cancel missing thesaurus',['Escape'],'runn')
elif args.case == 'spelling':
    source='runn cat runn'
    prompt='Spelling: runn\n> run\nruin\nI:ignore E:edit C:context A:add'
    complete='Spell Check\nSpell check complete\n\nEnter:continue  Escape:back'
    check('Spelling source',typing(source),source,fixture=dict(master_password='secret',transport=[dict(master_check=True,native=0xa24c,expected_low_byte=1)]))
    check('Native spelling suggestions',['Spell Check'],source,mode=12,word_phase=2,screen=prompt)
    check('Word context is read only',typing('c'),source,mode=12,word_phase=4,document_view=True,selection=True,invert=[0,4])
    check('Return from context',['Space'],source,mode=12,word_phase=2,screen=prompt)
    check('Edit spelling',typing('e'),source,mode=12,word_phase=3,screen='Edit spelling\nNew:[runn                              ]\n\nEnter:accept  Escape:cancel')
    check('Refresh editable spelling field',[],source,mode=12,word_phase=3,screen='Edit spelling\nNew:[runn                              ]\n\nEnter:accept  Escape:cancel',fixture=dict(transport=[dict(borrow_clobber=True),dict(message=0x1b,reply=0)]))
    check('Edited word and next error',['Clear File']+typing('run')+['Enter'],'run cat runn',mode=12,word_phase=2,screen=prompt)
    check('Cancel at next error',['Escape'],'run cat runn',selection=True,invert=[8,12])
    check('Undo spelling correction',[['Left Ctrl','Z']],source,selection=True,invert=[0,4])
    check('Redo spelling correction',[['Left Ctrl','Y']],'run cat runn')
    check('Ignore all remaining errors',['Spell Check',['Left Ctrl','I']],'run cat runn',mode=12,word_phase=10,screen=complete)
    check('Completion returns automatically',[],'run cat runn',selection=True,invert=[8,12])
    check('Idle policy restored after completion',[],'run cat runn',selection=True,invert=[8,12],fixture=dict(transport=[dict(native=0xa174,args=[],expected_low_byte=1)]))
    check('Return after completion',['Escape'],'run cat runn')
    check('Prepare replace all',['File 2']+typing('runn runn stone'),'runn runn stone')
    check('Replace all whole words',['Spell Check',['Left Ctrl','Enter']]+typing('y'),'run run stone',mode=12,word_phase=10,screen=complete)
    check('Undo last replaced word',['Escape',['Left Ctrl','Z']],'run runn stone',selection=True,invert=[4,8])
    check('Undo first replaced word',[['Left Ctrl','Z']],'runn runn stone',selection=True,invert=[0,4])
    check('Bulk replacement asks for confirmation',['Spell Check',['Left Ctrl','Enter']],'runn runn stone',mode=12,word_phase=11,screen='Replace all occurrences?\n2 matches in file\nWith: run\nY:replace all N:one Esc:cancel')
    check('Refresh spelling confirmation',[],'runn runn stone',mode=12,word_phase=11,screen='Replace all occurrences?\n2 matches in file\nWith: run\nY:replace all N:one Esc:cancel',fixture=dict(transport=[dict(borrow_clobber=True),dict(message=0x1b,reply=0)]))
    check('Cancel bulk replacement',['Escape'],'runn runn stone',mode=12,word_phase=2,screen=prompt)
    check('Decline bulk and replace only current',[['Left Ctrl','Enter']]+typing('n'),'run runn stone',mode=12,word_phase=2,screen=prompt)
    check('Return after single correction',['Escape'],'run runn stone',selection=True,invert=[4,8])

    check('Prepare selection spell check',['File 3']+typing(source)+[['Left Shift','Left']]*4,source,selection=True,invert=[9,13])
    check('Check only selected range',[['Left Ctrl','Spell Check']],source,mode=12,word_phase=2,screen=prompt)
    check('Replace only selected occurrence',['Enter'],'runn cat run',mode=12,word_phase=10,screen=complete)
    check('Leave selection spell check',['Escape'],'runn cat run')
    check('Restore selected error for bulk check',[['Left Ctrl','Z']],source,selection=True,invert=[9,13])
    check('Selection bulk confirmation',[['Left Ctrl','Spell Check'],['Left Ctrl','Enter']],source,mode=12,word_phase=11,screen='Replace all occurrences?\n1 match in selection\nWith: run\nY:replace all N:one Esc:cancel')
    check('Bulk stays within original selection',typing('y'),'runn cat run',mode=12,word_phase=10,screen=complete)
    check('Leave selection bulk completion',['Escape'],'runn cat run')

    check('Valid cursor word',['Home']+['Right']*6+[['Command','Spell Check']],'runn cat run',mode=12,word_phase=10,screen='Spell Check\nWord is spelled correctly\n\nEnter:continue  Escape:back')
    check('Return from cursor word check',['Escape'],'runn cat run')
    check('Prepare user dictionary word',['File 4']+typing('qzxqzx'),'qzxqzx')
    check('Unknown word has no suggestions',['Spell Check'],'qzxqzx',mode=12,word_phase=2,screen='Spelling: qzxqzx\nNo suggestions\n\nI:ignore E:edit C:context A:add')
    check('Add through native user dictionary',typing('a'),'qzxqzx',mode=12,word_phase=10,screen='Spell Check\nWord added to user dictionary\n\nEnter:continue  Escape:back')
    check('Continue after addition',['Space'],'qzxqzx',mode=12,word_phase=10,screen=complete)
    check('Added word recognized in next session',['Escape','Spell Check'],'qzxqzx',mode=12,word_phase=10,screen=complete)
    check('Return from dictionary check',['Escape'],'qzxqzx',selection=True,invert=[0,6])
    check('Prepare styled spelling source',['File 5']+typing('**runn**'),'**runn**',render=[('**',0),('runn',1),('**',0)])
    check('Correct styled word',['Spell Check','Enter'],'**run**',mode=12,word_phase=10,screen=complete)
    check('Show styled result',['Escape'],'**run**',render=[('**',0),('run',1),('**',0)])
    check('Undo styled spelling correction',[['Left Ctrl','Z']],'**runn**',render=[('**',0),('runn',1),('**',0)],selection=True,invert=[2,6])
    check('Disable provider through OS',[],'**runn**',selection=True,invert=[2,6],render=[('**',0),('runn',1),('**',0)],fixture=dict(transport=[dict(provider_mask=0xa005,disabled=True)]))
    check('Honor OS spelling disable',['Spell Check'],'**runn**',mode=12,word_phase=10,screen='Spell Check\nDictionary service is disabled\n\nEnter:continue  Escape:back')
    check('Restore provider through OS',['Escape'],'**runn**',selection=True,invert=[2,6],render=[('**',0),('runn',1),('**',0)],fixture=dict(transport=[dict(provider_mask=0xa005,disabled=False)]))
    check('Cancel protected spelling policy',[['Command','Left Alt','Spell Check'],'Escape'],'**runn**',selection=True,invert=[2,6],render=[('**',0),('runn',1),('**',0)])
    check('Disable with master password',[['Command','Left Alt','Spell Check']]+typing('secret')+['Enter'],'**runn**',selection=True,invert=[2,6],render=[('**',0),('runn',1),('**',0)])
    check('Native policy disabled spelling',['Spell Check'],'**runn**',mode=12,word_phase=10,screen='Spell Check\nDictionary service is disabled\n\nEnter:continue  Escape:back')
    check('Reenable with master password',['Escape',['Command','Left Alt','Spell Check']]+typing('secret')+['Enter'],'**runn**',selection=True,invert=[2,6],render=[('**',0),('runn',1),('**',0)])
    check('Native policy restored spelling',['Spell Check'],'**runn**',mode=12,word_phase=2,screen=prompt)
    check('Return after authorized policy change',['Escape'],'**runn**',selection=True,invert=[2,6],render=[('**',0),('runn',1),('**',0)])
    check('Prepare ignore scope',['File 6']+typing('runn runn'),'runn runn')
    check('Ignore one reaches next occurrence',['Spell Check']+typing('i'),'runn runn',mode=12,word_phase=2,screen=prompt)
    check('Ignore all completes session',[['Left Ctrl','I']],'runn runn',mode=12,word_phase=10,screen=complete)
    check('Ignore list is session local',['Escape','Spell Check'],'runn runn',mode=12,word_phase=2,screen=prompt)
    check('Return after ignore session',['Escape'],'runn runn',selection=True,invert=[0,4])
    source=('cat cat cat cat cat\r')*40
    check('Long source scanning',['File 7','End'],source,fixture=dict(slot=7,text=source),screen=('cat cat cat cat cat\n')*(4 if args.font=='sans'else 7),caret=800)
    check('Long correct file completes',['Spell Check'],source,mode=12,word_phase=10,screen=complete)
    check('Empty cursor word is rejected',['Escape','File 8',['Command','Spell Check']],'',mode=12,word_phase=10,screen='Spell Check\nPosition cursor inside a word\n\nEnter:continue  Escape:back')
    check('Leave empty word notice',['Escape'],'')
    check('Prepare pressure source',typing('runn'),'runn')
    checks.append(dict(name='Reject spelling before native low-memory fallback',keys=['Spell Check'],text='runn',mode=5,error=0x01000001,preserve_from=len(checks),fixture=dict(pressure=True),screen='BetaWriter\nNot enough file memory\n\nEscape:back  File keys:switch'))
    check('Release spelling pressure',[],'runn',mode=5,fixture=dict(release_pressure=True),screen='BetaWriter\nNot enough file memory\n\nEscape:back  File keys:switch')
    check('Retry after pressure is released',['Escape','Spell Check'],'runn',mode=12,word_phase=2,screen=prompt)
    check('Cancel retry',['Escape'],'runn',selection=True,invert=[0,4])





elif args.case == 'word-limit':
    # Run only against the explicit WORD_RESULT_BYTES=8 fault-injection build.
    error='BetaWriter\nWord list exceeds supported size\n\nEscape:back  File keys:switch'
    check('Thesaurus capacity source',typing('happy')+['Home'],'happy',caret=0)
    check('Bounded category lookup',[['Left Ctrl','T'],'Enter'],'happy',mode=12,word_phase=7,screen='Category: happy\n> pleasant (adjective)\ncheerful (adjective)\nEnter:category  Escape:back')
    check('Reject partial native related list',['Enter'],'happy',mode=5,error=0x05000004,screen=error)
    check('Return without changing source',['Escape'],'happy',caret=0)
    check('Suggestion capacity source',['File 2']+typing('runn'),'runn',caret=4)
    check('Reject partial spelling list',['Spell Check'],'runn',mode=5,error=0x05000004,screen=error)
    check('Preserve spelling selection',['Escape'],'runn',caret=4,selection=True,invert=[0,4])
    for checkpoint in checks:checkpoint.update(file_count=8,clipboard='')
elif args.case in ('word-menu','packed-portable'):
    from word_menu_reference import dictionary,WordMenuReference
    thes=dictionary(out/'artifacts/applet-a017.OS3KApp')
    inventory=json.loads((REPO/'research/abi-audit/rom-inventory.json').read_text())
    entry=next(e for e in inventory if e['name']=='neo_3_15')
    entry=next(e for e in inventory if e['name']==args.rom)
    reference=WordMenuReference((ROOT/entry['path']).read_bytes(),legacy_rom)
    footer='Enter:use L:lookup A:opposite C:category'
    queries=['sell','age','bird']
    body_rows=2 if legacy_rom else 5
    if legacy_rom or args.dictionary=='large':
        queries=[]
        for columns in (1,2,3):
            candidates=sorted(thes.groups,key=lambda group:len(group[4]),reverse=True) if columns==3 else thes.groups
            for group in candidates:
                query=thes.words[group[1]]
                items=[thes.words[i].decode('latin1')for i in group[4]]
                if query.isalpha() and reference.columns(items)==columns and thes.lookup(query)[0]==group:
                    queries.append(query.decode('latin1'));break
            else:raise AssertionError('missing column fixture')
    if args.case=='packed-portable':queries=['bird']
    for slot,query in enumerate(queries,1):
        text=query
        groups=thes.lookup(query.encode())
        group=groups[0]
        items=[thes.words[i].decode('latin1')for i in group[4]]
        categories=[thes.words[g[1]].decode('latin1')+' ('+['noun','verb','adjective','adverb','other'][g[2]]+')'for g in groups]
        check('Source for '+query,[f'File {slot}']+typing(query)+['Home'],text,caret=0)
        check('Categories for '+query,[['Left Ctrl','T'],'Enter'],text,mode=12,word_phase=7,word_menu=dict(title='Category: '+query,footer='Enter:category  Escape:back',items=categories,selected=0))
        check('Rebuild category cache '+query,[],text,mode=12,word_phase=7,word_menu=dict(title='Category: '+query,footer='Enter:category  Escape:back',items=categories,selected=0),fixture=dict(transport=[dict(borrow_clobber=True),dict(message=0x1b,reply=0)]))
        columns=reference.columns(items)
        if args.case=='word-menu':assert columns==slot,('reviewed fixture column count changed',query,columns)
        def grid(name,keys,selected,**extra):
            if keys and 'Enter' not in keys:extra['callback_budget']=dict(message=33,milliseconds=300)
            check(name,keys,text,mode=12,word_phase=8,word_menu=dict(title='Synonyms: '+query,footer=footer,items=items,selected=selected),**extra)
        grid(str(columns)+' column list',['Enter'],0)
        if columns>1:
            grid('Move to next column '+query,['Right'],body_rows)
            grid('Return to previous column '+query,['Left'],0)
        grid('Last entry '+query,['End'],len(items)-1)
        grid('Last entry boundary '+query,['Down','Right'],len(items)-1)
        grid('First entry '+query,['Home'],0)
        grid('First entry boundary '+query,['Up','Left'],0)
        if len(items)>body_rows*columns:
            grid('Next page '+query,['Down']*(body_rows*columns),body_rows*columns)
            grid('Previous page '+query,['Up'],body_rows*columns-1)
        # Ordinary ROM UI can overwrite shared tables without changing focus.
        grid('Refresh after native dialog table reuse '+query,[],body_rows*columns-1 if len(items)>body_rows*columns else 0,fixture=dict(transport=[dict(borrow_clobber=True),dict(message=0x1b,reply=0)]))
        check('Cancel '+query,['Escape'],text,caret=0)
    if args.case=='word-menu':
        query='w'*50
        first=0
        left=2+reference.width('Word:[')
        if legacy_rom:first=18
        else:
            while left+reference.width(query[first:])>=249:first+=1
        def field_screen(caret,visible):
            return dict(title='Thesaurus',footer='Enter:accept  Escape:cancel',field=dict(label='Word:',text=query,caret=caret,first=visible))
        check('Long proportional query',[['Left Ctrl','T'],'Clear File']+typing(query),text,mode=12,word_phase=6,word_menu=field_screen(50,first))
        check('Home reveals query start',['Home'],text,mode=12,word_phase=6,word_menu=field_screen(0,0))
        check('End reveals query caret',['End'],text,mode=12,word_phase=6,word_menu=field_screen(50,first))
        check('Cancel long query',['Escape'],text,caret=0)
    if legacy_rom:
        check('Older Neo spelling source',['File 4']+typing('runn'),'runn',caret=4)
        prompt='Spelling: runn\n> run\nruin\nI:ignore E:edit C:context A:add'
        check('Older Neo packed suggestions',['Spell Check'],'runn',mode=12,word_phase=2,screen=prompt)
        check('Older Neo suggestion refresh',[],'runn',mode=12,word_phase=2,screen=prompt,fixture=dict(transport=[dict(borrow_clobber=True),dict(message=0x1b,reply=0)]))
        check('Older Neo accepted correction',['Enter'],'run',mode=12,word_phase=10,screen='Spell Check\nSpell check complete\n\nEnter:continue  Escape:back')
        check('Older Neo corrected document',['Escape'],'run',caret=3)
        check('Older Neo correction undo',[['Left Ctrl','Z']],'runn',selection=True,invert=[0,4],caret=4)

elif args.case == 'thesaurus-spanish':
    if args.dictionary!='spanish':parser.error('thesaurus-spanish requires --dictionary spanish')
    source='feliz'
    check('Spanish provider source',typing(source)+['Home'],source)
    check('Spanish category',[['Left Ctrl','T'],'Enter'],source,mode=12,word_phase=7,screen='Category: feliz\n> feliz (adjective)\n\nEnter:category  Escape:back')
    check('English equivalent',['Enter'],source,mode=12,word_phase=8,screen='English words: feliz\n> feliz\nhappy\nEnter:use L:lookup A:opposite C:category')
    check('Spanish provider has no antonym',typing('a'),source,mode=12,word_phase=10,screen='Spanish-English\nNo antonyms for this category\n\nEnter:continue  Escape:back')
    check('Return to translation list',['Enter'],source,mode=12,word_phase=8,screen='English words: feliz\n> feliz\nhappy\nEnter:use L:lookup A:opposite C:category')
    check('Replace with English equivalent',['Down','Enter','Enter'],'happy')
    check('Undo translation',[['Left Ctrl','Z']],source,selection=True,invert=[0,5])
    check('Redo translation',[['Left Ctrl','Y']],'happy')
elif args.case == 'thesaurus':
    source='happy tail'
    query='Thesaurus\nWord:[happy                            ]\n\nEnter:accept  Escape:cancel'
    categories='Category: happy\n> pleasant (adjective)\ncheerful (adjective)\nEnter:category  Escape:back'
    related='Synonyms: happy\n> pleasant\nhappy\nEnter:use L:lookup A:opposite C:category'
    check('Thesaurus source',typing(source)+['Home'],source,caret=0)
    check('Prefill word at cursor',[['Left Ctrl','T']],source,mode=12,word_phase=6,screen=query)
    check('Choose word category',['Enter'],source,mode=12,word_phase=7,screen=categories)
    check('Native synonym list',['Enter'],source,mode=12,word_phase=8,screen=related)
    check('Choose second related term',['Down','Enter'],source,mode=12,word_phase=9,screen='Use selected word\n> Replace original word\nhappy\nEnter:accept  Escape:back')
    check('Cancel retains related choice',['Escape'],source,mode=12,word_phase=8,screen='Synonyms: happy\n> happy\necstatic\nEnter:use L:lookup A:opposite C:category')
    check('Return to first related term',['Up'],source,mode=12,word_phase=8,screen=related)
    check('Word action menu',['Enter'],source,mode=12,word_phase=9,screen='Use selected word\n> Replace original word\npleasant\nEnter:accept  Escape:back')
    check('Refresh pending word action',[],source,mode=12,word_phase=9,screen='Use selected word\n> Replace original word\npleasant\nEnter:accept  Escape:back',fixture=dict(transport=[dict(borrow_clobber=True),dict(message=0x1b,reply=0)]))
    check('Rebuild list after action cancellation',['Escape'],source,mode=12,word_phase=8,screen=related)
    check('Reopen retained word action',['Enter'],source,mode=12,word_phase=9,screen='Use selected word\n> Replace original word\npleasant\nEnter:accept  Escape:back')
    check('Replace original word',['Enter'],'pleasant tail',caret=8)
    check('Undo thesaurus replacement',[['Left Ctrl','Z']],source,selection=True,invert=[0,5])
    check('Redo thesaurus replacement',[['Left Ctrl','Y']],'pleasant tail')
    check('Prepare clipboard choice',['File 2']+typing(source)+['Home'],source)
    check('Copy selected synonym',[['Left Ctrl','T'],'Enter','Enter','Enter','Down','Enter'],source,clipboard='pleasant')
    check('Cancel preserves source',[['Left Ctrl','T'],'Escape'],source,clipboard='pleasant')
    check('Native antonyms',[['Left Ctrl','T'],'Enter','Enter']+typing('a'),source,mode=12,word_phase=8,screen='Antonyms: happy\n> disagreeable\nnasty\nEnter:use L:lookup A:opposite C:category')
    check('Back to synonyms',typing('a'),source,mode=12,word_phase=8,screen=related)
    check('Return to categories',typing('c'),source,mode=12,word_phase=7,screen=categories)
    check('Choose second category',['Down','Enter'],source,mode=12,word_phase=8,screen='Synonyms: happy\n> cheerful\ngay\nEnter:use L:lookup A:opposite C:category')
    check('Follow selected word',typing('l'),source,mode=12,word_phase=7,screen='Category: cheerful\n> pleasant (adjective)\ncheerful (adjective)\nEnter:category  Escape:back')
    check('Cancel follow-up lookup',['Escape'],source,clipboard='pleasant')
    check('Look up absent word',[['Left Ctrl','T'],'Clear File']+typing('qzxqzx')+['Enter'],source,mode=12,word_phase=10,screen='Thesaurus\nNo matching word\n\nEnter:continue  Escape:back')
    check('Return to query',['Enter'],source,mode=12,word_phase=6,screen='Thesaurus\nWord:[qzxqzx                           ]\n\nEnter:accept  Escape:cancel')
    check('Cancel absent query',['Escape'],source)
    check('Follow-up through action menu',[['Left Ctrl','T'],'Enter','Enter','Enter','Down','Down','Enter'],source,mode=12,word_phase=7,screen='Category: pleasant\n> good (adjective)\npleasant (adjective)\nEnter:category  Escape:back')
    check('Cancel action lookup',['Escape'],source)
    check('Prepare styled synonym source',['File 3']+typing('**happy**')+['Home','Right','Right'],'**happy**',render=[('**',0),('happy',1),('**',0)])
    check('Replace styled original',[['Left Ctrl','T'],'Enter','Enter','Enter','Enter'],'**pleasant**',render=[('**',0),('pleasant',1),('**',0)])
    check('Undo styled synonym',[['Left Ctrl','Z']],'**happy**',render=[('**',0),('happy',1),('**',0)],selection=True,invert=[2,7])
    check('Uppercase query source',['File 4']+typing('Happy')+['Home'],'Happy')
    check('Case-insensitive native lookup',[['Left Ctrl','T'],'Enter'],'Happy',mode=12,word_phase=7,screen='Category: Happy\n> pleasant (adjective)\ncheerful (adjective)\nEnter:category  Escape:back')
    check('Return from uppercase query',['Escape'],'Happy')


elif args.case == 'word-services':
    check('Native provider contract source',typing('cat'),'cat')
    check('Explicit fixture master password',[],'cat',fixture=dict(master_password='secret',transport=[dict(master_check=True,native=0xa24c,expected_low_byte=1)]))
    for name,selector,word,value in [('Correct spelling',1,'cat',0),('Incorrect spelling',1,'runn',255),('Native suggestions',2,'runn',None),('Add user word',3,'qzxqzx',9),('User word is recognized',1,'qzxqzx',0),('Add permission flag',7,'',1),('Disable dictionary additions',6,'',None),('Read disabled additions',7,'',0),('Cannot add when prohibited',3,'qazplm',12),('Reenable additions',5,'',None),('Restore addition permission',7,'',1),('Clear user dictionary',4,'',None),('Cleared user word is unknown',1,'qzxqzx',255)]:
        check(name,[],'cat',fixture=dict(transport=[dict(spell=True,selector=selector,word=word,value=value,reply=13 if selector==4 else 0)]))
    import struct
    def packet(op,arg=0,word=0):
        body=struct.pack('>BIH',op,arg,word)
        return (body+bytes([sum(body)&255])).decode('latin1')
    def command(op,status,arg=0,word=0):return dict(manager=True,native=0x410c82,packet=packet(op,arg,word),status=status)
    # Native user dictionary buckets contain fixed-length words of lengths 2..20.
    # Each BE16 offset marks the start of that length's bucket.
    incoming='qazplm'
    payload=struct.pack('>19H',*[38 if length<=6 else 44 for length in range(2,21)])+incoming.encode()
    events=[dict(message=0x1a,reply=0),dict(native=0x412c82,args=[]),command(0x12,0x53,1,0xa005),command(0x1f,0x50,(1<<24)|len(payload),0xa005),command(0x02,0x42,len(payload),sum(payload)),dict(manager=True,native=0x412b20,packet=payload.decode('latin1'),status=0x43),command(0x15,0x51),dict(owner_folder=True),dict(message=0x19,reply=0)]
    check('Manager replaces native user dictionary',[],'cat',fixture=dict(transport=events))
    check('Manager dictionary word recognized',[],'cat',fixture=dict(transport=[dict(spell=True,selector=1,word=incoming,value=0,reply=0)]))
    check('Old dictionary word remains absent',[],'cat',fixture=dict(transport=[dict(spell=True,selector=1,word='qzxqzx',value=255,reply=0)]))

elif args.case == 'history':
    check('Grouped typing',typing('hello'),'hello',caret=5)
    check('Undo typing group',[['Left Ctrl','Z']],'',caret=0)
    check('Redo typing group',[['Left Ctrl','Y']],'hello',caret=5)
    check('Auto list source',['Enter']+typing('- first')+['Enter'],'hello\r- first\r- ')
    check('Undo list with Enter',[['Left Ctrl','Z']],'hello\r- first')
    check('Redo list with Enter',[['Left Ctrl','Y']],'hello\r- first\r- ')
    check('Independent file',['File 2']+typing('other'),'other')
    check('Independent undo',[['Left Ctrl','Z']],'')
    check('Return and undo',['File 1',['Left Ctrl','Z']],'hello\r- first')
    check('Redo after switching',[['Left Ctrl','Y']],'hello\r- first\r- ')
    check('Replace selection',[['Left Ctrl','A']]+typing('new'),'new',caret=3)
    check('Undo selection replacement',[['Left Ctrl','Z']],'hello\r- first\r- ',selection=True,invert=[0,16])
    check('Redo selection replacement',[['Left Ctrl','Y']],'new',caret=3)
    check('Undo and branch',[['Left Ctrl','Z'],'End']+typing('x'),'hello\r- first\r- x')
    check('Discard redo branch',[['Left Ctrl','Y']],'hello\r- first\r- x')
    check('Smart punctuation',['File 3']+typing('one--two '),'one\x97two ',native_byte_profile=True)
    check('Undo smart punctuation',[['Left Ctrl','Z']],'')
    check('Redo smart punctuation',[['Left Ctrl','Y']],'one\x97two ',native_byte_profile=True)
    check('Styled source',['File 4']+typing('**bold**'),'**bold**',render=[('**',0),('bold',1),('**',0)])
    check('Grouped backspace',['Backspace','Backspace'],'**bold',render=[('**',0),('bold',1)])
    check('Undo backspace',[['Left Ctrl','Z']],'**bold**',render=[('**',0),('bold',1),('**',0)])
    check('Redo shifted Z',[['Left Ctrl','Left Shift','Z']],'**bold',render=[('**',0),('bold',1)])
    check('Prepare interior edit',['File 5']+typing('abcdef'),'abcdef')
    check('Interior insertion',['Home','Right','Right','Right']+typing('XY'),'abcXYdef',caret=5)
    check('Undo interior',[['Left Ctrl','Z']],'abcdef',caret=3)
    check('Redo interior',[['Left Ctrl','Y']],'abcXYdef',caret=5)
    check('Copy without history',[['Left Ctrl','A'],['Left Ctrl','C']],'abcXYdef',selection=True,invert=[0,8],clipboard='abcXYdef')
    check('Paste over selection',[['Left Ctrl','V']],'abcXYdef',clipboard='abcXYdef')
    check('Undo paste',[['Left Ctrl','Z']],'abcXYdef',selection=True,invert=[0,8],clipboard='abcXYdef')
    check('Redo paste',[['Left Ctrl','Y']],'abcXYdef',clipboard='abcXYdef')
elif args.case == 'history-search':
    check('Prepare replacement source',typing('one one'),'one one')
    check('Replace both matches',[['Left Ctrl','Left Shift','F']]+typing('one')+['Tab']+typing('two')+['Enter','Down','Down','Enter'],'two two',mode=10,screen='Find / Replace\n2 replacements\n\nEscape:back  Enter:back')
    check('Undo last replaced match',['Escape',['Left Ctrl','Z']],'two one',selection=True,invert=[4,7])
    check('Undo first replaced match',[['Left Ctrl','Z']],'one one',selection=True,invert=[0,3])
    check('Redo first replacement',[['Left Ctrl','Y']],'two one')
    check('Redo second replacement',[['Left Ctrl','Y']],'two two')
    check('Find excludes retained deletions',[['Left Ctrl','F'],'Enter'],'two two',mode=10,screen='Find / Replace\nNo match found\n\nEscape:back  Enter:back')
    check('Undo remains available after Find',['Escape',['Left Ctrl','Z']],'two one',selection=True,invert=[4,7])
    check('Prepare cancellable Replace All',['File 2']+typing('one one one'),'one one one')
    events=[dict(command=True,message=0x21,parameter=0x8400|0x19,reply=0),dict(command=True,message=0x20,parameter=13,reply=0),dict(command=True,message=0x21,parameter=0x0d,reply=0),dict(command=True,message=0x21,parameter=0x0d,reply=0),dict(command=True,message=0x20,parameter=13,reply=0),dict(native=0xa174,args=[],expected_low_byte=0),dict(command=True,message=0,parameter=0,reply=0),dict(command=True,message=0x21,parameter=0x48,reply=0),dict(native=0xa174,args=[],expected_low_byte=1)]
    check('Escape stops after a completed transaction',[],'two one one',fixture=dict(transport=events))
    check('Undo cancelled Replace All',[['Left Ctrl','Z']],'one one one',selection=True,invert=[0,3])
    check('Redo completed part',[['Left Ctrl','Y']],'two one one')
elif args.case == 'history-manager':
    import struct
    def packet(op,arg=0,word=0):
        body=struct.pack('>BIH',op,arg,word)
        return (body+bytes([sum(body)&255])).decode('latin1')
    def command(op,status,arg=0,word=0,**kw):return dict(manager=True,native=0x410c82,packet=packet(op,arg,word),status=status,**kw)
    ident=0xff60 if args.private else 0xa000
    check('Old text with retained history',typing('ghost'),'ghost')
    check('Undo before external write',[['Left Ctrl','Z']],'')
    incoming='fresh text'
    events=[dict(message=0x1a,reply=0),dict(native=0x412c82,args=[]),command(0x14,0x50,(1<<24)|len(incoming),ident),command(0x02,0x42,len(incoming),sum(incoming.encode())),dict(manager=True,native=0x412b20,packet=incoming,status=0x43),command(0x15,0x51),dict(message=0,reply=0)]
    check('Manager write replaces undone source',[],incoming,fixture=dict(transport=events))
    check('Edit imported text',['End']+typing('!'),incoming+'!')
    check('Undo only post-import edit',[['Left Ctrl','Z']],incoming)
    check('Older undo cannot resurrect pre-import text',[['Left Ctrl','Z']],incoming)
    events=[dict(message=0x1a,reply=0),command(0x12,0x53,(0x80000<<8)|1,ident),command(0x10,0x4d,payload=incoming),command(0x12,0x53,(0x80000<<8)|1,ident),command(0x10,0x4d,payload=incoming),dict(message=0x19,reply=0)]
    check('Repeated retrieval preserves redo',[],incoming,fixture=dict(transport=events),same_history_as=6)
    check('Redo after retrieval',[['Left Ctrl','Y']],incoming+'!')
    events=[dict(message=0x30001,reply=17,input='\0',phase=0),dict(message=0x3001e,reply=6,key=0x2a,capacity=1024,collect=incoming+'!'),dict(message=0x30008,reply=0,capacity=1024,phase=0),dict(message=0x3000c,reply=0,null=True),dict(message=0x19,reply=0)]
    check('USB Send exports live source only',[],incoming+'!',fixture=dict(transport=events))
    check('Undo survives USB Send',[['Left Ctrl','Z']],incoming)
    check('Redo survives USB Send',[['Left Ctrl','Y']],incoming+'!')
elif args.case == 'history-memory':
    check('Seed bounded replay source',typing('a'*40),'a'*40)
    check('Replace selected source',[['Left Ctrl','A']]+typing('x'),'x')
    check('Replay rejected before changing source',[['Left Ctrl','Z']],'x',mode=5,error=0x01000001,same_history_as=2,fixture=dict(pressure=True),screen='BetaWriter\nNot enough file memory\n\nEscape:back  File keys:switch')
    check('Release replay pressure',[],'x',mode=5,fixture=dict(release_pressure=True),screen='BetaWriter\nNot enough file memory\n\nEscape:back  File keys:switch')
    check('Undo remains valid after rejection',['Escape',['Left Ctrl','Z']],'a'*40,selection=True,invert=[0,40])
    check('Redo remains valid',[['Left Ctrl','Y']],'x')
elif args.case == 'history-resume':
    if not args.session:parser.error('history-resume requires the completed history-pressure session')
    check('Retained source after restart',[],'x'*24,caret=24)
    check('Redo after restart',[['Left Ctrl','Y']],'x'*24+'z',caret=25)
    check('Undo restored branch',[['Left Ctrl','Z']],'x'*24,caret=24)
    check('Undo earlier retained transaction',[['Left Ctrl','Z']],'x'*23,caret=23)
elif args.case == 'history-settings':
    import struct
    keys=[]
    for _ in range(8):keys+=typing('x')+['Left','Right']
    check('Build first file journal',keys,'x'*8)
    check('Build second file journal',['File 2']+keys,'x'*8)
    data=struct.pack('>6H',0,512,0,512,1,36864).decode('latin1')
    event=dict(settings=True,message=0x1d,type=0x102,id=0x1010,reply=0,data=data)
    check('Limit excludes active journal',[],'x'*8,maximum=512,fixture=dict(transport=[event]))
    check('Limit excludes inactive journal',['File 1'],'x'*8,maximum=512)
    check('Edit under reduced limit',[['Left Ctrl','A']]+typing('z'),'z',maximum=512)
    check('Undo under reduced limit',[['Left Ctrl','Z']],'x'*8,maximum=512,selection=True,invert=[0,8])
    check('Redo under reduced limit',[['Left Ctrl','Y']],'z',maximum=512)
    source='pad\r'*150;panel='pad\n'*7
    check('Adopt source above lowered limit',['File 3','End'],source,fixture=dict(slot=3,text=source),screen=panel,caret=600)
    check('Replace previously accepted large source',[['Left Ctrl','A']]+typing('z'),'z')
    check('Lower limit after replacement',[],'z',maximum=512,fixture=dict(transport=[event]))
    check('Undo can restore text above new limit',[['Left Ctrl','Z']],source,screen=panel,selection=True,invert=[0,600],caret=600,viewport=572,maximum=512)
    check('Redo restores replacement under new limit',[['Left Ctrl','Y']],'z',maximum=512)

elif args.case == 'history-recovery':
    check('Prepare recoverable history',typing('recover me'),'recover me')
    check('Clear with recovery',['Clear File','Enter'],'')
    check('Recover complete journal',[['Left Ctrl','Left Shift','R']],'recover me')
    check('Undo recovered edit',[['Left Ctrl','Z']],'')
    check('Redo recovered edit',[['Left Ctrl','Y']],'recover me')
    source='a'*60
    check('Prepare partial recovery',['File 2']+typing(source),source,screen='a'*44+'\n'+'a'*16)
    check('Clear long recoverable text',['Clear File','Enter'],'')
    check('Recover forty characters',[['Left Ctrl','R']],'a'*40)
    check('Type after partial recovery',['End']+typing('b'),'a'*40+'b')
    check('Undo after partial recovery',[['Left Ctrl','Z']],'a'*40)
elif args.case == 'history-bytes':
    if args.font!='sans':parser.error('history-bytes uses the verified Sans Small byte profile')
    source='i'*60+'\xa7\xa8\xb0\xb1b'
    encoded=''.join('\xb0'+c+'\xb0'if 0xa1<=ord(c)<=0xbf or ord(c)==0x8f else c for c in source)
    check('Adopt literal reserved bytes',['File 2','End'],source,fixture=dict(slot=2,text=encoded),render=[(source,0)],caret=len(source))
    check('Replace quoted literal source',[['Left Ctrl','A']]+typing('x'),'x',caret=1)
    check('Bulk undo preserves quote payloads',[['Left Ctrl','Z']],source,render=[(source,0)],selection=True,invert=[0,len(source)],caret=len(source))
    check('Bulk redo preserves replacement',[['Left Ctrl','Y']],'x',caret=1)
elif args.case == 'history-input':
    check('Prepare case-independent shortcuts',typing('abc'),'abc')
    check('Caps Lock copy',['Caps Lock',['Left Ctrl','A'],['Left Ctrl','C'],'Caps Lock'],'abc',selection=True,invert=[0,3],clipboard='abc')
    check('Caps Lock paste',['Caps Lock',['Left Ctrl','V'],'Caps Lock'],'abc',clipboard='abc')
    check('Caps Lock undo',['Caps Lock',['Left Ctrl','Z'],'Caps Lock'],'abc',selection=True,invert=[0,3],clipboard='abc')
    check('Caps Lock redo',['Caps Lock',['Left Ctrl','Y'],'Caps Lock'],'abc',clipboard='abc')
    check('Caps Lock restored',[],'abc')
    event=dict(command=True,message=0x21,parameter=0x1050,reply=0)
    check('Unclassified modified deletion is rejected',[],'abc',mode=5,error=0x01000002,fixture=dict(transport=[event]),screen='BetaWriter\nUnable to open or update document\n\nEscape:back  File keys:switch')
    check('Undo remains valid after rejected command',['Escape',['Left Ctrl','Z']],'abc',selection=True,invert=[0,3])
elif args.case == 'history-budget':
    source='a'*400;visible=('a'*44+'\n')*7+'aaaa'
    check('Adopt source larger than tiny history budget',['File 2','End'],source,fixture=dict(slot=2,text=source),screen=visible,caret=400)
    check('Reject before deleting selected source',[['Left Ctrl','A']]+typing('x'),source,mode=5,error=0x01000001,screen='BetaWriter\nNot enough file memory\n\nEscape:back  File keys:switch')
    check('Rejected edit leaves no undo transaction',['Escape',['Left Ctrl','Z']],source,screen=visible,selection=True,invert=[0,400],caret=400,history_count=0)
elif args.case == 'history-malformed':
    import struct
    from writer_history import checksum
    def root(**changes):
        values=dict(magic=0x42574a36,bytes=61,current=0,next=1,group=0,kind=0,stamp=0,total=4,raw_caret=4,caret=4,count=0,offset=0,reserved=0)
        values.update(changes)
        payload=b'R'+struct.pack('>13I',*values.values())
        return b'\xbf='+payload+struct.pack('>I',checksum(payload))+b'=\xbf'
    valid=root()
    bad_checksum=valid[:-6]+bytes([valid[-6]^1])+valid[-5:]
    fixtures=[('Bad packet checksum',b'safe'+bad_checksum,0x01000002),('Missing transaction',b'safe'+root(count=1),0x01000002),('Incorrect live source count',b'safe'+root(total=5),0x01000002),('Unknown journal version',b'safe'+root(magic=0x42574a35),0x01000002),('Interrupted trailer',b'safe'+valid[:-2],0x05000001)]
    check('Keep active source safe',typing('safe'),'safe')
    for name,payload,error in fixtures:
        checks.append(dict(name=name,keys=['File 2'],mode=5,error=error,fixture=dict(slot=2,text=payload.decode('latin1')),invalid_history_slots=[2],raw_unchanged={'2':payload.decode('latin1')},screen='BetaWriter\n'+('Unsupported document or user mode'if error==0x05000001 else 'Unable to open or update document')+'\n\nEscape:back  File keys:switch'))
        check('Leave rejected '+name,['Escape'],'safe',invalid_history_slots=[2])
    check('Undo after rejected files',[['Left Ctrl','Z']],'',invalid_history_slots=[2])
    check('Redo after rejected files',[['Left Ctrl','Y']],'safe',invalid_history_slots=[2])
elif args.case == 'history-large':
    source='pad\r'*1500
    check('Adopt 6 KiB source',['File 2','End'],source,fixture=dict(slot=2,text=source),screen='pad\npad\npad\npad\npad\npad\npad\n',caret=len(source))
    check('Replace 6 KiB selection',[['Left Ctrl','A']]+typing('new'),'new',caret=3)
    # Multiline selection covers complete viewport rows. Explicit pixels and
    # source assertions do not decode covered letters as visible text.
    check('Undo 6 KiB replacement',[['Left Ctrl','Z']],source,screen='pad\npad\npad\npad\npad\npad\npad\n',selection=True,invert=[0,6000],caret=6000,viewport=5972)
    check('Redo 6 KiB replacement',[['Left Ctrl','Y']],'new',caret=3)
elif args.case == 'history-pressure':
    keys=[]
    for index in range(24):keys+=typing('x')+['Left','Right']
    check('Retire oldest transactions',keys,'x'*24,caret=24)
    check('Undo retained sixteen',[['Left Ctrl','Z']]*16,'x'*8,caret=8)
    check('Stable retirement boundary',[['Left Ctrl','Z']],'x'*8,caret=8)
    check('Redo sixteen',[['Left Ctrl','Y']]*16,'x'*24,caret=24)
    check('Branch after retirement',typing('z'),'x'*24+'z',caret=25)
    check('Undo branch',[['Left Ctrl','Z']],'x'*24,caret=24)
elif args.case == 'foundation':
    check('Empty native editor', [], '', caret=0)
    check('Ordinary typing', typing('alpha beta'), 'alpha beta', caret=10)
    check('Native interior edit', ['Left','Left','Backspace']+typing('X'), 'alpha bXta',caret=8)
    check('Independent second workspace', ['File 2']+typing('two'), 'two',caret=3)
    check('Return to first position', ['File 1'], 'alpha bXta',caret=8)
    check('Native selection', [['Left Shift','Left']], 'alpha bXta',caret=7,selection=True,invert=[7,8])
    check('Selection workspace can be left', ['File 2'], 'two',caret=3)
    check('Selection survives workspace return', ['File 1'], 'alpha bXta',caret=7,selection=True,invert=[7,8])
    check('Native cut', [['Left Ctrl','X']], 'alpha bta',caret=7)
    check('Native paste', [['Left Ctrl','V']], 'alpha bXta',caret=8)
    for slot in range(3,9): check(f'Workspace {slot}',[f'File {slot}']+typing(str(slot)),str(slot))
    check('Native Applets focus cycle',['Applets','Home']+(['Down'] if args.private else [])+['Enter'], '8',focus_min=2)
    check('First workspace remains intact',['File 1'], 'alpha bXta',caret=8)
elif args.case in ('catalog','catalog-limit'):
    def page(names,selected):
        first=max(0,selected-1)
        return 'Open document\n'+'\n'.join(('> 'if i==selected else'  ')+names[i]for i in range(first,min(first+3,len(names))))
    if args.case=='catalog-limit':
        names=[f'Catalog {n:03d} end'for n in range(1,128)]
        check('Create full native catalog',[],'',fixture=dict(catalog=dict(total=127,rename_slots=True)),file_count=127,filename=names[0])
        for n,keys in [(0,[['Left Ctrl','O']]),(1,['Down']),(2,['Down']),(63,['Down']*61),(64,['Down']),(126,['Down']*62),(126,['Down']),(125,['Up'])]:
            check(f'Full catalog selected {n+1}',keys,'',mode=2,screen=page(names,n),catalog=dict(count=127,choice=n),callback_budget=dict(message=33,milliseconds=300))
        check('Open last native record',['Down','Enter'],'',filename=names[-1],file_id=127,file_count=127)
        check('Full catalog reopen resets page',[['Left Ctrl','O']],'',mode=2,screen=page(names,0),catalog=dict(count=127,choice=0))
        check('Cancel full catalog',['Escape'],'',filename=names[-1],file_id=127)
        events=[dict(message=0x1a,reply=0),dict(native=0xa1ec,args=[1],expected_low_byte=0),dict(message=0x19,reply=0)]
        check('Renumber catalog through native focus cycle',[],'',filename=names[-1],file_id=126,file_count=126,fixture=dict(transport=events))
        check('Changed catalog is rescanned',[['Left Ctrl','O']],'',mode=2,screen=page(names[1:],0),catalog=dict(count=126,choice=0))
        check('Open renumbered catalog entry',['Enter'],'',filename=names[1],file_id=1)
    else:
        names=[f'Catalog {n:03d} end'for n in range(9,13)]
        check('Seed inactive catalog',[],'',fixture=dict(catalog=dict(total=12)),file_count=12)
        check('Read first visible catalog page',[['Left Ctrl','O']],'',mode=2,screen=page(names,0),catalog=dict(count=4,choice=0))
        check('Page crosses visible boundary',['Down','Down'],'',mode=2,screen=page(names,2),catalog=dict(count=4,choice=2))
        check('Catalog first and last boundary',['Down','Down'],'',mode=2,screen=page(names,3),catalog=dict(count=4,choice=3))
        check('Catalog redraw after idle',[],'',mode=2,screen=page(names,3),catalog=dict(count=4,choice=3))
        check('Low memory browsing does not allocate',['Up'],'',mode=2,screen=page(names,2),catalog=dict(count=4,choice=2),fixture=dict(pressure=True,pressure_hidden=True),preserve_from=5)
        check('Release catalog memory pressure',[],'',mode=2,screen=page(names,2),catalog=dict(count=4,choice=2),fixture=dict(release_pressure=True))
        check('Cancel returns to unchanged workspace',['Escape'],'')
        check('Keep unnamed source while selecting',typing('keep')+[['Left Ctrl','O']]+['Down']*3+['Enter'],'keep',mode=1,screen='Name document (15 characters)\nName:[                                 ]\n\nEnter:save  Escape:cancel')
        check('Pending selection survives naming',typing('Preserve')+['Enter'],'',filename=names[-1],file_id=12,named={'Preserve':'keep'})
        check('Empty and named files remain retrievable',[['Left Ctrl','O']],'',mode=2,screen=page(['Preserve']+names,0),catalog=dict(count=5,choice=0))
        check('Open preserved source',['Enter'],'keep',filename='Preserve',file_id=1)
elif args.case == 'files':
    check('Name active document',typing('draft')+[['Left Ctrl','S']]+typing('Story')+['Enter'],'draft',filename='Story')
    check('Continue editing named document',typing(' text'),'draft text',filename='Story')
    check('Clear on named closes document',['Clear File'],'',filename='File 1',named={'Story':'draft text'})
    check('Open closed named document',[['Left Ctrl','O'],'Enter'],'draft text',filename='Story')
    check('Opening an already bound file switches slot',['File 2',['Left Ctrl','O'],'Enter'],'draft text',tag=0x2d)
    check('Cancel clear',['Clear File'],'',filename='File 1')
    check('Prepare unnamed recovery',typing('recover me'),'recover me')
    checks.append(dict(name='Clear confirmation',keys=['Clear File'],mode=3,screen='Clear unnamed text?\n\n\nEnter:confirm  Escape:cancel'))
    check('Cancel unnamed clear',['Escape'],'recover me')
    check('Clear unnamed with recovery',['Clear File','Enter'],'')
    check('Restore cleared content',[['Left Ctrl','Left Shift','R']],'recover me')
    check('Prepare second workspace before deletion',['End','File 2']+typing('second'),'second',caret=6)
    check('Return before deletion',['File 1'],'recover me',caret=10)
    check('Cancel delete',[['Left Ctrl','Left Alt','D'],'Escape'],'recover me')
    check('Prepare earlier record',['File 3']+typing('third'),'third',caret=5)
    check('Delete earlier record',[['Left Ctrl','Left Alt','D'],'Enter'],'',filename='File 3',named={'Story':'draft text'})
    check('Renumbered cached first workspace',['File 1'],'recover me',caret=10,file_id=8)
    check('Second slot survives',['File 2'],'second',filename='File 2',caret=6)
elif args.case == 'markdown-edges':
    check('Closed fence keeps markers literal',typing('```\r**literal**\r```'),'```\r**literal**\r```',render=[('```\r**literal**\r```',0)])
    check('Removing opening fence restyles following text',['Home','Delete','Delete','Delete'],'\r**literal**\r```',render=[('\r**',0),('literal',1),('**\r```',0)],caret=0)
    check('Unmatched fence disables later emphasis',['End']+typing('\r*plain*'),'\r**literal**\r```\r*plain*',render=[('\r**',0),('literal',1),('**\r```\r*plain*',0)])
    check('Escaped emphasis stays literal',['File 2']+typing('\\*literal\\*'),'\\*literal\\*',render=[('\\*literal\\*',0)])
    check('Inline multi-backtick code stays literal',['File 3']+typing('``a `**literal**` b``'),'``a `**literal**` b``',render=[('``a `**literal**` b``',0)])
    check('Quoted reserved byte is visible source',['File 8'],'\xb1',fixture=dict(slot=8,text='\xb0\xb1\xb0'),render=[('\xb1',0)])
    check('Styled source can be cleared and recovered',['File 4']+typing('**saved**')+['Clear File','Enter',['Left Ctrl','Left Shift','R']],'**saved**',render=[('**',0),('saved',1),('**',0)])
    check('Typing after recovery rebuilds lexical cache',['End']+typing(' plain'),'**saved** plain',render=[('**',0),('saved',1),('** plain',0)])
elif args.case == 'markdown-large':
    prefix='pad\r'*1500
    check('Format after 6000-byte prefix',['File 2','End']+typing('**bold**'),prefix+'**bold**',fixture=dict(slot=2,text=prefix),render=[('pad\r'*4+'**',0),('bold',1),('**',0)],source_render=[(prefix+'**',0),('bold',1),('**',0)],caret=6008)
    check('Append uses local fast path',typing('x'),prefix+'**bold**x',render=[('pad\r'*4+'**',0),('bold',1),('**x',0)],source_render=[(prefix+'**',0),('bold',1),('**x',0)],caret=6009,perf_not_parsed_since=1)
    paragraph='a'*9000
    visible=('a'*52+'\r')*4+'a'*(9000%52)
    check('Format a 9000-byte paragraph',['File 3','End']+typing('**bold**'),paragraph+'**bold**',fixture=dict(slot=3,text=paragraph),render=[(visible+'**',0),('bold',1),('**',0)],source_render=[(paragraph+'**',0),('bold',1),('**',0)],caret=9008)
    check('Long paragraph append avoids reparsing',typing('x'),paragraph+'**bold**x',render=[(visible+'**',0),('bold',1),('**x',0)],source_render=[(paragraph+'**',0),('bold',1),('**x',0)],caret=9009,perf_not_parsed_since=3)
elif args.case == 'splice':
    check('Seed styled source',typing('**bold** tail'),'**bold** tail',render=[('**',0),('bold',1),('** tail',0)],caret=13)
    check('Delete changes emphasis before native edit',['Home','Delete'],'*bold** tail',render=[('*',0),('bold',2),('**',0),(' tail',3)],caret=0)
    check('Delete selected document',[['Left Ctrl','A'],'Delete'],'',render=[],caret=0)
    check('Seed cut source',typing('**bold**'),'**bold**',render=[('**',0),('bold',1),('**',0)],caret=8)
    check('Cut opening delimiter',['Home']+[['Left Shift','Right']]*2+[['Left Ctrl','X']],'bold**',render=[('bold**',0)],caret=0,clipboard='**',clipboard_source='**')
    check('Paste delimiter restores emphasis',[['Left Ctrl','V']],'**bold**',render=[('**',0),('bold',1),('**',0)],caret=2,clipboard_raw_since=5)
    check('Copy styled document',[['Left Ctrl','A'],['Left Ctrl','C'],'Right'],'**bold**',render=[('**',0),('bold',1),('**',0)],caret=8,clipboard='**bold**',clipboard_source='**bold**')
    check('Paste into heading',['File 2']+typing('# Head ')+[['Left Ctrl','V']],'# Head **bold**',render=[('# Head ',1),('**',0),('bold',1),('**',0)],caret=15,clipboard_raw_since=7)
    check('Paste into literal code',['File 3']+typing('`code ')+[['Left Ctrl','V']],'`code **bold**',render=[('`code **bold**',0)],caret=14,clipboard_raw_since=7)
    check('Paste replaces reverse selection',['File 4']+typing('one two')+[['Left Shift','Left']]*3+[['Left Ctrl','V']],'one **bold**',render=[('one **',0),('bold',1),('**',0)],caret=12,clipboard_raw_since=7)
    check('Backspace closing delimiter',['File 5']+typing('**bold**')+['Backspace'],'**bold*',render=[('**',0),('bold',1),('*',0)],caret=7,clipboard_raw_since=7)
    check('Backspace leaves opening emphasis',['Backspace'],'**bold',render=[('**',0),('bold',1)],caret=6,clipboard_raw_since=7)
    check('Paste continues destination parser state',[['Left Ctrl','V']],'**bold**bold**',render=[('**',0),('bold',1),('**bold**',0)],caret=14,clipboard_raw_since=7)
    check('Temporary clipboard name cannot collide',['File 7']+typing('keep')+[['Left Ctrl','S']]+typing('BW clip 000')+['Enter','Clear File',['Left Ctrl','V']],'**bold**',render=[('**',0),('bold',1),('**',0)],caret=8,clipboard_raw_since=7,named={'BW clip 000':'keep'},file_count=9)
    check('Cut styled letters leaves plain clipboard',['File 6']+typing('**bold**')+['Home','Right','Right']+[['Left Shift','Right']]*4+[['Left Ctrl','X']],'****',render=[('****',0)],caret=2,clipboard='bold',clipboard_faces=[0]*4,file_count=9)
    check('Paste styled letters restores source',[['Left Ctrl','V']],'**bold**',render=[('**',0),('bold',1),('**',0)],caret=6,clipboard_raw_since=15,file_count=9)
    plain='**plain**'
    check('Paste unwrapped plain clipboard',['File 8',['Left Ctrl','V']],plain,render=[('**',0),('plain',1),('**',0)],caret=9,fixture=dict(clipboard=plain),clipboard=plain,file_count=9)
    check('Empty paste replaces selection',[['Left Ctrl','A'],['Left Ctrl','V']],'',render=[],caret=0,fixture=dict(clipboard=''),clipboard='',file_count=9)
    payload='**bold**\r'*10+'tail'
    source_faces=[piece for _ in range(10)for piece in [('**',0),('bold',1),('**\r',0)]]+[('tail',0)]
    panel=[piece for _ in range(4)for piece in [('**',0),('bold',1),('**\r',0)]]+[('tail',0)]
    check('Stream and restore multiline clipboard',[['Left Ctrl','V']],payload,render=panel,source_render=source_faces,caret=len(payload),fixture=dict(clipboard=payload),clipboard=payload,file_count=9)
    literal='a\xa7b'
    check('Plain reserved byte is escaped without becoming metadata',[['Left Ctrl','A'],'Delete',['Left Ctrl','V']],literal,render=[(literal,0)],caret=3,fixture=dict(clipboard=literal),clipboard=literal,file_count=9)
    check('Control Backspace follows native forward-delete alias',['Home','Right',['Left Ctrl','Backspace']],'ab',render=[('ab',0)],caret=1,clipboard_raw_since=20,file_count=9)
    check('Control Delete previews native single-character deletion',['Home',['Left Ctrl','Delete']],'b',render=[('b',0)],caret=0,clipboard_raw_since=20,file_count=9)
    check('Backspace at start is a no-op',['Backspace'],'b',render=[('b',0)],caret=0,clipboard_raw_since=20,file_count=9)
    check('Cut without selection preserves source and clipboard',[['Left Ctrl','X']],'b',render=[('b',0)],caret=0,clipboard_raw_since=20,file_count=9)
    check('Paste replaces forward selection',[['Left Shift','Right'],['Left Ctrl','V']],literal,render=[(literal,0)],caret=3,clipboard_raw_since=20,file_count=9)
    check('Append after quoted-byte paste uses checkpoint',typing(' **tail**'),literal+' **tail**',render=[(literal+' **',0),('tail',1),('**',0)],caret=12,clipboard_raw_since=20,file_count=9,perf_parsed_budget=[25,32])
    growing='**bold**\r'*56+'padding'
    assert len(growing)==511
    growing_faces=[piece for _ in range(56)for piece in [('**',0),('bold',1),('**\r',0)]]+[('padding',0)]
    growing_panel=[piece for _ in range(4)for piece in [('**',0),('bold',1),('**\r',0)]]+[('padding',0)]
    check('Clipboard growth can relocate document buffers',[['Left Ctrl','A'],['Left Ctrl','V']],growing,render=growing_panel,source_render=growing_faces,caret=511,fixture=dict(clipboard=growing),clipboard=growing,file_count=9)
    check('Copy literal reserved byte remains plain',[['Left Ctrl','A'],'Delete',['Left Ctrl','V'],['Left Ctrl','A'],['Left Ctrl','C'],'Right'],literal,render=[(literal,0)],caret=3,fixture=dict(clipboard=literal),clipboard=literal,file_count=9)
    for entry in checks:
        entry.setdefault('file_count',8)
        if 'fixture' in entry and 'clipboard' in entry['fixture']:entry['clipboard_format']=entry['fixture'].get('clipboard_format',1)

elif args.case == 'splice-long':
    if args.font!='sans':parser.error('splice-long requires Sans Small')
    paragraph='a'*9000;visible=('a'*52+'\r')*4+'a'*(9000%52)
    full=paragraph+'**bold**';panel=[(visible+'**',0),('bold',1),('**',0)];faces=[(paragraph+'**',0),('bold',1),('**',0)]
    check('Seed long styled paragraph',['File 2','End'],full,fixture=dict(slot=2,text=full),render=panel,source_render=faces,caret=9008)
    check('Delete retains semantic EOF checkpoint',['Backspace'],paragraph+'**bold*',render=[(visible+'**',0),('bold',1),('*',0)],source_render=[(paragraph+'**',0),('bold',1),('*',0)],caret=9007,perf_parsed_budget=[1,8])
    check('Reclose emphasis without paragraph parse',typing('*'),full,render=panel,source_render=faces,caret=9008,perf_parsed_budget=[2,8])
    check('Select long paragraph suffix',[['Left Shift','Left']]*8,full,render=panel,source_render=faces,selection=True,invert=[216,224],caret=9000)
    check('Cut preserves plain prefix',[['Left Ctrl','X']],paragraph,render=[(visible,0)],source_render=[(paragraph,0)],caret=9000,clipboard='**bold**',clipboard_source='**bold**')
    check('Paste restores long paragraph styling',[['Left Ctrl','V']],full,render=panel,source_render=faces,caret=9008,clipboard_raw_since=5)
    final=full+' **tail**';last=[(visible+'**',0),('bold',1),('** **',0),('tail',1),('**',0)]
    all_faces=[(paragraph+'**',0),('bold',1),('** **',0),('tail',1),('**',0)]
    check('Append after paste uses semantic checkpoint',typing(' **tail**'),final,render=last,source_render=all_faces,caret=9017,perf_parsed_budget=[6,32],clipboard_raw_since=5)
    scrolled=('a'*52+'\r')*3+'a'*(9000%52)
    check('Enter after range edits keeps checkpoint', ['Enter'],final+'\r',render=[(scrolled+'**',0),('bold',1),('** **',0),('tail',1),('**\r',0)],source_render=all_faces+[('\r',0)],caret=9018,perf_parsed_budget=[7,8],clipboard_raw_since=5)
elif args.case == 'splice-memory':
    check('Prepare paste failure source',['File 2']+typing('recoverable')+['Clear File','Enter','File 1']+typing('safe'),'safe',caret=4)
    check('Low memory paste replaces selection without backup',[['Left Ctrl','A'],['Left Ctrl','V']],'clipboard keeps',fixture=dict(pressure=True),caret=15,clipboard='clipboard keeps',fallbacks=1)
    check('Release pressure retains completed paste',[], 'clipboard keeps',fixture=dict(release_pressure=True),caret=15,clipboard='clipboard keeps',fallbacks=1)
    check('Paste succeeds after memory released',[['Left Ctrl','V']],'clipboard keepsclipboard keeps',caret=30,clipboard='clipboard keeps',file_count=8,fallbacks=1)
    check('Other recovery extent survives paste',['File 2',['Left Ctrl','Left Shift','R'],'End'],'recoverable',caret=11,clipboard='clipboard keeps',file_count=8)
elif args.case in ('paste-fallback','paste-fallback-styled'):
    check('Seed recovery and reverse selection',['File 2']+typing('recoverable')+['Clear File','Enter','File 1']+typing('safe tail')+[['Left Shift','Left']]*4,'safe tail',selection=True,invert=[5,9],caret=5)
    check('Fallback replaces reverse selection with styled source',[['Left Ctrl','V']],'safe **bold** ',fixture=dict(pressure=True,pressure_clipboard='**bold** '),render=[('safe **',0),('bold',1),('** ',0)],caret=14,clipboard='**bold** ',fallbacks=1,file_count=9)
    check('Fallback appends without a selection',[['Left Ctrl','V']],'safe **bold** **bold** ',render=[('safe **',0),('bold',1),('** **',0),('bold',1),('** ',0)],caret=23,clipboard='**bold** ',fallbacks=2,file_count=9)
    check('Forward selection before fallback',['Home']+[['Left Shift','Right']]*5,'safe **bold** **bold** ',render=[('safe **',0),('bold',1),('** **',0),('bold',1),('** ',0)],selection=True,invert=[0,5],caret=5)
    check('Fallback replaces forward selection',[['Left Ctrl','V']],'**bold** **bold** **bold** ',render=[('**',0),('bold',1),('** **',0),('bold',1),('** **',0),('bold',1),('** ',0)],caret=9,clipboard='**bold** ',fallbacks=3,file_count=9)
    check('Copy partial emphasis has no hidden styling',['Home','Right','Right']+[['Left Shift','Right']]*4+[['Left Ctrl','C'],'Right'],'**bold** **bold** **bold** ',render=[('**',0),('bold',1),('** **',0),('bold',1),('** **',0),('bold',1),('** ',0)],caret=7,clipboard='bold',clipboard_faces=[0]*4)
    check('Release pressure',[],'**bold** **bold** **bold** ',fixture=dict(release_pressure=True),render=[('**',0),('bold',1),('** **',0),('bold',1),('** **',0),('bold',1),('** ',0)],caret=7,clipboard='bold',file_count=8)
    check('Recovery survives fallback and copy',['File 2',['Left Ctrl','Left Shift','R'],'End'],'recoverable',caret=11,clipboard='bold')
    check('Select source before oversized fallback',['File 1',['Left Ctrl','A']],'**bold** **bold** **bold** ',render=[('**',0),('bold',1),('** **',0),('bold',1),('** **',0),('bold',1),('** ',0)],selection=True,invert=[0,27],caret=27)
    large='x'*600
    checks.append(dict(name='Reject incomplete fallback before deleting selection',keys=[['Left Ctrl','V']],mode=5,error=0x01000001,fixture=dict(pressure=True,pressure_clipboard=large),clipboard=large,screen='BetaWriter\nNot enough file memory\n\nEscape:back  File keys:switch'))
    check('Free pressure after rejected fallback',[],'**bold** **bold** **bold** ',fixture=dict(release_pressure=True),screen='BetaWriter\nNot enough file memory\n\nEscape:back  File keys:switch')
    checks[-1]['mode']=5
    check('Rejected fallback preserves complete selection',['Escape'],'**bold** **bold** **bold** ',render=[('**',0),('bold',1),('** **',0),('bold',1),('** **',0),('bold',1),('** ',0)],selection=True,invert=[0,27],caret=27,clipboard=large,fallbacks=3)
    if args.case=='paste-fallback-styled':checks=checks[:8]
elif args.case == 'splice-limits':
    import struct
    check('Prepare limit source',typing('safe'),'safe',caret=4)
    maximum=dict(settings=True,message=0x1d,type=0x102,id=0x1010,reply=0,data=struct.pack('>III',512,512,36864).decode('latin1'))
    check('Set native paste maximum',[],'safe',fixture=dict(transport=[maximum]),caret=4)
    large='x'*600
    checks.append(dict(name='Oversized paste retains selection',keys=[['Left Ctrl','A'],['Left Ctrl','V']],mode=5,error=0x01000001,fixture=dict(clipboard=large),clipboard=large,preserve_from=2,file_count=8,screen='BetaWriter\nNot enough file memory\n\nEscape:back  File keys:switch'))
    check('Original selection survives size rejection',['Escape'],'safe',selection=True,invert=[0,4],caret=4)
    opaque='\xb2\x00\xb2\xb1\x00\xb1\xbf\x04\x04\xbf\xb2\x00\xb2\xb1\x00\xb1'
    checks.append(dict(name='Unsupported encoded clipboard is rejected',keys=[['Left Ctrl','V']],mode=5,error=0x01000002,fixture=dict(clipboard=opaque),clipboard=opaque,preserve_from=2,file_count=8,screen='BetaWriter\nUnable to open or update document\n\nEscape:back  File keys:switch'))
    check('Selected source survives clipboard rejection',['Escape'],'safe',selection=True,invert=[0,4],caret=4,file_count=8)
    protected='\xb2\x00\xb2\xb1\x02\xb1locked\xb2\x00\xb2\xb1\x00\xb1'
    checks.append(dict(name='Protected clipboard header is rejected',keys=[['Left Ctrl','V']],mode=5,error=0x01000002,fixture=dict(clipboard=protected),clipboard=protected,preserve_from=2,file_count=8,screen='BetaWriter\nUnable to open or update document\n\nEscape:back  File keys:switch'))
    check('Protection rejection retains original selection',['Escape'],'safe',selection=True,invert=[0,4],caret=4,file_count=8)
    expansion='**b** '*70
    checks.append(dict(name='Style expansion failure precedes selection deletion',keys=[['Left Ctrl','V']],mode=5,error=0x01000001,fixture=dict(clipboard=expansion),clipboard=expansion,preserve_from=2,file_count=8,fallbacks=0,screen='BetaWriter\nNot enough file memory\n\nEscape:back  File keys:switch'))
    check('Expansion failure retains original selection',['Escape'],'safe',selection=True,invert=[0,4],caret=4,clipboard=expansion,file_count=8)


elif args.case == 'markdown-capacity':
    import struct
    source='a'*505+'**bold*'
    assert len(source)==512
    visible=('a'*44+'\n')*7+('a'*21+'**bold*')
    check('Prepare full document',['File 2','End'],source,screen=visible,caret=512,fixture=dict(slot=2,text=source))
    setting=dict(settings=True,message=0x1d,type=0x102,id=0x1010,reply=0,
                 data=struct.pack('>III',512,512,36864).decode('latin1'))
    check('Set native maximum',[],source,screen=visible,caret=512,fixture=dict(transport=[setting]))
    checks.append(dict(name='Reject closing delimiter without restyling',keys=typing('*'),text=source,
                       mode=5,error=0x01000001,preserve_from=2,
                       screen='BetaWriter\nNot enough file memory\n\nEscape:back  File keys:switch'))
    check('Rejected edit retains source and caret',['Escape'],source,screen=visible,caret=512)
elif args.case == 'markdown-incremental':
    if args.font!='sans':parser.error('incremental reference requires Sans Small')
    paragraph='a'*9000
    visible=('a'*52+'\r')*4+'a'*(9000%52)
    check('Seed EOF lexical checkpoint',['File 2','End'],paragraph,fixture=dict(slot=2,text=paragraph),render=[(visible,0)],source_render=[(paragraph,0)],caret=9000)
    check('Append delimiters without paragraph parse',typing('**bold**'),paragraph+'**bold**',render=[(visible+'**',0),('bold',1),('**',0)],source_render=[(paragraph+'**',0),('bold',1),('**',0)],caret=9008,perf_parsed_budget=[1,32])
    check('Ordinary append advances lexer state',typing('x'),paragraph+'**bold**x',render=[(visible+'**',0),('bold',1),('**x',0)],source_render=[(paragraph+'**',0),('bold',1),('**x',0)],caret=9009,perf_not_parsed_since=2)
    check('Underscore flanking resumes from checkpoint',typing(' _italic_'),paragraph+'**bold**x _italic_',render=[(visible+'**',0),('bold',1),('**x _',0),('italic',2),('_',0)],source_render=[(paragraph+'**',0),('bold',1),('**x _',0),('italic',2),('_',0)],caret=9018,perf_parsed_budget=[3,32])
    scrolled=('a'*52+'\r')*3+'a'*(9000%52)
    check('Wrapped newline renews checkpoint',typing('\r**tail**'),paragraph+'**bold**x _italic_\r**tail**',render=[(scrolled+'**',0),('bold',1),('**x _',0),('italic',2),('_\r**',0),('tail',1),('**',0)],source_render=[(paragraph+'**',0),('bold',1),('**x _',0),('italic',2),('_\r**',0),('tail',1),('**',0)],caret=9027,perf_parsed_budget=[4,32])

elif args.case == 'prescroll':
    if args.font!='sans':parser.error('prescroll requires the four-face Sans profile')
    import importlib.util
    spec=importlib.util.spec_from_file_location('prescroll_reference_fonts',REPO/'fonts/fontgen.py')
    fontgen=importlib.util.module_from_spec(spec);spec.loader.exec_module(fontgen)
    glyphs=[fontgen.load(REPO/f'fonts/build/bdf/BetaWiseSans/BetaWiseSans-Small-{face}.bdf','iso8859-1',0x3f) for face in ('Regular','Bold','Italic','BoldItalic')]
    def panel(spans, caret, top=None, selection=None):
        # Independent glyph-width reference; these fixtures contain no spaces,
        # so native word-boundary wrapping cannot affect the authored layout.
        rows=[[]];x=0;positions={0:(0,0)};ordinal=0
        for text,face in spans:
            for ch in text:
                width=glyphs[face][ord(ch)].width if ch!='\r' else 0
                if ch!='\r' and x+width>258:rows.append([]);x=0
                positions[ordinal]=(len(rows)-1,x)
                rows[-1].append((ch,face,ordinal));ordinal+=1
                if ch=='\r':rows.append([]);x=0
                else:x+=width
        positions[ordinal]=(len(rows)-1,x)
        row,cx=positions[caret]
        if top is None:top=max(0,row-4)
        visible=[];selected=[];count=0
        for j,line in enumerate(rows[top:top+5]):
            if j and (not rows[top+j-1] or rows[top+j-1][-1][0]!='\r'):
                visible.append(('\r',0));count+=1
            for ch,face,offset in line:
                visible.append((ch,face))
                if selection and selection[0]<=offset<selection[1]:selected.append(count)
                count+=1
        result=dict(render=visible,source_render=spans,cursor=[cx,(row-top)*13],viewport=rows[top][0][2] if rows[top] else ordinal)
        if selection:result.update(selection=True,invert=[min(selected),max(selected)+1])
        return result
    spans=[('a'*9000+'**',0),('b'*60,1),('**_',0),('c'*60,2),('_***',0),('d'*60,3),('***',0)]
    source=''.join(t for t,_ in spans);n=len(source)
    check('Mixed faces before bottom-row Enter',['File 2','End'],source,fixture=dict(slot=2,text=source),caret=n,prescrolls=0,**panel(spans,n))
    entered=spans+[('\r',0)]
    check('Pre-scroll preserves mixed face boundaries',['Enter'],source+'\r',caret=n+1,prescrolls=1,**panel(entered,n+1))
    check('Seed mixed faces for selection replacement',['File 4','End'],source,fixture=dict(slot=4,text=source),caret=n,**panel(spans,n))
    check('Select backward across styled tail',[['Left Shift','Left']]*7,source,caret=n-7,prescrolls=1,**panel(spans,n-7,selection=(n-7,n)))
    replaced=spans[:-2]+[('d'*56,3),('\r',0)]
    # Selection includes four bold-italic letters, closing markers and newline.
    replacement=''.join(t for t,_ in replaced)
    check('Enter replaces reverse selection at styled boundary',['Enter'],replacement,caret=len(replacement),prescrolls=2,**panel(replaced,len(replacement)))
    simple='a'*9000
    check('Seed forward-selection bottom row',['File 3','End'],simple,fixture=dict(slot=3,text=simple),caret=9000,**panel([(simple,0)],9000))
    check('Select forward on bottom row',['Left']*3+[['Left Shift','Right']]*3,simple,caret=9000,**panel([(simple,0)],9000,selection=(8997,9000)))
    check('Enter replaces forward selection without stale geometry',['Enter'],simple[:-3]+'\r',caret=8998,prescrolls=3,**panel([(simple[:-3]+'\r',0)],8998))
    check('Selection remains native after pre-scroll',['Home']+[['Left Shift','Right']]*4,simple[:-3]+'\r',caret=4,**panel([(simple[:-3]+'\r',0)],4,selection=(0,4)))
elif args.case == 'scroll-cost':
    if args.font!='sans':parser.error('scroll-cost requires Sans Small')
    paragraph='a'*9000;source=paragraph+'\r'*6+'aaaa'
    check('End with following paragraphs',['File 2','End'],source,fixture=dict(slot=2,text=source),render=[('\r'*4+'aaaa',0)],source_render=[(source,0)],caret=9010,cursor=[20,52])
    check('Navigate up into long paragraph',['Up']*6,source,render=[('aaaa\r\r\r\r',0)],source_render=[(source,0)],caret=9000,cursor=[20,0],viewport=8996)
    source=paragraph+'\r'*7+'aaaa'
    check('Enter with visible room',['Enter'],source,render=[('aaaa\r\r\r\r',0)],source_render=[(source,0)],caret=9001,cursor=[0,13],viewport=8996)
    check('Scroll upward across paragraph',['Up']*2,source,render=[('a'*52+'\raaaa\r\r\r',0)],source_render=[(source,0)],caret=8944,cursor=[0,0],viewport=8944)
    check('Scroll downward past paragraph',['Down']*5,source,render=[('aaaa\r\r\r\r',0)],source_render=[(source,0)],caret=9004,cursor=[0,52],viewport=8996)
    visible=('a'*52+'\r')*4+'aaaa'
    check('End before prescroll',['File 3','End'],paragraph,fixture=dict(slot=3,text=paragraph),render=[(visible,0)],source_render=[(paragraph,0)],caret=9000,cursor=[20,52],viewport=8788)
    visible=('a'*52+'\r')*3+'aaaa'
    check('Public scan prescroll preserves caret',[],paragraph,fixture=dict(prescroll=True),render=[(visible,0)],source_render=[(paragraph,0)],caret=9000,cursor=[20,39],viewport=8840)
    check('Enter after public scan prescroll',['Enter'],paragraph+'\r',render=[(visible+'\r',0)],source_render=[(paragraph+'\r',0)],caret=9001,cursor=[0,52],viewport=8840)
    check('End before buffered prescroll',['File 4','End'],paragraph,fixture=dict(slot=4,text=paragraph),render=[(('a'*52+'\r')*4+'aaaa',0)],source_render=[(paragraph,0)],caret=9000,cursor=[20,52],viewport=8788)
    check('Buffered prescroll and real Enter',['Enter'],paragraph+'\r',fixture=dict(prescroll=True,defer_redraw=True),render=[(visible+'\r',0)],source_render=[(paragraph+'\r',0)],caret=9001,cursor=[0,52],viewport=8840)

elif args.case == 'wrap-cost':
    if args.font!='sans':parser.error('wrap-cost requires Sans Small')
    paragraph='a'*9047;visible=('a'*52+'\r')*4+'a'*51
    check('Bottom row just before forced wrap',['File 2','End'],paragraph,fixture=dict(slot=2,text=paragraph),render=[(visible,0)],source_render=[(paragraph,0)],caret=9047,cursor=[255,52],viewport=8788)
    paragraph+='a'
    check('Last glyph fitting bottom row',typing('a'),paragraph,render=[(visible+'a',0)],source_render=[(paragraph,0)],caret=9048,cursor=[260,52],viewport=8788)
    paragraph+='a'
    check('Forced wrap scrolls long paragraph',typing('a'),paragraph,render=[(('a'*52+'\r')*4+'a',0)],source_render=[(paragraph,0)],caret=9049,cursor=[5,52],viewport=8840)
    paragraph='a'*9000+' '+'a'*46;visible=('a'*52+'\r')*4+'aaaa '+'a'*46
    check('Bottom row before wrapping a word',['File 3','End'],paragraph,fixture=dict(slot=3,text=paragraph),render=[(visible,0)],source_render=[(paragraph,0)],caret=9047,cursor=[253,52],viewport=8788)
    for i,x in ((1,258),(2,263)):
        paragraph+='a';visible+='a'
        check('Word still fits bottom row '+str(i),typing('a'),paragraph,render=[(visible,0)],source_render=[(paragraph,0)],caret=9047+i,cursor=[x,52],viewport=8788)
    paragraph+='a'
    check('Whole word wrap scrolls long paragraph',typing('a'),paragraph,render=[(('a'*52+'\r')*3+'aaaa \r'+'a'*49,0)],source_render=[(paragraph,0)],caret=9050,cursor=[245,52],viewport=8840)
elif args.case == 'typing-cost':
    if args.font!='sans':parser.error('typing-cost requires Sans Small')
    paragraph='a'*9000
    visible=('a'*52+'\r')*4+'a'*(9000%52)
    check('Native long paragraph',['File 2','End'],paragraph,fixture=dict(slot=2,text=paragraph),render=[(visible,0)],source_render=[(paragraph,0)],caret=9000)
    check('Native ordinary character insertion',typing('abcdefgh'),paragraph+'abcdefgh',render=[(visible+'abcdefgh',0)],source_render=[(paragraph+'abcdefgh',0)],caret=9008)
    check('Native backspace',['Backspace'],paragraph+'abcdefg',render=[(visible+'abcdefg',0)],source_render=[(paragraph+'abcdefg',0)],caret=9007)
    check('Native selection cut',[['Left Shift','Left']]*3+[['Left Ctrl','X']],paragraph+'abcd',render=[(visible+'abcd',0)],source_render=[(paragraph+'abcd',0)],caret=9004,clipboard_source='efg')
    check('Native clipboard paste',[['Left Ctrl','V']],paragraph+'abcdefg',render=[(visible+'abcdefg',0)],source_render=[(paragraph+'abcdefg',0)],caret=9007)
    check('Native forward delete',['Left','Delete'],paragraph+'abcdef',render=[(visible+'abcdef',0)],source_render=[(paragraph+'abcdef',0)],caret=9006)
    scrolled=('a'*52+'\r')*3+'a'*(9000%52)
    check('Native paragraph break',['End','Enter'],paragraph+'abcdef\r',render=[(scrolled+'abcdef\r',0)],source_render=[(paragraph+'abcdef\r',0)],caret=9007,callback_budget=dict(message=0x20,milliseconds=1200))


elif args.case == 'layout':
    if args.font!='sans':parser.error('layout comparison requires --font sans')
    paragraph='a'*9000
    text=paragraph+'**bold**'
    encoded=paragraph+'**\xb1\x04\xb1bold\xb2\x04\xb2**'
    visible=('a'*52+'\r')*4+'a'*(9000%52)
    kw=dict(render=[(visible+'**',0),('bold',1),('**',0)],source_render=[(paragraph+'**',0),('bold',1),('**',0)],caret=9008)
    check('Identical styled 9000-byte paragraph',['File 2','End'],text,fixture=dict(slot=2,text=encoded),**kw)
    check('Public refresh seek and font reflow preserve source',['End'],text,fixture=dict(layout=True),**kw)
elif args.case in ('usb','fonts-usb'):
    first='**first**' if args.styled else 'first'
    connected='BetaWriter USB keyboard\nSend:document  Ctrl+File:select\n\nEscape:cancel Send'
    sending='BetaWriter USB keyboard\nSending document...\n\nEscape:cancel Send'
    def event(message,reply,**kw): return dict(message=message,reply=reply,**kw)
    def transfer(name,events,text,screen=connected):
        check(name,[],text,screen=screen,usb=True,fixture=dict(transport=events))
    check('Prepare both USB source workspaces',typing(first)+['File 2']+typing('second')+['File 1'],first)
    transfer('Attach keyboard session',[event(0x30001,17,input='\0',phase=0)],first)
    transfer('Ordinary keys retain ROM passthrough',[event(0x3001e,0,key=0x24,capacity=1024),event(0x3001f,0,key=0xa4,capacity=1024)],first)
    transfer('Native short Send',[event(0x3001e,6,key=0x2a,capacity=1024,output=first,phase=5)],first,sending)
    transfer('Drain completes native Send',[event(0x30008,0,capacity=1024,phase=0)],first)
    transfer('PC File selection and swallowed release',[event(0x3001e,1,key=0x402c,capacity=1024),event(0x3001f,1,key=0x40ac,capacity=1024)],'second')
    transfer('Small caller buffer is honored',[event(0x3001e,6,key=0x2a,capacity=3,output='sec',phase=1)],'second',sending)
    transfer('Small chunks complete in order',[event(0x30007,6,capacity=3,output='ond',phase=5),event(0x30008,0,capacity=1024,phase=0)],'second')
    transfer('Restart Send before cancellation',[event(0x3001e,6,key=0x2a,capacity=3,output='sec',phase=1)],'second',sending)
    transfer('Busy File switch is refused',[event(0x3011e,1,key=0x402d,phase=1),event(0x3011f,1,key=0x40ad,phase=1)],'second',sending)
    transfer('Busy Escape cancels Send',[event(0x3011e,19,key=0x48,phase=2),event(0x30008,0,capacity=1024,phase=0)],'second')
    transfer('Mac File source selection',[event(0x3001e,1,key=0x502d,capacity=1024),event(0x3001f,1,key=0x50ad,capacity=1024)],first)
    suspended='BetaWriter USB keyboard\nComputer suspended\n\nEscape:cancel Send'
    transfer('Suspend',[event(0x30012,0,input='\1',phase=3)],first,suspended)
    transfer('Suspended key requests native wake',[event(0x3021e,9,key=0x24,phase=3)],first,suspended)
    transfer('Resume',[event(0x30013,0,phase=0)],first)
    transfer('Detach accepts null request',[event(0x3000c,0,null=True)],first)
    transfer('Get Utility is explicitly rejected',[event(0x40001,8),event(0x40002,8,input='\x04')],first)
    check('Normal editing after USB',['End']+typing('.'),first+'.')
elif args.case == 'manager':
    import struct
    def packet(op,arg=0,word=0):
        body=struct.pack('>BIH',op,arg,word)
        return (body+bytes([sum(body)&255])).decode('latin1')
    def command(op,status,arg=0,word=0,**kw):return dict(manager=True,native=0x410c82,packet=packet(op,arg,word),status=status,**kw)
    ident=0xff60 if args.private else 0xa000
    def peer(name,events,text):check(name,[],text,fixture=dict(transport=events))
    check('Prepare Manager files and unbound archive',typing('archive')+[['Left Ctrl','S']]+typing('Archive')+['Enter','Clear File']+typing('one')+['File 2']+typing('two')+['File 1'],'one',named={'Archive':'archive'},file_id=9)
    text='**incoming**' if args.styled else 'incoming text'
    events=[dict(message=0x1a,reply=0),dict(native=0x412c82,args=[])]
    for slot,source in enumerate(['one','two','','','','','',''],1):
        events += [command(0x12,0x53,(0x80000<<8)|slot,ident,argument=len(source))]
        if source: events += [command(0x10,0x4d,payload=source)]
    events += [command(0x14,0x50,(1<<24)|len(text),ident),command(0x02,0x42,len(text),sum(text.encode())),
               dict(manager=True,native=0x412b20,packet=text[:8],no_response=True),dict(manager=True,native=0x412b20,packet=text[8:],status=0x43),command(0x15,0x51),dict(message=0,reply=0)]
    peer('Eight numbered reads and replacement upload',events,text)
    peer('Retrieve imported source again',[dict(message=0x1a,reply=0),command(0x12,0x53,(0x80000<<8)|1,ident),command(0x10,0x4d,payload=text),dict(message=0x19,reply=0)],text)
    def resource(typ,ident,payload):return struct.pack('>HHH',typ,ident,len(payload))+payload
    maximum=struct.pack('>III',51200,512,102400)
    boolean=struct.pack('>HHH',0x1002,0x1001,0x1002)
    exported=(resource(0x102,0x1010,maximum)+resource(0x103,0x100f,boolean)+resource(0x103,0x8002,boolean)+bytes(6)).decode('latin1')
    peer('Manager native settings enumeration',[dict(message=0x1a,reply=0),command(0x0c,0x4b,9,ident,resources={'4112':maximum.decode('latin1'),'4111':boolean.decode('latin1'),'32770':boolean.decode('latin1')}),dict(message=0x19,reply=0)],text)
    updated=struct.pack('>III',2048,512,102400)
    stream=resource(0x102,0x1010,updated).decode('latin1')
    peer('Manager applies serialized maximum setting',[dict(message=0x1a,reply=0),command(0x0d,0x42,len(stream),sum(stream.encode('latin1'))),dict(manager=True,native=0x412b20,packet=stream,status=0x43),command(0x0e,0x4c,0,ident),command(0x0c,0x4b,9,ident,resources={'4112':updated.decode('latin1')}),dict(message=0x19,reply=0)],text)
    attributes=(b'Archive'+bytes(9)+b'secret\0'+bytes(1)+struct.pack('>IIIHH',1024,519,4,255,0)).decode('latin1')
    assert len(attributes)==40
    peer('Manager retrieves and applies file attributes',[dict(message=0x1a,reply=0),command(0x13,0x5a,1,ident,attributes=dict(name='Archive',tag=255)),command(0x1d,0x5b,1,ident),command(0x02,0x42,40,sum(attributes.encode('latin1'))),dict(manager=True,native=0x412b20,packet=attributes,status=0x43),command(0x1e,0x5c,1,ident),command(0x13,0x5a,1,ident,attributes=dict(name='Archive',password='secret',reserved=1024,tag=255)),dict(message=0x19,reply=0)],text)
    check('Incoming text returns to native editor',['End']+typing('.'),text+'.',named={'Archive':'archive','File 2':'two'})
    opaque='\xbf\x04\x04\xbf'
    events=[dict(message=0x1a,reply=0),command(0x1f,0x50,(9<<24)|len(opaque),ident),command(0x02,0x42,len(opaque),sum(opaque.encode('latin1'))),dict(manager=True,native=0x412b20,packet=opaque,status=0x43),command(0x15,0x51),dict(message=0,reply=0)]
    checks.append(dict(name='Unsupported raw restore is rejected before editing',keys=[],mode=5,error=0x05000001,fixture=dict(transport=events),raw_unchanged={'1':opaque},screen='BetaWriter\nUnsupported document or user mode\n\nEscape:back  File keys:switch'))
    check('Other document remains editable after rejected restore',['File 2'],'two',named={'Archive':'archive'})
elif args.case == 'settings':
    import struct
    def words(*values): return struct.pack('>'+'H'*len(values),*values).decode('latin1')
    def setting(message,ident,typ=0x103,**kw):return dict(settings=True,message=message,type=typ,id=ident,reply=0,**kw)
    def probe(name,events):check(name,[],'safe',fixture=dict(transport=events))
    check('Prepare settings source',typing('safe'),'safe')
    probe('Read native maximum', [setting(0x1c,0x1010,0x102,expected=words(0,51200,0,512,1,36864))])
    probe('Set maximum without truncation', [setting(0x1d,0x1010,0x102,data=words(0,2048,0,512,1,36864)),setting(0x1c,0x1010,0x102,expected=words(0,2048,0,512,1,36864))])
    probe('Set and read cursor style', [setting(0x1d,0x100f,data=words(0x1001,0x1001,0x1002)),setting(0x1c,0x100f,expected=words(0x1001,0x1001,0x1002))])
    probe('Restore cursor style', [setting(0x1d,0x100f,data=words(0x1002,0x1001,0x1002))])
    probe('Malformed and unknown settings rejected', [dict(settings=True,message=0x1d,type=0x102,id=0x1010,reply=1,data=words(0,0,0,512,1,36864)),dict(settings=True,message=0x1c,type=0x103,id=0xffff,reply=1)])
    probe('Password protection setting round trip', [setting(0x1d,0x8002,data=words(0x1001,0x1001,0x1002)),setting(0x1c,0x8002,expected=words(0x1001,0x1001,0x1002)),setting(0x1d,0x8002,data=words(0x1002,0x1001,0x1002))])
    probe('Restore maximum', [setting(0x1d,0x1010,0x102,data=words(0,51200,0,512,1,36864))])
elif args.case == 'stock':
    check('Create stock named archive',typing('archived')+[['Left Ctrl','S']]+typing('Archive')+['Enter'],'archived')
    check('Close stock archive',['Clear File','Y'],'')
    words=['one','two','three','four','five','six','seven','eight']
    for slot,word in enumerate(words,1): check(f'Stock workspace {slot}',[f'File {slot}']+typing(word),word)
elif args.case in ('adopt','rollback'):
    if not args.session: parser.error('adoption/rollback needs --session')
    words=['one','two','three','four','five','six','seven','eight']
    for slot,word in enumerate(words,1): check(f'Existing workspace {slot}',[f'File {slot}'],word)
elif args.case == 'resume':
    if not args.session: parser.error('resume needs --session')
    check('Retained first workspace and position', [], 'alpha bXta',caret=8)
    check('Retained second workspace', ['File 2'], 'two',caret=3)
elif args.case == 'protected':
    check('Prepare protected document',typing('safe'),'safe',fixture=dict(slot=8,text='locked',password='secret',protection=True,clear_passwords=True))
    check('Cancel password prompt',['File 8','Escape'],'safe')
    check('Authorize case-insensitive password',['File 8']+typing('SeCrEt')+['Enter'],'locked')
    check('Return to unprotected workspace',['File 1'],'safe')
    for slot,payload,label in [(7,'\xb1\x02\xb1protected\xb2\x02\xb2','protected'),
                               (6,'\xa8<FORM></FORM>\x9d','form'),(5,'\xbf\x04\x04\xbf','opaque')]:
        checks.append(dict(name='Reject '+label,keys=[f'File {slot}'],mode=5,error=0x05000001,
                           fixture=dict(slot=slot,text=payload),raw_unchanged={str(slot):payload},
                           screen='BetaWriter\nUnsupported document or user mode\n\nEscape:back  File keys:switch'))
        check('Continue after '+label,['Escape']+typing('x'),'safe'+'x'*(8-slot))
elif args.case == 'memory':
    check('Retain recoverable text in another workspace',['File 2']+typing('recoverable')+['Clear File','Enter','File 1'],'')
    check('Prepare named document',typing('safe')+[['Left Ctrl','S']]+typing('Safe')+['Enter'],'safe')
    checks.append(dict(name='Creation fails without destroying text',keys=[['Left Ctrl','N']],
                       mode=5,error=0x01000001,fixture=dict(pressure=True),clipboard='clipboard keeps',preserve_from=2,
                       screen='BetaWriter\nNot enough file memory\n\nEscape:back  File keys:switch'))
    check('Source survives allocation failure',['Escape'],'safe',filename='Safe',clipboard='clipboard keeps')
    check('Release disposable pressure allocation',[],'safe',fixture=dict(release_pressure=True))
    check('Close succeeds after releasing memory',[['Left Ctrl','N']],'',named={'Safe':'safe'})
    check('Other workspace retains recovery extent',['File 2',['Left Ctrl','Left Shift','R']],'recoverable',clipboard='clipboard keeps')
elif args.case == 'viewport':
    source='pad\r'*12+'tail'
    screen='pad\n'*7+'tail'
    check('Native scrolling',typing(source),source,screen=screen,caret=52,viewport=20,cursor=[24,56])
    check('Other workspace has its own viewport',['File 2']+typing('other'),'other',caret=5,viewport=0)
    check('Scrolled workspace returns',['File 1'],source,screen=screen,caret=52,viewport=20,cursor=[24,56])
    check('Home returns to start',['Home'],source,screen='pad\n'*7+'pad',caret=0,viewport=0,cursor=[0,0])
    check('End restores scrolled view',['End'],source,screen=screen,caret=52,viewport=20,cursor=[24,56])
    wrapped='a'*25+' '+'b'*25
    wrapped_screen='a'*25+'\n'+'b'*25
    check('Native automatic word wrap',['File 3']+typing(wrapped),wrapped,screen=wrapped_screen,caret=51,viewport=0,cursor=[150,8])
    check('Leave wrapped workspace',['File 4']+typing('side'),'side',caret=4)
    check('Return to wrapped caret',['File 3'],wrapped,screen=wrapped_screen,caret=51,viewport=0,cursor=[150,8])

if args.case in ('fonts','fonts-resume','fonts-scroll','fonts-system','fonts-wordtools','fonts-fixed','fonts-no-providers','fonts-initial'):
    for item in checks:
        item['global_font_reference']=None if args.case in ('fonts-system','fonts-initial') else 1 if args.case in ('fonts-scroll','fonts-wordtools','fonts-fixed','fonts-no-providers') else 2
        if item['text']=='**a** *b*' and item.get('document_font') and item['mode']==0:
            item['render']=[('**',0),('a',1),('** *',0),('b',2),('*',0)]

if args.case=='fonts-usb':
    checks[0]['keys']=[['Left Ctrl','Left Alt','Command','F'],'End','Enter']+checks[0]['keys']
    for item in checks:
        item['document_font']='system-small';item['font_height']=9
        item['global_font_reference']=1

if args.case in ('word-menu','packed-portable'):
    for checkpoint in checks:
        checkpoint.setdefault('file_count',8)
        checkpoint.setdefault('clipboard','')

if not stock:
    from word_menu_reference import prepare as prepare_word_menus
    prepare_word_menus(checks,out/'artifacts',args.rom)

(out/'checks.json').write_text(json.dumps(checks,indent=2)+'\n')
def lua(v):
    if v is None:return "nil"
    if isinstance(v,str): return '"'+''.join('\\%03d'%c for c in v.encode('latin1'))+'"'
    if isinstance(v,bool): return 'true' if v else 'false'
    if isinstance(v,(int,float)): return str(v)
    if isinstance(v,(list,tuple)): return '{'+','.join(lua(x) for x in v)+'}'
    if isinstance(v,dict): return '{'+','.join('['+lua(k)+']='+lua(x) for k,x in v.items())+'}'
    raise TypeError(v)
if args.case=='search':
    for checkpoint in checks:checkpoint.setdefault('clipboard','one ONE stone one')

if legacy_rom or args.session or args.case in ('fonts-no-providers','fonts-initial'):
    setup_keys=[]
elif stock:
    setup_keys=[['Left Ctrl','Left Alt','Command','F'],'Home','End','Enter']
else:
    all_families=args.case in ('fonts','fonts-resume','fonts-scroll','fonts-system','fonts-wordtools','fonts-fixed')
    setup_keys=[['Left Ctrl','Left Alt','Command','F'],'Home']+['Down']*(4 if all_families else 0)+['Enter']

config=dict(output=str(out),lcd_module=str(HERE/'NeoLCD.lua'),symbols=symbols,
            applet_id=0xff60 if args.private else 0xa000,stock=stock,resume=bool(args.session),
            legacy_rom=legacy_rom,measure_stack=args.case in ('foundation','word-menu','packed-portable','spelling','thesaurus','thesaurus-spanish','fonts-wordtools'),initialize_legacy_font=args.case=='fonts-initial',font_setup_keys=setup_keys,font_height=16 if legacy_rom or args.case=='fonts-no-providers' else (7 if args.fixed_font=='Small'else 6) if args.case=='fonts-fixed' else 13 if args.font=='sans' else 8,checks=checks)
if args.case == 'fonts-resume':
    # A retained session starts with its owned font, not the setup font that
    # fresh sessions select before their first checkpoint.
    config['font_height'] = checks[0]['font_height']
script='\n'.join('local '+k+'='+lua(v) for k,v in config.items())+'\n'+(HERE/'WriterHarness.lua').read_text()
if legacy_rom:
    # Hash-pinned old-ROM test addresses from independent dispatcher, file and
    # display audits. Production code continues to use public SDK calls.
    addresses={0xe0a:0xdda,0x355e:0x3526,0xfd2:0xf9a,0xfd6:0xf9e,
               0x34d2:0x349a,0x34da:0x34a2,0x48be:0x4368,
               0x5c72:0x571c,0x5c74:0x571e,0x426758:0x5d5310,
               0x423000:0x5d2000,0x424000:0x5d3000}
    import re
    script=re.sub(r'0x[0-9a-fA-F]+',lambda m:hex(addresses.get(int(m[0],16),int(m[0],16))),script)
(out/'run.lua').write_text(script)
with (out/'mame.log').open('w') as log:
    subprocess.run([str(mame),'asneo','-rompath',str(out/'roms'),'-nvram_directory',str(out/'nvram'),
                    '-cfg_directory',str(out/'cfg'),'-video','none','-sound','none','-nothrottle',
                    '-seconds_to_run','600','-autoboot_delay','0','-autoboot_script',str(out/'run.lua'), '-noreadconfig'],
                   stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},timeout=args.host_timeout,check=True, cwd=out.resolve())
log=(out/'mame.log').read_text()
assert 'PASS native writer suite' in log and 'FAIL ' not in log,log[-4000:]

from writer_assertions import verify
verify(out)
if args.case in ('markdown-large','markdown-incremental'):
    calls=json.loads((out/'character-layout-calls.json').read_text())
    assert not calls, ('typing invoked a public full-layout API',calls)
    native_full=[entry for entry in json.loads((out/'native-layout-modes.json').read_text())
                 if entry['message']==32 and entry['full']]
    assert not native_full, ('typing requested full native layout',native_full)

if args.case in ('splice','splice-long'):
    extra=[entry for entry in json.loads((out/'edit-layout-calls.json').read_text())if entry['stage']!=5]
    assert not extra,('formatting requested an extra full-layout API',extra)
    if args.case=='splice-long':
        extra_native=[entry for entry in json.loads((out/'native-layout-modes.json').read_text())
                      if entry['check']>1 and entry['full'] and entry['message']in(32,33) and entry['stage']!=5]
        assert not extra_native,('formatting requested internal full layout',extra_native)

if args.case=='prescroll':
    trace=json.loads((out/'enter-trace.json').read_text())
    assert not any(t['address']==0x42d58a for t in trace), 'pre-scrolled Enter rebuilt the viewport'
    enters=[t for t in json.loads((out/'native-edits.json').read_text()) if t['message']==32 and t['param']==13]
    assert len(enters)==3 and all(t['milliseconds']<100 for t in enters),('native Enter timing',enters)

if args.case=='wrap-cost':
    typed=[t for t in json.loads((out/'native-edits.json').read_text()) if t['message']==32]
    assert len(typed)==5 and all(t['milliseconds']<100 for t in typed),('native wrapping timing',typed)
    if not stock:
        callbacks=[t for t in json.loads((out/'callback-times.json').read_text()) if t['message']==32]
        assert len(callbacks)==5 and all(t['milliseconds']<100 for t in callbacks),('wrapping callback timing',callbacks)

if args.case in ('adopt', 'rollback'):
    before = {f['name']: f for f in json.loads((args.session/'results.json').read_text())[-1]['files']}
    after = {f['name']: f for f in json.loads((out/'results.json').read_text())[-1]['files']}
    assert before.keys() == after.keys(), 'file namespace changed'
    for name, old in before.items():
        for attribute in ('tag', 'password', 'source'):
            assert after[name][attribute] == old[attribute], (name, attribute)
    assert after['Archive']['raw_sha256'] == before['Archive']['raw_sha256'], 'unopened archive changed'
    reservations = {name: [old['reserved_length'], after[name]['reserved_length']]
                    for name, old in before.items() if old['reserved_length'] != after[name]['reserved_length']}
    (out/'namespace-check.json').write_text(json.dumps(dict(passed=True, source=str(args.session), files=len(before),
        reservation_changes=reservations, scope='Content compatibility only; fixture ROM reinitialization can repartition reservations. Not installer qualification.'),indent=2)+'\n')

inputs=list((out/'artifacts').iterdir())+list((out/'font-bdfs').glob('*.bdf'))+[HERE/'check-writer.py',HERE/'WriterHarness.lua',HERE/'writer_assertions.py',HERE/'editor_scrollbar.py',HERE/'NeoLCD.lua',FONT,
               REPO/'os3k/os3k.lds']+list(APP.glob('*.c'))+list(APP.glob('*.h'))+[APP/'Makefile']
(out/'evidence-manifest.json').write_text(json.dumps([dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in inputs],indent=2)+'\n')
print('PASS Writer',args.case,len(checks),'checkpoints and exact bitmap comparisons',out)
