"""Independent exact word-game geometry using the reviewed original glyphs."""
from PIL import Image, ImageDraw
from reference import glyph,label,burst,wave_card,wave_rows


def pixels(w,g):
    if g['boss']==4:return wave_card(w['round'],w['group_name'],g['mode']==2)
    im=Image.new('1',(264,65));draw=ImageDraw.Draw(im)
    def text(x,y,s):
        for ch in s:
            im.paste(glyph(ch),(x,y));x+=6
    hunter=g['activity']==3
    if hunter:
        text(1,0,'Word Hunter')
        text(151,0,'HP');text(169,0,str(g['lives']))
        text(189,0,'Pts');text(213,0,str(g['score']))
        text(1,9,['Built-in','Thesaurus','Fallback'][w['source']])
        text(82,9,'Like:');text(118,9,w['pool'][0])
        for i in range(9):
            x=i%3*88;y=21+i//3*12
            if not w['eaten']>>i&1:text(x+4,y+2,w['pool'][w['cells'][i]])
            if i==w['cursor']:draw.rectangle((x,y,x+85,y+10),outline=1)
        text(1,57,'Not a synonym' if w['error'] else 'Arrows + Space: collect')
    else:
        draw.line((53,0,53,63),fill=1)
        label(im,1,1,'Defender');label(im,1,25,'Score');label(im,3,35,str(g['score']))
        heart=['0110110','1111111','1111111','1111111','0111110','0011100','0001000']
        for i in range(g['lives']):
            for y,row in enumerate(heart):
                for x,bit in enumerate(row):
                    if bit=='1':im.putpixel((4+i*16+x,14+y),1)
        label(im,1,45,'Wave');label(im,29,45,str(w['round']))
        label(im,1,55,['Built-in','Thes.','Fallback','Keys'][w['source']])
        if g['boss'] in (1,2):
            draw.rectangle((220,20,254,44),outline=1)
            draw.rectangle((225,25,231,30),outline=1);draw.rectangle((243,25,249,30),outline=1)
            draw.line((228,38,246,38),fill=1);im.putpixel((236,14),1)
            draw.rectangle((233,11,239,14),outline=1);label(im,84,1,'Core')
        def common(word):
            n=0
            for a,b in zip(word,w['input']):
                if a!=b:break
                n+=1
            return n
        best=max([common(w['pool'][e['word']]) for e in w['enemies'] if e['active']==1]+[0])
        for i,e in enumerate(w['enemies']):
            center=i*21+10
            if not g['boss']:draw.rectangle((55,center-3,58,center+3),outline=1)
            if not e['active']:continue
            word=w['pool'][e['word']];x=60+e['column']*6;scale=2 if g['boss'] in (1,2) else 1;y=28 if scale==2 else center-4*scale
            if scale==2:x=68+(140-len(word)*12)//2
            for j,ch in enumerate(word):im.paste(glyph(ch).resize((5*scale,7*scale)),(x+j*6*scale,y))
            prefix=common(word)
            if e['active']==2:
                burst(im,dict(active=2,explosion_ms=w['explosion_ms'][i]),x,y,len(word)*6*scale,8*scale)
            else:
                if prefix and prefix==best:
                    for yy in range(y,y+8*scale):
                        for xx in range(x,x+6*prefix*scale):im.putpixel((xx,yy),not im.getpixel((xx,yy)))
                if g['lock'] and w['error']>>i&1 and (360-g['lock'])//60%2==0:
                    draw.rectangle((x-1,y-1,x+len(word)*6*scale-1,y+8*scale),outline=1)
        if g['beam_ms']:
            y=g['beam_lane']*21+10;x=60+g['beam_x']*6
            if g['boss']:x=68+(140-len(w['pool'][w['enemies'][g['beam_lane']]['word']])*12)//2;y=32
            if x>60:draw.rectangle((60,y-1,x-1,y+1),fill=1)
        if g['boss']==1:
            draw.rectangle((60,61,205,63),outline=1)
            length=144*g['boss_ms']//(12000-2000*g['difficulty'])
            if length:draw.line((61,62,60+length,62),fill=1)
    if g['mode'] in [2,3]:
        if hunter:
            draw.rectangle((32,22,231,51),fill=0,outline=1)
            text(38,25,'Paused - Space resumes' if g['mode']==2 else 'Game over - Enter retries')
            text(38,39,'Esc: practice menu')
        else:
            draw.rectangle((76,14,256,50),fill=0,outline=1)
            label(im,82,18,'PAUSED' if g['mode']==2 else 'BASE LOST')
            label(im,82,30,'SPACE RESUME' if g['mode']==2 else 'ENTER RETRY')
            label(im,82,41,'ESC PRACTICE MENU')
    return im


def rows(w,g):
    if g['boss']==4:return wave_rows(w['round'],w['group_name'],g['mode']==2)
    result=[[' ']*40 for _ in range(4)]
    def put(y,x,s):
        for ch in str(s):
            if x>=39:break
            result[y][x]=ch;x+=1
    offset=9 if w['source']==2 else 6
    put(0,0,'Boss' if g['boss'] else ['Words','Thes','Fallback','Keys'][w['source']])
    put(0,offset,'HP:');put(0,offset+3,g['lives'])
    put(0,offset+5,'P:');put(0,offset+7,g['score'])
    if g['activity']==3:
        put(0,offset+11,'Like:');put(0,offset+16,w['pool'][0])
        for i in range(9):
            x=i%3*13;y=1+i//3
            if i==w['cursor']:result[y][x]='!' if w['error'] else '[';result[y][x+11]=']'
            if not w['eaten']>>i&1:put(y,x+1,w['pool'][w['cells'][i]])
    else:
        put(0,offset+11,'Wave:');put(0,offset+16,w['round'])
        def common(word):
            n=0
            for a,b in zip(word,w['input']):
                if a!=b:break
                n+=1
            return n
        best=max([common(w['pool'][e['word']]) for e in w['enemies'] if e['active']==1]+[0])
        for i,e in enumerate(w['enemies']):
            result[i+1][0]='>'
            if not e['active']:continue
            word=w['pool'][e['word']];prefix=common(word);x=2+e['column']
            if e['active']==2:
                phase=(320-w['explosion_ms'][i])//80
                if phase==0:put(i+1,x,word)
                else:put(i+1,x+len(word)//2,['','*','+','.'][phase])
                continue
            if prefix==best:word=word[:prefix].upper()+word[prefix:]
            put(i+1,x,word)
            if g['lock'] and w['error']>>i&1 and (360-g['lock'])//60%2==0:
                result[i+1][x-1]='['
                if x+len(word)<39:result[i+1][x+len(word)]=']'
        if g['beam_ms']:
            y=g['beam_lane']+1;x=2+g['beam_x']
            for j in range(1,x):result[y][j]='-'
    if g['mode'] in [2,3]:
        result[1:]=[[' ']*40 for _ in range(3)]
        put(1,0,'Paused - Space resumes' if g['mode']==2 else 'Game over - Enter retries')
        put(2,0,'Escape: practice menu')
    return '\n'.join(''.join(row) for row in result)
