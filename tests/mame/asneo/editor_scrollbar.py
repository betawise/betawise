"""Independent Neo 3.15 scrollbar geometry from editor/file state.

Uses reviewed ROM arrow assets, never screen captures. Small files use native
line-break counts; files >=6144 stored bytes use gap/form-adjusted byte progress.
"""
import struct


def draw_scrollbar(image, editor, raw, font_height, rom):
    flags=int.from_bytes(editor[10:14],'big')
    if not flags & 12:return
    left,top,width,height=struct.unpack_from('>4H',editor,14)
    edge=left+width-6
    black,white=(1,0)if image.mode=='1' else(0,255)
    def rect(x,y,w,h,ink):
        x0,y0=max(0,x),max(0,y)
        x1,y1=min(image.width,x+w),min(image.height,y+h)
        if x1>x0 and y1>y0:image.paste(ink,(x0,y0,x1,y1))
    rect(edge,top,6,height,white)
    if flags&8 or not flags&4:return
    gap_start,gap_end=struct.unpack_from('>II',editor,40)
    caret=int.from_bytes(editor[36:40],'big');view=int.from_bytes(editor[24:28],'big')
    if len(raw)<6144:
        def breaks(begin,end):
            n=0;i=begin
            while i<min(end,len(raw)):
                c=raw[i]
                if c in (0xb0,0xb1,0xb2,0xb3,0xb4,0xb7):i+=3;continue
                if c in (0xb8,0xb9,0xba,0xbb,0xbe,0xbf):
                    assert i+1<len(raw)and raw[i+1]>=4,'invalid framed token'
                    i+=raw[i+1];continue
                assert c not in(0xa8,0x9d),'scrollbar form statistics need a separate profile'
                n+=c in(13,0x81);i+=1
            return n
        total=breaks(0,len(raw));before=breaks(0,caret)
        if font_height*(total+1)<=height and breaks(0,view)==0:return
        assert total,'scrollbar line denominator'
        fraction=(height-13)*before//total
    else:
        form_start,form_end=struct.unpack_from('>II',editor,66)
        form_size=form_end-form_start
        position=caret-(gap_end-gap_start if caret>gap_start else 0)
        if form_start<caret:position-=form_size
        total=len(raw)-(gap_end-gap_start)-form_size
        assert total>0
        fraction=(height-13)*position//total
    thumb=top+5+fraction
    rect(edge+2,thumb-1,3,5,black)
    rect(edge+3,top,1,height,black)
    for address,y,reviewed in((0x44e350,top,b'\x04\x06\x07\x06\x04'),
                             (0x44e35e,top+height-3,b'\x01\x03\x07\x03\x01')):
        w,h,p=struct.unpack_from('>HHI',rom,address-0x410000)
        assert(w,h)==(5,3)
        bitmap=rom[p-0x410000:p-0x410000+5];assert bitmap==reviewed
        for dx,column in enumerate(bitmap):
            for dy in range(h):rect(edge+1+dx,y+dy,1,1,black if column>>dy&1 else white)
