"""Word-tool expectations authored from explicit text and independent ROM assets.

Thesaurus list contents come from the existing independent resource decoder,
never applet RAM or captured pixels. Spelling suggestions are the reviewed
original-provider contract example for runn, not a regenerated screen fixture.
"""
import importlib.util
import struct
import json
from pathlib import Path
from PIL import Image, ImageChops

SPELLING = ['run', 'ruin', 'rune', 'runt', 'rung', 'runny', 'runs']

def dictionary(image):
    source=Path(__file__).resolve().parents[3]/'research/dictionaries/thesaurus-resources.py'
    spec=importlib.util.spec_from_file_location('word_menu_dictionary',source)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.Thesaurus(image.read_bytes())

def prepare(checks, artifacts, rom_name='neo_3_15'):
    thes=None
    root=Path(__file__).resolve().parents[3]
    inventory=json.loads((root/'research/abi-audit/rom-inventory.json').read_text())
    entry=next(e for e in inventory if e['name']==rom_name)
    reference=WordMenuReference((root.parent/entry['path']).read_bytes(),rom_name=='neo_3_01')
    for check in checks:
        if check.get('mode')!=12 or check.get('document_view'):continue
        if 'word_menu' in check:
            if 'items' in check['word_menu']:check['word_menu']['columns']=reference.columns(check['word_menu']['items'])
            check['word_menu']['body_rows']=2 if reference.legacy else 5
            continue
        lines=check['screen'].split('\n')
        assert len(lines)==4,('word menu needs four authored logical rows',check['name'])
        phase=check.get('word_phase')
        result=dict(title=lines[0],footer=lines[3],rows=lines[1:3])
        if phase in (3,6):
            label,value=lines[1].split('[',1)
            result['field']=dict(label=label,text=value[:-1].rstrip(),caret=len(value[:-1].rstrip()),first=0)
        elif phase in (2,7,8) and lines[1].startswith('> '):
            chosen=lines[1][2:];following=lines[2]
            if phase==2:
                assert lines[0]=='Spelling: runn','unreviewed spelling suggestion query'
                candidates=[SPELLING]
            else:
                if thes is None:thes=dictionary(artifacts/'applet-a017.OS3KApp')
                query=lines[0].split(': ',1)[1].lower().encode('latin1')
                groups=thes.lookup(query)
                if phase==7:
                    classes=['noun','verb','adjective','adverb','other']
                    candidates=[[thes.words[g[1]].decode('latin1')+' ('+classes[g[2] if 0<=g[2]<5 else 4]+')'for g in groups]]
                else:
                    if lines[0].startswith('Antonyms:'):
                        groups=[next(other for other in thes.groups if other[1]==g[3])for g in groups if g[3]]
                    candidates=[[thes.words[i].decode('latin1')for i in g[4]]for g in groups]
            matches=[]
            for items in candidates:
                for selected,word in enumerate(items):
                    if word==chosen and (items[selected+1] if selected+1<len(items) else '')==following:
                        if (items,selected) not in matches:matches.append((items,selected))
            assert len(matches)==1,('ambiguous authored selection',check['name'],matches)
            result['items'],result['selected']=matches[0]
            result.pop('rows')
        if 'items'in result:result['columns']=reference.columns(result['items'])
        result['body_rows']=2 if reference.legacy else 5
        check['word_menu']=result

class WordMenuReference:
    def __init__(self, rom, legacy=False):
        self.legacy=legacy
        base=0x5c0000 if legacy else 0x410000
        height,maximum,stride,_,wp,op,bp=struct.unpack_from('>4BIII',rom,(0x5efa50 if legacy else 0x44d592)-base)
        assert height==(16 if legacy else 9)
        self.tiles=[]
        for code in range(256):
            width=rom[wp-base+code] if wp else maximum
            offset=struct.unpack_from('>H',rom,op-base+2*code)[0] if op else code*stride
            tile=Image.new('L',(width,height),255)
            for y in range(height):
                for x in range(width):
                    if rom[bp-base+offset+y//8*width+x]>>(y%8)&1:tile.putpixel((x,y),0)
            self.tiles.append(tile)
    def width(self,text):return sum(self.tiles[ord(c)].width for c in text)
    def columns(self,items):
        longest=max(map(len if self.legacy else self.width,items),default=0)
        if self.legacy:return max(c for c in (1,2,3)if c==1 or (longest+2<=40//c and len(items)>2*(c-1)))
        # Independent choice of the largest useful column count whose cells fit.
        return max(c for c in (1,2,3)if c==1 or (longest+8<=264//c and len(items)>5*(c-1)))
    def render(self, spec):
        canvas=Image.new('L',(264,64),255)
        def text(value,x,y,right):
            for c in value:
                tile=self.tiles[ord(c)]
                if x+tile.width>right:break
                canvas.paste(tile,(x,y));x+=tile.width
            return x
        if self.legacy:
            text(spec['title'][:40],12,0,252);text(spec['footer'][:40],12,48,252)
            if 'field'in spec:
                field=spec['field'];label=field['label'];capacity=38-len(label)
                visible=field['text'][field['first']:field['first']+capacity]
                value=label+('<'if field['first']else'[')+visible.ljust(capacity)+('>'if field['first']+capacity<len(field['text'])else']')
                text(value,12,16,252)
            elif 'items'in spec:
                items=spec['items'];selected=spec['selected'];columns=self.columns(items)
                first=selected//(columns*2)*(columns*2)
                for index in range(first,min(len(items),first+columns*2)):
                    column,row=divmod(index-first,2)
                    left=40*column//columns;right=40*(column+1)//columns
                    value=('> 'if index==selected else'  ')+items[index]
                    text(value[:right-left],12+left*6,(row+1)*16,12+right*6)
            else:
                for row,value in enumerate(spec.get('rows',[]),1):text(value[:40],12,row*16,252)
            return canvas
        text(spec['title'],2,0,262);text(spec['footer'],2,54,262)
        if 'field'in spec:
            field=spec['field'];left=text(field['label']+'[',2,9,248)
            text(field['text'][field['first']:],left,9,250);text(']',252,9,262)
            caret=left+self.width(field['text'][field['first']:field['caret']])
            assert caret<249
            canvas.paste(0,(caret,9,caret+1,18))
        elif 'items'in spec:
            items=spec['items'];selected=spec['selected'];columns=self.columns(items)
            capacity=5*columns;first=selected//capacity*capacity
            for index in range(first,min(len(items),first+capacity)):
                column,row=divmod(index-first,5)
                left=264*column//columns;right=264*(column+1)//columns;y=9*(row+1)
                text(items[index],left+2,y,right-2)
                if index==selected:canvas.paste(ImageChops.invert(canvas.crop((left,y,right,y+9))),(left,y))
        else:
            for row,value in enumerate(spec.get('rows',[]),1):text(value,2,row*9,262)
        return canvas
