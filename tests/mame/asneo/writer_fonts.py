"""Independent asset-backed font checks for BetaWriter's owned picker."""
import importlib.util
import struct
from PIL import Image, ImageChops

PROVIDERS = {f'{family.lower()}_{size.lower()}':(base+offset,family,size)
             for family,base in [('Book',0xaff8),('Mono',0xaffc),('Sans',0xaff4),('Serif',0xaff0)]
             for offset,size in enumerate(('Large','Medium','Small','Tiny'))}
VENDOR = dict(zip(('extra','very','large','medium','small'),(0xaf03,0xaf73,0xaf02,0xaf75,0xaf00)))

def editor_fonts(out, index, check, root, rom):
    name=check['document_font']
    if name in PROVIDERS:
        ident,family,size=PROVIDERS[name]
        original=(out/'artifacts'/f'applet-{ident:04x}.OS3KApp').read_bytes()
        spec=importlib.util.spec_from_file_location('writer_fonts_generator',root/'fonts/fontgen.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        bdfs=[module.load(out/'font-bdfs'/f'BetaWise{family}-{size}-{face}.bdf','iso8859-1',0x3f)
              for face in ('Regular','Bold','Italic','BoldItalic')]
    else:
        original=((out/'artifacts'/f'applet-{VENDOR[name[7:]]:04x}.OS3KApp').read_bytes() if name.startswith('vendor_') else (out/'artifacts'/'applet-a1f0.OS3KApp').read_bytes() if name=='terminal' else rom)
        bdfs=None
    result=[]
    for face in range(4):
        prefix=f'font-{face}-{index:02d}'
        h,w,stride,pad,wp,op,bp=struct.unpack('>4BIII',(out/(prefix+'.bin')).read_bytes())
        assert h==check['font_height'],(check['name'],'face height',face,h)
        widths=list((out/(prefix+'-widths.bin')).read_bytes()) if wp else [w]*256
        offsets=struct.unpack('>256H',(out/(prefix+'-offsets.bin')).read_bytes()) if op else [c*stride for c in range(256)]
        pixels=(out/(prefix+'-pixels.bin')).read_bytes()
        assert pixels in original,(check['name'],'font pixels from wrong provider',face)
        if wp:assert bytes(widths) in original,'font widths are not asset-backed'
        if op:assert (out/(prefix+'-offsets.bin')).read_bytes() in original,'font offsets are not asset-backed'
        tiles=[]
        for c in range(256):
            width=widths[c];tile=Image.new('L',(width,h),255)
            for y in range(h):
                for x in range(width):
                    if pixels[offsets[c]+y//8*width+x]>>(y%8)&1:tile.putpixel((x,y),0)
            tiles.append(tile)
        if bdfs:
            for c in set(check['text'].replace('\r','')):
                expected=ImageChops.invert(bdfs[face][ord(c)].convert('L'))
                assert tiles[ord(c)].size==expected.size and ImageChops.difference(tiles[ord(c)],expected).getbbox() is None,(check['name'],'wrong face',face,c)
        result.append(tiles)
    return result
