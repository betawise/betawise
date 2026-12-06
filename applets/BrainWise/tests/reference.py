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
    body=re.search(r'\b'+name+r'\[.*?=\s*\{(.*?)\};',source,re.S)[1]
    return [list(map(int,re.findall(r'\d+',r))) for r in re.findall(r'\{([^}]+)\}',body)]
DIGITS,LETTERS,TINY,LOWER,MINI=map(table,['digit_glyphs','uppercase_glyphs','small_digit_glyphs','lowercase_glyphs','small_label_glyphs'])
TOPICS=['Addition','Subtraction','Multiplication','Division','Fractions','Powers','Mixed']
EXTRA_SYMBOLS={'"': [10, 10, 10, 0, 0, 0, 0], '$': [4, 15, 20, 14, 5, 30, 4], '%': [17, 18, 4, 8, 19, 17, 0], '&': [12, 18, 20, 8, 21, 18, 13], "'": [4, 4, 8, 0, 0, 0, 0], ',': [0, 0, 0, 0, 4, 4, 8], ';': [0, 4, 4, 0, 4, 4, 8], '<': [0, 2, 4, 8, 4, 2, 0], '?': [14, 17, 1, 2, 4, 0, 4], '@': [14, 17, 23, 21, 23, 16, 14], '[': [14, 8, 8, 8, 8, 8, 14], '\\': [16, 16, 8, 4, 4, 2, 1], ']': [14, 2, 2, 2, 2, 2, 14], '^': [4, 10, 17, 0, 0, 0, 0], '`': [8, 4, 2, 0, 0, 0, 0], '{': [2, 4, 4, 8, 4, 4, 2], '|': [4, 4, 4, 4, 4, 4, 4], '}': [8, 4, 4, 2, 4, 4, 8], '~': [0, 0, 8, 21, 2, 0, 0]}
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
        rows=patterns.get(ch,EXTRA_SYMBOLS.get(ch,[0]*h))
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
    def symbol(x,y,ch,scale=1,small=False):
        g=glyph(ch,small)
        if scale!=1:g=g.resize((g.width*scale,g.height*scale),Image.Resampling.NEAREST)
        im.paste(g,(x,y))
    topic=s['topic']
    if rom:
        h,w,stride,flags,widths,offsets,bitmap=struct.unpack_from('>4BIII',rom,0x44af8e-base)
        assert (h,w,stride,widths,offsets)==(16,6,12,0,0)
        for i,ch in enumerate('BrainWise'):
            for yy in range(16):
                for xx in range(6):
                    if rom[bitmap-base+ord(ch)*12+yy//8*6+xx]>>(yy%8)&1:im.putpixel((4+i*6+xx,yy),1)
        # Restore the small font descriptor for row labels.
        h,mw,stride,_,widths,offsets,bitmap=struct.unpack_from('>4BIII',rom,0x44d592-base)
    else:
        for i,ch in enumerate('BrainWise'):im.paste(glyph(ch).resize((10,14),Image.Resampling.NEAREST),(4+i*12,1))
    invert(0,0,264,16)
    for row in range(3):
        y=18+15*row
        word=s['activity']>=2
        text(5,y+2,62,['Game','Words' if word else 'Practice','Level'][row])
        values=[['Math Defender','Number Hunter','Word Defense','Word Hunter'][s['activity']],['Built-in','Thesaurus','Home row','Letters','Numbers','Symbols','Mixed keys'][topic] if word else TOPICS[topic],['Starter','Standard','Challenge'][s['difficulty']]]
        n=[s['activity'],topic,s['difficulty']][row];count=[4,2 if s['activity']==3 else 7,3][row]
        text(73,y+2,166,values[row])
        if n:arrow(64,y+3,False)
        if n+1<count:arrow(181,y+3,True)
        if row==1 and not word:
            x=168
            if topic==4:
                symbol(x+3,y,'1',small=True);d.line((x,y+6,x+8,y+6),fill=1);symbol(x+3,y+8,'2',small=True)
            elif topic==5:symbol(x,y+5,'2');symbol(x+6,y,'3',small=True)
            elif topic==3:
                im.putpixel((x+3,y+2),1);d.line((x+1,y+6,x+5,y+6),fill=1);im.putpixel((x+3,y+10),1)
            elif topic==6:symbol(x,y+3,'+',small=True);symbol(x+5,y+3,'*',small=True)
            else:symbol(x+2,y+3,'+-*'[topic])
        if row==s['menu_row']:invert(1,y,188,14)
    d.line((193,18,193,62),fill=1)
    if s['activity']>=2:
        text(202,23,263,'Synonyms' if s['activity']==3 else 'Typing')
        text(202,39,263,'Find mates' if s['activity']==3 else 'Type keys' if topic>=2 else 'Type words')
        return im
    text(202,23,260,'Practice')
    if topic<3:symbol(221,38,'+-*'[topic],2)
    elif topic==3:
        d.rectangle((219,42,232,43),fill=1);d.rectangle((225,35,226,36),fill=1);d.rectangle((225,49,226,50),fill=1)
    elif topic==4:
        symbol(224,34,'1');d.line((219,43,233,43),fill=1);symbol(224,46,'2')
    elif topic==5:symbol(217,40,'2',2);symbol(229,34,'3')
    else:symbol(210,38,'+',2);symbol(226,38,'*',2)
    return im

def burst(im,e,x,y,w,h):
    if e['active']!=2:return
    phase=(320-e['explosion_ms'])//80
    for yy in range(h):
        for xx in range(w):
            ax=abs(2*xx+1-w);ay=abs(2*yy+1-h)
            on=(phase==0 or phase==1 and ax+ay<=max(w,h)//2 or
                phase==2 and (ax<=1 or ay<=1 or abs(ax-ay)<=1) or
                phase==3 and (xx*3+yy*5)%8==0)
            if on:im.putpixel((x+xx,y+yy),not im.getpixel((x+xx,y+yy)))

def wave_card(wave,group,paused=False):
    im=Image.new('1',(264,65))
    label(im,12,3,'Paused' if paused else 'Wave complete')
    label(im,12,18,'Next wave');label(im,76,18,str(wave))
    for i,ch in enumerate(('Group: '+group)[:80]):im.paste(glyph(ch),(6+(i%40)*6,32+(i//40)*10))
    label(im,12,55,'Space: resume' if paused else 'Enter: start')
    return im

def wave_rows(wave,group,paused=False):
    group='Group: '+group
    lines=['Paused' if paused else 'Wave complete','Next wave '+str(wave),group[:39],group[39:] if len(group)>39 else 'Space: resume' if paused else 'Enter: start']
    return '\n'.join(line[:39].ljust(40) for line in lines)

def reference(s,rom=None):
    if s['mode']==0:return practice_menu(s,rom)
    if s['boss']==4:return wave_card(s['round'],TOPICS[s['topic']],s['mode']==2)
    im=Image.new('1',(264,65));d=ImageDraw.Draw(im)
    d.line((53,0,53,63),fill=1)
    for x,y,t in [(1,1,'Defender'),(3,35,str(s['score'])),(3,55,'WAIT' if s['lock'] else s['input'] or '_')]:label(im,x,y,t)
    label(im,1,25,'Score');label(im,1,45,'Answer')
    heart=['0110110','1111111','1111111','1111111','0111110','0011100','0001000']
    for i in range(s['lives']):
        for y,row in enumerate(heart):
            for x,bit in enumerate(row):
                if bit=='1':im.putpixel((4+i*16+x,14+y),1)
    d.rectangle((0,53,51,63),outline=1)
    if s['lock']:
        for y in range(56,64):
            for x in range(52):im.putpixel((x,y),not im.getpixel((x,y)))
    if s['boss']:
        d.rectangle((220,20,254,44),outline=1);d.rectangle((225,25,231,30),outline=1);d.rectangle((243,25,249,30),outline=1)
        d.line((228,38,246,38),fill=1);im.putpixel((236,14),1);d.rectangle((233,11,239,14),outline=1)
        if s['boss']==1:
            for i,e in enumerate(s['enemies'][:2]):
                top=i*32;d.line((186,top+16,219,top+16),fill=1)
                if e['active']:
                    d.rectangle((96,top+1,185,top+29),outline=1)
                    f,_=formula(expression(e['expression']))
                    x=96+(90-f.width)//2;y=top+1+(29-f.height)//2
                    im.paste(f,(x,y))
                    burst(im,e,x,y,f.width,f.height)
        else:
            e=s['enemies'][0]
            if e['active']:
                f,_=formula(expression(e['expression']));burst(f,e,0,0,f.width,f.height)
                w,h=f.size;f=f.resize((w*2,h*2),Image.Resampling.NEAREST)
                im.paste(f,(68+(140-w*2)//2,12+(48-h*2)//2))
            label(im,84,1,'Bonus' if s['boss']==3 else 'Core')
            if s['boss']==3:label(im,116,1,str(100*(s['difficulty']+1)*(min(s['wave'],8)+1)))
        if s['boss']!=3:
            d.rectangle((60,61,205,63),outline=1)
            width=144*s['boss_ms']//20000
            if width:d.line((61,62,60+width,62),fill=1)
        if s['beam_ms']:
            y=s['beam_lane']*(64//s['lanes'])+32//s['lanes']
            d.rectangle((60,y-1,s['beam_x']-1,y+1),fill=1)
    else:
        h=64//s['lanes']
        for i in range(s['lanes']):
            cy=i*h+h//2;d.rectangle((55,cy-3,58,cy+3),outline=1)
            e=s['enemies'][i]
            if e['active']:
                f,_=formula(expression(e['expression']));assert f.size==(e['width'],e['height'])
                # Formula is opaque and confined to its measured box.
                top=i*h+(h-f.height)//2
                im.paste(f,(e['x'],top))
                if e['active']==2:
                    phase=(320-e['explosion_ms'])//80
                    for yy in range(f.height):
                        for xx in range(f.width):
                            ax=abs(2*xx+1-f.width);ay=abs(2*yy+1-f.height)
                            on=(phase==0 or phase==1 and ax+ay<=max(f.width,f.height)//2 or
                                phase==2 and (ax<=1 or ay<=1 or abs(ax-ay)<=1) or
                                phase==3 and (xx*3+yy*5)%8==0)
                            if on:im.putpixel((e['x']+xx,top+yy),not im.getpixel((e['x']+xx,top+yy)))
        if s['beam_ms']:
            end=s['beam_x'];target=s['enemies'][s['beam_lane']]
            if target['active']:end=min(end,target['x'])
            d.rectangle((60,s['beam_lane']*h+h//2-1,end-1,s['beam_lane']*h+h//2+1),fill=1)
    if s['mode'] in [2,3]:
        d.rectangle((76,14,256,50),fill=0,outline=1)
        for y,t in [(18,'PAUSED' if s['mode']==2 else 'BASE LOST'),(30,'SPACE RESUME' if s['mode']==2 else 'ENTER RETRY'),(41,'ESC PRACTICE MENU')]:label(im,82,y,t)
    return im


def hunt_reference(s,h,cells):
    im=Image.new('1',(264,65));d=ImageDraw.Draw(im)
    label(im,1,1,'Hunter');d.line((53,0,53,63),fill=1)
    heart=['0110110','1111111','1111111','1111111','0111110','0011100','0001000']
    for i in range(s['lives']):
        for y,row in enumerate(heart):
            for x,bit in enumerate(row):
                if bit=='1':im.putpixel((4+i*16+x,14+y),1)
    label(im,1,25,'Score');label(im,3,35,str(s['score']))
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
    def player(cx,cy,facing,opened,outline=False):
        for dy in range(-4,5):
            for dx in range(-4,5):
                radius=dx*dx+dy*dy
                forward=[dx,dy,-dx,-dy][facing];side=dx if facing%2 else dy
                mouth=opened and forward>=0 and abs(side)<=forward
                eye=(dx==-2 and dy==(1 if facing==1 else -1)) if facing%2 else (dy==-2 and dx==(1 if facing==0 else -1))
                if radius<=18 and (not outline or radius>=10) and not mouth and not eye:
                    x,y=cx+dx,cy+dy
                    if 0<=x<264 and 0<=y<64:im.putpixel((x,y),not im.getpixel((x,y)))
    face=h.get('facing',0);chomp=h.get('chomp_ms',0);hop=h.get('hop_ms',0)
    if hop:
        origin=h['origin'];ox=54+origin%6*35+17;oy=origin//6*21+10
        nx=54+h['cursor']%6*35+17;ny=h['cursor']//6*21+10
        # C signed division truncates towards zero for left/up hops.
        player(ox+int((nx-ox)*(100-hop)/100),oy+int((ny-oy)*(100-hop)/100),face,1)
    if chomp:
        pos=h['chomp_cell'];player(54+pos%6*35+17,pos//6*21+10,face,((240-chomp)//60)%2,h['feedback']==2)
    if s['mode'] in [2,3]:
        d.rectangle((76,14,256,50),fill=0,outline=1)
        for y,t in [(18,'PAUSED' if s['mode']==2 else 'BASE LOST'),(30,'SPACE RESUME' if s['mode']==2 else 'ENTER RETRY'),(41,'ESC PRACTICE MENU')]:label(im,82,y,t)
    return im
