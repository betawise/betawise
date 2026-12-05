"""Independent Python pixel layout/compositor for BrainWise acceptance.

Reads the reviewed fixed glyph assets, never a screen capture or C renderer's
output. Expression grammar and pixel placement are independently implemented.
"""
import re
import struct
from PIL import Image, ImageDraw
from pathlib import Path
APP=Path(__file__).resolve().parents[1]
source=(APP/'Pixels.c').read_text()
def table(name):
    body=re.search(r'\b'+name+r'\[.*?=\s*\{(.*?)\n\};',source,re.S)[1]
    return [list(map(int,re.findall(r'\d+',r))) for r in re.findall(r'\{([^}]+)\}',body)]
DIGITS,LETTERS,TINY,LOWER,MINI=map(table,['digits','letters','tiny','lower','mini'])
TOPICS=['Addition','Subtraction','Multiplication','Division','Fractions','Powers','Mixed']
def glyph(ch,small=False):
    h,w=(5,3) if small else (7,5)
    if ch.isdigit():rows=(TINY if small else DIGITS)[int(ch)]
    elif ch.islower() and not small:rows=LOWER[ord(ch)-97]
    elif ch.isupper() and not small:rows=LETTERS[ord(ch)-65]
    else:
        patterns={
          '+':[0,4,4,31,4,4,0],'-':[0,0,0,31,0,0,0],
          '*':[0,17,10,4,10,17,0],'/':[1,1,2,4,4,8,16],
          '(':[2,4,8,8,8,4,2],')':[8,4,2,2,2,4,8],
          '=':[0,0,31,0,31,0,0],'>':[0,8,4,2,4,8,0],
          ':':[0,0,4,0,0,4,0],'.':[0,0,0,0,0,0,4],
          '_':[0,0,0,0,0,0,31],'#':[10,10,31,10,31,10,10],
          '!':[4,4,4,4,0,0,4]}
        if small:patterns={'+':[0,2,7,2,0],'-':[0,0,7,0,0],'*':[0,5,2,5,0],'(':[1,2,2,2,1],')':[4,2,2,2,4]}
        rows=patterns.get(ch,[0]*h)
    im=Image.new('1',(w,h))
    for y,r in enumerate(rows):
        for x in range(w):im.putpixel((x,y),bool(r & 1<<(w-1-x)))
    return im

def label(im,x,y,s):
    for ch in s:
        g=glyph(ch);bounds=g.getbbox()
        if bounds:
            left,_,right,_=bounds
            if ch.isdigit():left,right=0,5
            im.paste(g.crop((left,0,right,7)),(x,y));x+=right-left+1
        else:x+=3

def small_label(im,x,y,s):
    for ch in s:
        if ch in 'PAnoitswer':rows=MINI['PAnoitswer'.index(ch)]
        elif ch==':':rows=[0,2,0,2,0]
        else:rows=[0]*5
        g=Image.new('1',(3,5))
        for yy,r in enumerate(rows):
            for xx in range(3):g.putpixel((xx,yy),bool(r & 1<<(2-xx)))
        bounds=g.getbbox()
        if bounds:
            left,_,right,_=bounds;im.paste(g.crop((left,0,right,5)),(x,y));x+=right-left+1
        else:x+=2

def parenthesis(height,small,closing):
    w=3 if small else 5
    im=Image.new('1',(w,height))
    # Delimiter caps surround the entire child, including its exponent.
    for yy in range(height):
        if yy in (0,height-1):xx=2 if small else 3
        elif not small and yy in (1,height-2):xx=2
        else:xx=1
        im.putpixel(((w-1-xx) if closing else xx,yy),1)
    return im

# Tuples encode mathematical layout only within this independent oracle.
def expression(s):
    tokens=re.findall(r'\d+|[^ ]',s);pos=0
    def parse(minimum=0):
        nonlocal pos
        t=tokens[pos];pos+=1
        if t=='(':
            a=('group',parse());assert tokens[pos]==')';pos+=1
        elif t=='-':a=('neg',parse(25))
        else:a=('num',t)
        while pos<len(tokens) and tokens[pos] in '+-*/^':
            op=tokens[pos];priority={'+':10,'-':10,'*':20,'/':20,'^':30}[op]
            if priority<minimum:break
            pos+=1;b=parse(priority if op=='^' else priority+1);a=(op,a,b)
        return a
    a=parse();assert pos==len(tokens);return a

