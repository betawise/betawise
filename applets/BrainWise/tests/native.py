#!/usr/bin/env python3
"""Packaged Neo acceptance with native keys, exact LCD RAM and independent pixels.

Generated records live in a temporary directory and are deleted by default.
Use --output DIR to retain a diagnostic run, or --prepare-only for manual play.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
from reference import reference

APP=Path(__file__).resolve().parents[1]
ROOT=APP.parents[2]
HERE=ROOT/'betawise/tests/mame/asneo'
sys.path.insert(0,str(HERE))
from check import prepare_session
from screen_bitmap import compare
FIELDS=['random','score','hits','misses','elapsed','motion','spawn','lock','enemies','input','mode','topic','difficulty','menu_row','lives','lanes','input_length','beam_lane','beam_x','beam_ms','activity','wave','wave_hits','boss','boss_ms','round']
EFIELDS=['expression','answer','x','width','height','active','explosion_ms']

def run(out,prepare=False,screenshots=None,sprites='dialog',benchmark=False,repeats=25,vendors=False,number_hunt=False,play=False,word_games=False,thesaurus=False):
    built=out/'benchmark-build' if benchmark else APP/('build' if sprites=='dialog' else 'build/'+sprites)
    command=['make','-C',str(APP),'SPRITES='+sprites,'BUILD_DIR='+str(built)]
    if benchmark:command.append('BENCHMARK=1')
    subprocess.run(command,check=True,stdout=subprocess.DEVNULL)
    cross=ROOT/'betawise/toolchain/build/install/bin/m68k-elf-'
    # Ask the actual target compiler for structure layout, never assume host ABI.
    source=out/'layout.c'
    names=FIELDS+['enemy_'+k for k in EFIELDS]+['size','enemy_size','bitmap_offset']
    values=[f'offsetof(BWGame,{k})' for k in FIELDS]+[f'offsetof(BWEnemy,{k})' for k in EFIELDS]+['sizeof(BWGame)','sizeof(BWEnemy)', 'offsetof(BWEnemy,bitmap)' if sprites in ['dialog','cached'] else '0']
    names += ['hunt_'+k for k in ['cells','seed','eaten','target','cursor','round','hop_ms','chomp_ms','origin','facing','chomp_cell','feedback']]+['hunt_size','cell_size']
    values += ['offsetof(BWHunt,'+k+')' for k in ['cells','seed','eaten','target','cursor','round','hop_ms','chomp_ms','origin','facing','chomp_cell','feedback']]+['sizeof(BWHunt)','sizeof(BWHuntCell)']
    import word_native
    names+=word_native.NAMES;values+=word_native.VALUES
    source.write_text('#include <stddef.h>\n#include "MathDefense.h"\n#include "NumberHunt.h"\n#include "WordGames.h"\nconst unsigned short offsets[]={'+','.join(values)+'};\n')
    subprocess.run([str(cross)+'gcc','-I'+str(APP),'-DBW_CACHE_BITMAPS='+str(int(sprites=='cached')),'-DBW_DIALOG_CACHE='+str(int(sprites=='dialog')),'-c',str(source),'-o',str(out/'layout.o')],check=True)
    subprocess.run([str(cross)+'objcopy','-O','binary','-j','.rodata',str(out/'layout.o'),str(out/'layout.bin')],check=True)
    layout=dict(zip(names,struct.unpack('>'+str(len(names))+'H',(out/'layout.bin').read_bytes())))
    symbols={p[2]:int(p[0],16)&0x7fffffff for line in subprocess.check_output([str(cross)+'nm',str(built/'BrainWise.elf')],text=True).splitlines() if len(p:=line.split())==3}
    firmware=ROOT/'Ghidra/Alphasmart Neo/SmartApplets';mame=ROOT/'mame/mame'
    images=[firmware/'alphawordplus.os3kapp',built/'BrainWise.OS3KApp']
    if vendors:images.append(firmware/'mathfactsoffline.os3kapp')
    if thesaurus:images.append(firmware/'thesaurus_small_usa.os3kapp')
    prepare_session(out,firmware,'extra',mame,images)
    if prepare:
        import shlex
        command=[str(mame),'asneo','-rompath',str(out/'roms'),'-cfg_directory',str(out/'cfg'),'-nvram_directory',str(out/'nvram'),'-window','-resolution','1056x260','-intscalex','4','-intscaley','4','-nounevenstretch','-nofilter','-skip_gameinfo', '-noreadconfig']
        print('Disposable manual session:',out);print(shlex.join(command))
        if play:subprocess.run(command,check=True, cwd=out.resolve())
        return
    checks=[
      dict(name='practice menu',keys=[],expect=dict(mode=0,topic=0,difficulty=0,menu_row=1,activity=0)),
      dict(name='number keys do not change topic',keys=['6'],expect=dict(mode=0,topic=0,menu_row=1)),
      dict(name='game selector',keys=['Up'],expect=dict(mode=0,activity=0,menu_row=0)),
      dict(name='single activity selector bounds',keys=['Left','Right','Left','Down'],expect=dict(mode=0,activity=0,menu_row=1)),
      dict(name='choose nested powers',keys=['Right']*5+['Down','Right','Right','Up'],expect=dict(mode=0,topic=5,difficulty=2,menu_row=1)),
      dict(name='level selector',keys=['Down'],expect=dict(mode=0,topic=5,difficulty=2,menu_row=2)),
      dict(name='cycle fields back to practice',keys=['Up'],expect=dict(mode=0,topic=5,menu_row=1)),
      dict(name='start powers',keys=['Enter'],seed=1,expect=dict(mode=1,lives=3,hits=0,lanes=3)),
      dict(name='native digits auto-zap',answer=True,expect=dict(mode=1,hits=1,score=30)),
      dict(name='wrong digit locks firing',keys=['0'],expect=dict(mode=1,misses=1)),
      dict(name='cooldown expires',keys=[],expect=dict(mode=1,lock=0)),
      dict(name='pause',keys=['Space'],expect=dict(mode=2)),
      dict(name='menu retains selection',keys=['Escape'],expect=dict(mode=0,topic=5,difficulty=2)),
      dict(name='choose fractions',keys=['Left'],expect=dict(mode=0,topic=4)),
      dict(name='start fractions',keys=['Enter'],seed=2,expect=dict(mode=1,hits=0,lives=3,lanes=3)),
      dict(name='fraction auto-zap',answer=True,expect=dict(mode=1,hits=1,score=30)),
      dict(name='pause fractions',keys=['Space'],expect=dict(mode=2)),
      dict(name='resume fractions',keys=['Space'],expect=dict(mode=1)),
      dict(name='vendor AlphaWord active',keys=['Applets','Home','Enter'],expect=dict(mode=2,topic=4,hits=1),vendor_alpha=True),
      dict(name='focus loss keeps paused game',keys=['Applets','Home','Down','Enter'],expect=dict(mode=2,topic=4,hits=1)),
      dict(name='choose addition',keys=['Escape']+['Left']*4,expect=dict(mode=0,topic=0)),
      dict(name='level row',keys=['Down','Up'],expect=dict(mode=0,topic=0,menu_row=1)),
      dict(name='four simultaneous addition problems',keys=['Enter'],seed=3,min_active=4,expect=dict(mode=1,hits=0,lives=3,lanes=4)),
    ]
    if not vendors:checks=[c for c in checks if not c.get('vendor_alpha')]
    if vendors:
        checks += [dict(name='pause before vendor',keys=['Space'],expect=dict(mode=2,hits=0))]
        for visit in range(2):
            checks += [
                dict(name=f'vendor MathFacts visit {visit+1}',keys=['Applets','Home','Down','Down','Enter'],expect=dict(mode=2),vendor=True),
                dict(name=f'return from MathFacts {visit+1}',keys=['Applets','Home','Down','Enter'],expect=dict(mode=2,lives=3,hits=0,topic=0),pool_empty=True),
                dict(name=f'resume after MathFacts {visit+1}',keys=['Space'],expect=dict(mode=1,hits=0)),
                dict(name=f'pause after MathFacts {visit+1}',keys=['Space'],expect=dict(mode=2,hits=0)),
            ]
    if not benchmark:checks.append(dict(name='refresh rebuilds overwritten cache',keys=[],refresh=True,expect=dict(mode=2 if vendors else 1)))
    if benchmark:
        checks=[dict(name=f'{["arithmetic","fractions","powers"][case//2]} step {case%2+1}',benchcase=case,keys=[],expect=dict(mode=1,lives=3,hits=0,score=0,lanes=3 if case//2 else 4)) for case in range(6)]
    if screenshots:
        # Let actual gameplay populate both lanes; no synthetic board fixtures.
        for c in checks:
            if c['name'] in ['start powers','start fractions']:
                c['min_active']=3
    (out/'checks.json').write_text(json.dumps(checks))
    if number_hunt:
        checks += [
            dict(name='pause defense for hunt',keys=['Space'],expect=dict(mode=2)),
            dict(name='select Number Hunt',keys=['Escape','Up','Right','Down']+['Right']*5,expect=dict(mode=0,activity=1,topic=5)),
            dict(name='start Number Hunt',keys=['Enter'],seed=41,expect=dict(mode=1,activity=1,lives=3,hits=0)),
            dict(name='hunt correct collection',hunt_pick=True,expect=dict(mode=1,hits=1,score=30)),
            dict(name='hunt wrong collection',hunt_wrong=True,expect=dict(mode=1,misses=1,lives=2)),
            dict(name='pause hunt',keys=['Escape'],expect=dict(mode=2)),
            dict(name='hunt focus rebuild',keys=['Applets','Home','Enter','Applets','Home','Down','Enter'],expect=dict(mode=2,activity=1,hits=1,lives=2)),
            dict(name='hunt refresh rebuild',keys=[],refresh=True,expect=dict(mode=2,activity=1,hits=1,lives=2)),
            dict(name='resume hunt',keys=['Space'],expect=dict(mode=1,activity=1)),
            dict(name='choose mixed hunt',keys=['Escape','Escape','Right'],expect=dict(mode=0,activity=1,topic=6)),
            dict(name='start mixed hunt',keys=['Enter'],seed=65,expect=dict(mode=1,activity=1,lives=3,hits=0)),
            dict(name='mixed hunt collection',hunt_pick=True,expect=dict(mode=1,hits=1,score=30)),
            dict(name='pause mixed hunt',keys=['Escape'],expect=dict(mode=2)),
            dict(name='mixed hunt refresh',keys=[],refresh=True,expect=dict(mode=2,activity=1,hits=1)),
        ]
    if number_hunt:
        checks += [dict(name='boss practice menu',keys=['Escape','Up','Left','Down']+['Left']*6,expect=dict(mode=0,activity=0,topic=0)),
                   dict(name='boss wave start',keys=['Enter'],seed=101,expect=dict(mode=1,boss=0,wave=0,hits=0,score=0))]
        checks += [dict(name=f'wave fact {i}',answer=True,expect=dict(mode=1,boss=0,wave=0,hits=i,score=30*i)) for i in range(1,10)]
        checks += [
            dict(name='boss shields arrive',answer=True,expect=dict(mode=1,boss=1,wave=0,hits=10,score=300,lanes=2)),
            dict(name='shield refresh recovery',keys=[],refresh=True,expect=dict(mode=1,boss=1,hits=10)),
            dict(name='first shield breaks',answer=True,lane=0,expect=dict(mode=1,boss=1,hits=11,score=330)),
            dict(name='boss core revealed',answer=True,lane=1,expect=dict(mode=1,boss=2,hits=12,score=360,lanes=1)),
            dict(name='pause boss core',keys=['Space'],expect=dict(mode=2,boss=2,hits=12)),
            dict(name='boss focus recovery',keys=['Applets','Home','Enter','Applets','Home','Down','Enter'],expect=dict(mode=2,boss=2,hits=12)),
            dict(name='boss core refresh',keys=[],refresh=True,expect=dict(mode=2,boss=2,hits=12)),
            dict(name='resume boss core',keys=['Space'],expect=dict(mode=1,boss=2,hits=12)),
            dict(name='boss bonus',answer=True,expect=dict(mode=1,boss=3,wave=0,hits=13,score=690)),
            dict(name='math wave complete card',keys=[],expect=dict(mode=1,boss=4,wave=1,round=2,hits=13,score=690)),
            dict(name='faster second wave',keys=[],expect=dict(mode=1,boss=0,wave=1,wave_hits=0,hits=13,score=690)),
        ]
    if word_games:checks=word_native.checks(thesaurus)
    def lua(v):
        if isinstance(v,str):return json.dumps(v)
        if isinstance(v,bool):return str(v).lower()
        if isinstance(v,list):return '{'+','.join(map(lua,v))+'}'
        if isinstance(v,dict):return '{'+','.join('['+lua(k)+']='+lua(x) for k,x in v.items())+'}'
        return str(v)
    widths={k:4 if k in FIELDS[:8] else 2 if k in ['beam_x','beam_ms','boss_ms','round'] else 1 for k in FIELDS}
    prelude='\n'.join(k+'='+lua(v) for k,v in dict(output=str(out),lcd_module=str(HERE/'NeoLCD.lua'),layout=layout,widths=widths,symbols=symbols,checks=checks,repeats=repeats,dialog_cache=sprites=='dialog').items())+'\n'
    (out/'run.lua').write_text(prelude+(APP/'tests/BrainHarness.lua').read_text())
    command=[str(mame),'asneo','-rompath',str(out/'roms'),'-cfg_directory',str(out/'cfg'),'-nvram_directory',str(out/'nvram'),'-video','none','-sound','none','-nothrottle','-seconds_to_run','600','-autoboot_delay','0','-autoboot_script',str(out/'run.lua'), '-noreadconfig']
    with (out/'mame.log').open('w') as f:subprocess.run(command,cwd=out,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},stdout=f,stderr=subprocess.STDOUT,check=True,timeout=600)
    log=(out/'mame.log').read_text();assert 'PASS BrainWise native checkpoints=' in log and 'FAIL' not in log,log[-5000:]
    def decode(raw):
        def get(k):return int.from_bytes(raw[layout[k]:layout[k]+widths[k]],'big')
        s={k:get(k) for k in widths if k not in ['enemies','input']}
        s['input']=raw[layout['input']:layout['input']+5].split(b'\0')[0].decode()
        s['enemies']=[]
        for i in range(4):
            p=layout['enemies']+i*layout['enemy_size'];e={}
            for k in EFIELDS:
                a=p+layout['enemy_'+k];w=48 if k=='expression' else 5 if k=='answer' else 1 if k=='active' else 2
                b=raw[a:a+w];e[k]=b.split(b'\0')[0].decode() if k in ['expression','answer'] else int.from_bytes(b,'big')
            s['enemies'].append(e)
        return s
    for i,c in enumerate(checks,1):
        s=decode((out/f'state-{i:02}.bin').read_bytes())
        assert all(s[k]==v for k,v in c['expect'].items()),(c,s)
        if benchmark:
            from reference import formula,expression
            fixtures=[['7*8','12+9','99-37','8*9'],['8/10*20','3/4*8','1/3*9'],['2^(3^2)','(2^3)^2','3^4']][c['benchcase']//2]
            answers=[['56','21','62','72'],['16','6','3'],['512','64','81']][c['benchcase']//2]
            for e,text,answer in zip(s['enemies'],fixtures,answers):
                size=formula(expression(text))[0].size
                assert (e['expression'],e['answer'],e['width'],e['height'],e['x'],e['active'])==(text,answer,*size,263-size[0]-repeats*(c['benchcase']%2+1),1)
            assert s['beam_ms']==0 and s['input']==''
        capture=json.loads((out/f'screen-{i:02}.lcd.json').read_text())
        for sample in capture['samples']:
            for controller in sample['controllers']:
                assert controller['m_start_line']==0 and controller['m_display_on']==1 and controller['m_all_points']==0 and controller['m_reset']==0
        if c.get('vendor') or c.get('vendor_alpha'):
            # Original vendor pixels are compared against the independent
            # non-borrowing cached-build session by switching.py.
            print('PASS native vendor lifecycle:',c['name']);continue
        if s['activity']>=2 and s['mode']!=0:
            from word_reference import pixels
            w=word_native.decode((out/f'words-{i:02}.bin').read_bytes(),layout)
            word_native.vocabulary(w,s['activity']==3)
            if c.get('word_beam'):
                enemy=w['enemies'][s['beam_lane']]
                assert s['beam_ms']>0 and enemy['active']==2 and enemy['column']==s['beam_x']
            assert all(w[k]==v for k,v in c.get('word_expect',{}).items()),(c,w)
            ref=pixels(w,s)
        elif s['activity']==1 and s['mode']!=0:
            from reference import hunt_reference
            data=(out/f'hunt-{i:02}.bin').read_bytes()
            h={k:int.from_bytes(data[layout['hunt_'+k]:layout['hunt_'+k]+(4 if k in ['cells','seed','eaten'] else 2 if k in ['target','hop_ms','chomp_ms'] else 1)],'big') for k in ['cells','seed','eaten','target','cursor','round','hop_ms','chomp_ms','origin','facing','chomp_cell','feedback']}
            data=(out/f'cells-{i:02}.bin').read_bytes();cells=[]
            for j in range(18):
                cell=data[j*28:(j+1)*28];cells.append(dict(expression=cell[:24].split(b'\0')[0].decode(),answer=int.from_bytes(cell[24:26],'big'),width=cell[26],height=cell[27]))
            assert h['cells']==0x3f10 and h['cursor']<18
            if s['topic']==6:
                matches=[c for c in cells if c['answer']==h['target']]
                assert any('^-' in c['expression'] for c in matches)
                assert any('/' in c['expression'] for c in matches)
            ref=hunt_reference(s,h,cells)
        elif sprites=='dialog' and s['activity']==0 and s['mode']!=0:
            from reference import formula,expression
            cache=(out/f'cache-{i:02}.bin').read_bytes()
            raw=(out/f'state-{i:02}.bin').read_bytes()
            for lane,e in enumerate(s['enemies']):
                off=layout['enemies']+lane*layout['enemy_size']+layout['bitmap_offset']
                assert int.from_bytes(raw[off:off+4],'big')==0x3f10+lane*144
                if e['active'] and s['boss'] in (0,1):
                    expected=formula(expression(e['expression']))[0]
                    bits=cache[lane*144:(lane+1)*144]
                    assert all(bool(bits[y//8*e['width']+x]>>(y%8)&1)==bool(expected.getpixel((x,y))) for y in range(e['height']) for x in range(e['width']))
            if s['boss'] in (2,3) and s['enemies'][0]['active']:
                from reference import burst
                e=s['enemies'][0];expected=formula(expression(e['expression']))[0]
                burst(expected,e,0,0,expected.width,expected.height)
                expected=expected.resize((expected.width*2,expected.height*2),0)
                assert all(bool(cache[y//8*expected.width+x]>>(y%8)&1)==bool(expected.getpixel((x,y))) for y in range(expected.height) for x in range(expected.width)), 'expanded borrowed boss cache'
        if not(s['activity']>=1 and s['mode']!=0):ref=reference(s,rom=(firmware/'os3kneorom.os3kos').read_bytes())
        path=out/f'ref-{i:02}.png';ref.convert('L').point(lambda v:0 if v else 255).save(path)
        compare([out/f'screen-{i:02}.lcd.json'],path,out/f'compare-{i:02}',screen_size=(264,65))
        shot={'practice menu':'menu','game selector':'menu-game','choose nested powers':'menu-powers','level selector':'menu-level','start powers':'nested-powers','start fractions':'fractions','four simultaneous addition problems':'addition','start Number Hunt':'number-hunt','start mixed hunt':'mixed-hunt','boss shields arrive':'boss-shields','boss core revealed':'boss-core','boss bonus':'boss-bonus'}.get(c['name'])
        if screenshots and shot:
            from PIL import Image
            screenshots.mkdir(parents=True,exist_ok=True)
            # This is the comparator's ACTUAL LCD RAM image, never its reference.
            with Image.open(out/f'compare-{i:02}.actual.png') as image:
                image.save(screenshots/(shot+'.png'))
                image.resize((1056,260),0).save(screenshots/(shot+'-4x.png'))
        print('PASS native:',c['name'])
    print(f'PASS BrainWise {sprites}: {len(checks)} native checkpoints; independent exact pixels; cursor hide/restore; stable LCD RAM')

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',type=Path);ap.add_argument('--prepare-only',action='store_true');ap.add_argument('--play',action='store_true',help='build and launch a fresh interactive session');ap.add_argument('--sprites',choices=['dialog','cached','expression','screen'],default='dialog');ap.add_argument('--hunt',action='store_true');ap.add_argument('--words',action='store_true');ap.add_argument('--thesaurus',action='store_true');ap.add_argument('--screenshots',type=Path,help='Export validated actual menu/powers/fractions LCD pixels, native and 4x');a=ap.parse_args()
    a.prepare_only=a.prepare_only or a.play
    shots=a.screenshots.resolve() if a.screenshots else None
    if a.output:
        out=a.output.resolve();out.mkdir(parents=True,exist_ok=False);run(out,a.prepare_only,shots,a.sprites,number_hunt=a.hunt,play=a.play,word_games=a.words,thesaurus=a.thesaurus)
    elif a.prepare_only:
        run(Path(tempfile.mkdtemp(prefix='brainwise-play-')),True,sprites=a.sprites,play=a.play,word_games=a.words,thesaurus=a.thesaurus)
    else:
        with tempfile.TemporaryDirectory(prefix='brainwise-neo-') as tmp:run(Path(tmp),screenshots=shots,sprites=a.sprites,number_hunt=a.hunt,play=a.play,word_games=a.words,thesaurus=a.thesaurus)
if __name__=='__main__':main()
