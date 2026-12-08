"""Deterministic acceptance of packaged HelloWorld and Terminal Medium images."""
import hashlib
import importlib.util
import json
import os
import tempfile
from pathlib import Path
import shutil
import struct
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
WORKSPACE=ROOT.parent
sys.path.insert(0,str(ROOT/'tests/mame/asneo'))
from neo_reader import lcd_frames
from screen_bitmap import compare
from PIL import Image
sys.path.insert(0,str(ROOT/'tools'))
from elf_reader import Image as ElfImage


def font(image, stage):
    spec=importlib.util.spec_from_file_location('minimal_fonts',ROOT/'tests/fonts/check_minimal_fonts.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    module.ROOT=stage;module.FONTS=stage/'fonts';module.OUT=stage/'accept-font'
    bdf=stage/'fonts/build/bdf/BetaWiseTerminal/glyphs.bdf';bdf.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(stage/'fonts/BetaWiseTerminalMedium.bdf',bdf)
    result=module.check(image)
    (stage/'font-acceptance.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def hello(image, font_image, stage):
    out=Path(tempfile.mkdtemp(prefix='neo-',dir=stage))
    fw=WORKSPACE/'Ghidra/Alphasmart Neo/SmartApplets'
    mame=WORKSPACE/'mame/mame'
    for sub in ['roms/asneo','nvram/asneo','cfg','snap']:(out/sub).mkdir(parents=True,exist_ok=True)
    system=(fw/'os3kneorom.os3kos').read_bytes()
    assert hashlib.sha256(system).hexdigest()=='32fe55bb50c1b58326bd303f14973b8402ddf8bf6662b210e4d5e9f931c7e6c0'
    flash=bytearray(b'\xff'*0x400000)
    small=(fw/'smallos3kneorom.os3kos').read_bytes();flash[:len(small)]=small
    source=0
    for pos in range(0x50,0x70,8):
        address,size=struct.unpack_from('>II',system,pos)
        if not address and not size:break
        size=(size+1023)&~1023;dest=address-0x400000
        assert 0<=dest<=len(flash)-size and source+size<=len(system)
        flash[dest:dest+size]=system[source:source+size];source+=size
    addresses={};offset=0x70000
    for path in [fw/'alphawordplus.os3kapp',font_image,image]:
        data=path.read_bytes();assert data[:4]==bytes.fromhex('c0ffeead') and int.from_bytes(data[4:8],'big')==len(data)
        assert offset+len(data)<=len(flash) and all(b==255 for b in flash[offset:offset+len(data)])
        addresses[path]=0x400000+offset;flash[offset:offset+len(data)]=data;offset+=len(data)
    (out/'nvram/asneo/flashnv').write_bytes(flash)
    for name in ['smallos3kneorom.os3kos','os3kneorom.os3kos']:shutil.copyfile(fw/name,out/'roms/asneo'/name)
    (out/'cfg/asneo.cfg').write_text('<mameconfig version="10"><system name="asneo"><input><port tag=":NOR_PROFILE" type="CONFIG" mask="1" defvalue="0" value="1" /></input></system></mameconfig>\n')
    # Reviewed Neo 3.15 system-font profile: fixed 6x16, twelve bytes per
    # glyph in two vertical bands. Pinned ROM descriptor follows its bitmap.
    profile_address=0x44af8e;rom_base=0x410000
    height,width,stride,padding,widths,offsets,glyph_address=struct.unpack_from(
        '>4BIII',system,profile_address-rom_base)
    assert (height,width,stride,padding,widths,offsets)==(16,6,12,0,0,0)
    assert glyph_address==0x44a38e and glyph_address+256*stride==profile_address
    glyphs=system[glyph_address-rom_base:profile_address-rom_base]
    assert len(glyphs)==256*12
    pixels=[0]*(264*64)
    text='hello, world';x=(264-len(text)*width)//2
    for index,char in enumerate(text):
        for y in range(height):
            for dx in range(width):
                pixels[y*264+x+index*width+dx]=(glyphs[ord(char)*stride+(y//8)*width+dx]>>(y%8))&1
    reference=Image.new('L',(264,64))
    reference.putdata([0 if ink else 255 for ink in pixels]);reference.save(out/'expected.png')
    profile=dict(address=profile_address,bitmap_address=glyph_address,height=height,width=width,
                 stride=stride,bitmap_sha256=hashlib.sha256(glyphs).hexdigest(),
                 firmware_sha256=hashlib.sha256(system).hexdigest())
    (out/'font-profile.json').write_text(json.dumps(profile,indent=2)+'\n')
    app=image.read_bytes()
    config=dict(lcd_module=str(ROOT/'tests/mame/asneo/NeoLCD.lua'),output=str(out),
                hello_flash=addresses[image],font_flash=addresses[font_image],font_size=font_image.stat().st_size,
                entry_offset=int.from_bytes(app[132:136],'big'),app_ram_size=int.from_bytes(app[8:12],'big'),
                expected_pixels=''.join(map(str,pixels)),font_profile_address=profile_address,
                display_offset=ElfImage(image.with_suffix('.elf')).values['g_Display']-0x80000000)
    lua='\n'.join(key+'='+json.dumps(value) for key,value in config.items())+'\n'+(HERE/'HelloAcceptance.lua').read_text()
    (out/'test.lua').write_text(lua)
    cmd=[str(mame),'asneo','-rompath',str(out/'roms'),'-nvram_directory',str(out/'nvram'),
         '-cfg_directory',str(out/'cfg'),'-snapshot_directory',str(out/'snap'),'-video','none','-sound','none',
         '-nothrottle','-frameskip','0','-noautoframeskip','-skip_gameinfo','-autoboot_delay','0','-autoboot_script',str(out/'test.lua'),'-seconds_to_run','65', '-noreadconfig']
    (out/'command.json').write_text(json.dumps(cmd,indent=2)+'\n')
    with (out/'mame.log').open('w')as log:
        result=subprocess.run(cmd,env=dict(os.environ,SDL_VIDEODRIVER='dummy'),stdout=log,stderr=subprocess.STDOUT,timeout=120, cwd=out.resolve())
    log=(out/'mame.log').read_text()
    if result.returncode or 'PASS HelloWorld real image' not in log or 'FAIL ' in log:
        raise AssertionError('HelloWorld Neo acceptance failed: '+str(out/'mame.log'))
    assertion=compare([out/'hello.lcd.json'],out/'expected.png',out/'pixels')
    # Exact font-profile glyph matching on all 44x4 cells, independently of
    # the expected bitmap. Reject unknown/ambiguous ASCII glyphs.
    patterns={}
    for code in range(32,127):
        pattern=tuple((glyphs[code*stride+(dy//8)*width+dx]>>(dy%8))&1
                      for dy in range(height) for dx in range(width))
        patterns.setdefault(pattern,[]).append(chr(code))
    decoded=[]
    for screen in lcd_frames(out/'hello.lcd.json'):
        rows=[]
        for cy in range(0,64,height):
            chars=[]
            for cx in range(0,264,width):
                pattern=tuple(screen[(cy+dy)*264+cx+dx] for dy in range(height) for dx in range(width))
                choices=patterns.get(pattern,[])
                assert len(choices)==1,('unknown/ambiguous ROM glyph',cx,cy,choices)
                chars.append(choices[0])
            rows.append(''.join(chars).rstrip())
        decoded.append('\n'.join(rows).strip('\n'))
    assert len(decoded)==3 and all(value==' '*16+text for value in decoded),decoded
    (out/'decoded.json').write_text(json.dumps(decoded,indent=2)+'\n')
    report=dict(passed=True,session=str(out),text=decoded[0],font_profile=profile,pixels=assertion,
                lcd_sha256=hashlib.sha256((out/'hello.lcd.json').read_bytes()).hexdigest(),
                geometry=json.loads((out/'geometry.json').read_text()),input_sha256={str(p):hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in [image,font_image,fw/'os3kneorom.os3kos',fw/'smallos3kneorom.os3kos',mame,HERE/'HelloAcceptance.lua']})
    (stage/'hello-acceptance.json').write_text(json.dumps(report,indent=2)+'\n')
    (out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    stage=Path(sys.argv[1]).resolve()
    image=stage/'fonts/build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.OS3KApp'
    print(font(image,stage))
    print(hello(stage/'applets/HelloWorld/build/HelloWorld.OS3KApp',image,stage))