def formula(n,small=False):
    cell,h=(4,5) if small else (6,7)
    if n[0]=='num':
        im=Image.new('1',(len(n[1])*cell-1,h))
        for j,ch in enumerate(n[1]):im.paste(glyph(ch,small),(j*cell,0))
        return im,h
    a,base=formula(n[1],small)
    if n[0] in ('group','neg'):
        im=Image.new('1',(a.width+cell*(2 if n[0]=='group' else 1),a.height))
        im.paste(a,(cell,0))
        if n[0]=='group':
            im.paste(parenthesis(a.height,small,False),(0,0))
            im.paste(parenthesis(a.height,small,True),(cell+a.width,0))
        else:im.paste(glyph('-',small),(0,base-h))
        return im,base
    b,bb=formula(n[2],True if n[0]=='^' else small)
    if n[0]=='^':
        above=base+b.height-1;im=Image.new('1',(a.width+b.width+1,above+a.height-base))
        im.paste(a,(0,b.height-1));im.paste(b,(a.width+1,0));return im,above
    if n[0]=='/':
        w=max(a.width,b.width)+4;im=Image.new('1',(w,a.height+b.height+5))
        im.paste(a,((w-a.width)//2,0));im.paste(b,((w-b.width)//2,a.height+5))
        ImageDraw.Draw(im).line((0,a.height+2,w-1,a.height+2),fill=1);return im,a.height+2+(h+1)//2
    above=max(base,bb);below=max(a.height-base,b.height-bb)
    im=Image.new('1',(a.width+b.width+cell+4,above+below))
    im.paste(a,(0,above-base));im.paste(glyph(n[0],small),(a.width+2,above-h))
    im.paste(b,(a.width+cell+4,above-bb));return im,above

def practice_menu(s,rom):
    im=Image.new('1',(264,65));d=ImageDraw.Draw(im)
    if rom:
        base=0x410000
        h,mw,stride,_,widths,offsets,bitmap=struct.unpack_from('>4BIII',rom,0x44d592-base)
        assert h==9 and mw<=16
    def text(x,y,limit,value):
        if not rom:
            label(im,x,y+1,value);return
        for ch in value:
            code=ord(ch);w=rom[widths-base+code] if widths else mw
            off=struct.unpack_from('>H',rom,offsets-base+2*code)[0] if offsets else code*stride
            if x+w>limit:break
            for yy in range(h):
                for xx in range(w):
                    if rom[bitmap-base+off+yy//8*w+xx]>>(yy%8)&1:im.putpixel((x+xx,y+yy),1)
            x+=w
    def invert(x,y,w,h):
        for yy in range(y,y+h):
            for xx in range(x,x+w):im.putpixel((xx,yy),not im.getpixel((xx,yy)))
    def rect(x,y,w,h):d.rectangle((x,y,x+w-1,y+h-1),outline=1)
    def arrow(x,y,right):
        for col in range(4):
            radius=3-col if right else col
            d.line((x+col,y+3-radius,x+col,y+3+radius),fill=1)
    def symbol(x,y,ch,scale=1):
        g=glyph(ch)
        if scale!=1:g=g.resize((g.width*scale,g.height*scale),Image.Resampling.NEAREST)
        im.paste(g,(x,y))
    text(4,1,96,'BrainWise');text(101,1,128,'Game')
    rect(130,0,130,12);text(146,1,253,'Number Hunt' if s['activity'] else 'Defense')
    if s['activity']:arrow(135,3,False)
    if not s['activity']:arrow(251,3,True)
    if s['menu_row']==0:invert(130,0,130,12)
    topic=s['topic'];first=max(0,topic-3)
    suffix=[' (+)',' (-)',' (x)',' (/)',' (1/2)',' (2^3)',' (+-x/)']
    for i in range(4):
        t=first+i;y=13+9*i
        if t>=7:break
        text(6,y,164,TOPICS[t]+suffix[t])
        if t==topic:
            if s['menu_row']==1:invert(2,y,164,9)
            else:d.line((3,y+8,162,y+8),fill=1)
    d.line((171,13,171,48),fill=1);text(183,14,260,'Practice')
    if topic<3:symbol(209,28,'+-*'[topic],2)
    elif topic==3:
        d.rectangle((207,34,220,35),fill=1)
        d.rectangle((213,27,214,28),fill=1);d.rectangle((213,41,214,42),fill=1)
    elif topic==4:
        symbol(212,26,'1');d.line((207,35,221,35),fill=1);symbol(212,38,'2')
    elif topic==5:symbol(205,30,'2',2);symbol(217,24,'3')
    else:symbol(201,28,'+',2);symbol(217,28,'*',2)
    text(5,52,48,'Level');rect(50,51,141,13)
    level=s['difficulty']
    if level:arrow(56,54,False)
    text(70,52,174,['Starter','Standard','Challenge'][level])
    if level<2:arrow(180,54,True)
    if s['menu_row']==2:invert(50,51,141,13)
    rect(204,51,56,13);text(217,52,257,'Start')
    if s['menu_row']==3:invert(204,51,56,13)
    return im

def reference(s,rom=None):
    if s['mode']==0:return practice_menu(s,rom)
    im=Image.new('1',(264,65));d=ImageDraw.Draw(im)
    d.line((53,0,53,63),fill=1)
    for x,y,t in [(1,1,'BrainWise'),(1,35,str(s['score'])),(3,55,'WAIT' if s['lock'] else s['input'] or '_')]:label(im,x,y,t)
    small_label(im,1,27,'Points:');small_label(im,1,45,'Answer')
    heart=['0110110','1111111','1111111','1111111','0111110','0011100','0001000']
    for i in range(s['lives']):
        for y,row in enumerate(heart):
            for x,bit in enumerate(row):
                if bit=='1':im.putpixel((4+i*16+x,14+y),1)
    d.rectangle((0,53,51,63),outline=1)
    if s['lock']:
        for y in range(56,64):
            for x in range(52):im.putpixel((x,y),not im.getpixel((x,y)))
    h=64//s['lanes']
    for i in range(s['lanes']):
        cy=i*h+h//2;d.rectangle((55,cy-3,58,cy+3),outline=1)
        e=s['enemies'][i]
        if e['active']:
            f,_=formula(expression(e['expression']));assert f.size==(e['width'],e['height'])
            # Formula is opaque and confined to its measured box.
            im.paste(f,(e['x'],i*h+(h-f.height)//2))
    if s['beam_ms']:
        end=s['beam_x'];target=s['enemies'][s['beam_lane']]
        if target['active']:end=min(end,target['x'])
        d.line((60,s['beam_lane']*h+h//2,end-1,s['beam_lane']*h+h//2),fill=1)
    if s['mode'] in [2,3]:
        d.rectangle((76,14,256,50),fill=0,outline=1)
        for y,t in [(18,'PAUSED' if s['mode']==2 else 'BASE LOST'),(30,'SPACE RESUME' if s['mode']==2 else 'ENTER RETRY'),(41,'ESC PRACTICE MENU')]:label(im,82,y,t)
    return im


def hunt_reference(s,h,cells):
    im=Image.new('1',(264,65));d=ImageDraw.Draw(im)
    label(im,1,1,'BrainWise');d.line((53,0,53,63),fill=1)
    heart=['0110110','1111111','1111111','1111111','0111110','0011100','0001000']
    for i in range(s['lives']):
        for y,row in enumerate(heart):
            for x,bit in enumerate(row):
                if bit=='1':im.putpixel((4+i*16+x,14+y),1)
    small_label(im,1,27,'Points:');label(im,1,35,str(s['score']))
    label(im,1,45,'Find:');label(im,3,55,str(h['target']))
    for i,cell in enumerate(cells):
        x=54+i%6*35;y=i//6*21
        d.rectangle((x,y,x+34,y+20),outline=1)
        if not h['eaten']>>i&1:
            f,_=formula(expression(cell['expression']))
            assert f.size==(cell['width'],cell['height'])
            im.paste(f,(x+(35-f.width)//2,y+(21-f.height)//2))
        if i==h['cursor']:
            for yy in range(y+1,y+20):
                for xx in range(x+1,x+34):im.putpixel((xx,yy),not im.getpixel((xx,yy)))
    if s['mode'] in [2,3]:
        d.rectangle((76,14,256,50),fill=0,outline=1)
        for y,t in [(18,'PAUSED' if s['mode']==2 else 'BASE LOST'),(30,'SPACE RESUME' if s['mode']==2 else 'ENTER RETRY'),(41,'ESC PRACTICE MENU')]:label(im,82,y,t)
    return im
