#!/usr/bin/env python3
"""Native AS3000 BrainWise acceptance using independently composed exact DDRAM."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
APP=Path(__file__).resolve().parents[1];REPO=APP.parents[1];ROOT=REPO.parent
FIELDS=['random','score','hits','misses','elapsed','motion','spawn','lock','enemies','input','mode','topic','difficulty','menu_row','lives','lanes','input_length','beam_lane','beam_x','beam_ms','activity']
EFIELDS=['expression','answer','x','width','height','active']
TOPICS=['Addition','Subtraction','Multiplication','Division','Fractions','Powers','Mixed']
def reference(s,h=None,cells=None):
    rows=[[' ']*40 for _ in range(4)]
    def put(row,x,text):
        for ch in str(text):
            if x>=39:break
            rows[row][x]=ch;x+=1
    if s['mode']==0:
        for row,field,title,text,col in [(0,0,'Game','Number Hunt' if s['activity'] else 'Math Defense',7),(1,1,'Practice',TOPICS[s['topic']],11),(2,2,'Level',['Starter','Standard','Challenge'][s['difficulty']],8)]:
            put(row,0,('>' if s['menu_row']==field else ' ')+title+': ');put(row,col,text)
        put(3,0,'>Start: Enter' if s['menu_row']==3 else 'Arrows:choose Tab:field Enter:start')
    else:
        if s['activity']:
            put(0,0,f"Find:{h['target']} HP:{s['lives']} Pts:{s['score']}")
            for i,c in enumerate(cells):
                row=1+i//4;x=i%4*10
                if i==h['cursor']:rows[row][x]='[';rows[row][x+8]=']'
                if not h['eaten']>>i&1:put(row,x+1,c)
        else:
            put(0,0,f"BrainWise HP:{s['lives']} Pts:{s['score']} Ans:"+('WAIT' if s['lock'] else s['input'] or '_'))
            for i,e in enumerate(s['enemies'][:3]):
                rows[i+1][0]='>'
                if e['active']:
                    text=e['expression'];x=2+max(0,e['x']-60)*(37-len(text))//204
                    if s['beam_ms'] and s['beam_lane']==i:
                        for j in range(1,x):rows[i+1][j]='-'
                    put(i+1,x,text)
        if s['mode'] in [2,3]:
            rows[1:]=[[' ']*40 for _ in range(3)]
            put(1,0,'Paused - Space resumes' if s['mode']==2 else 'Game over - Enter retries')
            put(2,0,'Escape: practice menu')
    return '\n'.join(''.join(r) for r in rows)
def run(out):
    subprocess.run(['make','-s','-C',str(APP),'PLATFORM=as3000'],check=True)
    image=APP/'build/as3000/BrainWise.OS3KApp';cross=REPO/'toolchain/build/install/bin/m68k-elf-'
    names=FIELDS+['enemy_'+k for k in EFIELDS]+['size','enemy_size']+['hunt_'+k for k in ['cells','seed','eaten','target','cursor','round']]+['hunt_size','view_initialized']
    values=['offsetof(BWGame,'+k+')' for k in FIELDS]+['offsetof(BWEnemy,'+k+')' for k in EFIELDS]+['sizeof(BWGame)','sizeof(BWEnemy)']+['offsetof(BWHunt,'+k+')' for k in ['cells','seed','eaten','target','cursor','round']]+['sizeof(BWHunt)','offsetof(BWView,initialized)']
    (out/'layout.c').write_text('#include <stddef.h>\n#include "NumberHunt.h"\n#include "MathDefenseDisplay.h"\nconst unsigned short offsets[]={'+','.join(values)+'};\n')
    subprocess.run([str(cross)+'gcc','-DBW_AS3000=1','-DBW_CACHE_BITMAPS=0','-I'+str(APP),'-c',str(out/'layout.c'),'-o',str(out/'layout.o')],check=True)
    subprocess.run([str(cross)+'objcopy','-O','binary','-j','.rodata',str(out/'layout.o'),str(out/'layout.bin')],check=True)
    layout=dict(zip(names,struct.unpack('>'+str(len(names))+'H',(out/'layout.bin').read_bytes())))
    symbols={p[2]:int(p[0],16)&0x7fffffff for l in subprocess.check_output([str(cross)+'nm',str(image.with_suffix('.elf'))],text=True).splitlines() if len(p:=l.split())==3}
    r=next(r for r in json.loads((REPO/'research/abi-audit/rom-inventory.json').read_text()) if r['name']=='as3000')
    rom=ROOT/r['path'];assert hashlib.sha256(rom.read_bytes()).hexdigest()==r['sha256']
    romdir=out/'roms/asma3k';romdir.mkdir(parents=True)
    (romdir/'os3krom.os3kos').symlink_to(rom)
    (romdir/'smallos3krom.os3kos').symlink_to(ROOT/'mame/roms/asma3k/smallos3krom.os3kos')
    checks=[
      dict(name='practice menu',expect=dict(mode=0,topic=0,activity=0)),
      dict(name='choose powers',keys=['Cursor Down']*5+['Cursor Right']*2,expect=dict(mode=0,topic=5,difficulty=2)),
      dict(name='three power lanes',text='\r',seed=1,min_active=3,expect=dict(mode=1,lanes=3,lives=3,hits=0)),
      dict(name='power auto-zap',answer=True,expect=dict(mode=1,hits=1,score=30)),
      dict(name='pause powers',keys=['Esc'],expect=dict(mode=2)),
      dict(name='resume powers',text=' ',expect=dict(mode=1)),
      dict(name='pause again',text=' ',expect=dict(mode=2)),
      dict(name='practice return',keys=['Esc'],expect=dict(mode=0,topic=5)),
      dict(name='choose fractions',keys=['Cursor Up'],expect=dict(mode=0,topic=4)),
      dict(name='fraction lanes',text='\r',seed=2,min_active=3,expect=dict(mode=1,lanes=3,lives=3,hits=0)),
      dict(name='fraction auto-zap',answer=True,expect=dict(mode=1,hits=1,score=30)),
      dict(name='pause fractions',keys=['Esc'],expect=dict(mode=2)),
      dict(name='leave fractions',keys=['Esc'],expect=dict(mode=0)),
      dict(name='choose hunt',text='\t\t\t',keys=[],expect=dict(mode=0,menu_row=0)),
      dict(name='hunt selector',keys=['Cursor Right'],expect=dict(mode=0,activity=1)),
      dict(name='twelve hunt cells',text='\r',seed=41,expect=dict(mode=1,activity=1,lives=3,hits=0)),
      dict(name='hunt correct',pick=True,expect=dict(mode=1,hits=1,score=30)),
      dict(name='hunt wrong',pick=False,expect=dict(mode=1,misses=1,lives=2)),
      dict(name='hunt pause',keys=['Esc'],expect=dict(mode=2)),
      dict(name='applet menu return',keys=['Enter','Home'],text='\r',expect=dict(mode=2,activity=1,lives=2,hits=1)),
      dict(name='refresh restores borrowed records',refresh=True,expect=dict(mode=2,lives=2,hits=1)),
      dict(name='resume hunt',text=' ',expect=dict(mode=1)),
      dict(name='second wrong',pick=False,expect=dict(mode=1,lives=1)),
      dict(name='hunt loss',pick=False,expect=dict(mode=3,lives=0)),
      dict(name='hunt retry',text='\r',expect=dict(mode=1,lives=3,hits=0,score=0)),
      dict(name='pause retry',keys=['Esc'],expect=dict(mode=2)),
      dict(name='retry menu',keys=['Esc'],expect=dict(mode=0)),
      dict(name='return to defense',keys=['Cursor Left'],expect=dict(mode=0,activity=0)),
      dict(name='restart defense',text='\r',expect=dict(mode=1,activity=0,lanes=3,lives=3)),
    ]
    widths={k:4 if k in FIELDS[:8] else 2 if k in ['beam_x','beam_ms'] else 1 for k in FIELDS}
    def lua(v):
        if isinstance(v,bool):return str(v).lower()
        if isinstance(v,str):return json.dumps(v)
        if isinstance(v,list):return '{'+','.join(map(lua,v))+'}'
        if isinstance(v,dict):return '{'+','.join('['+lua(k)+']='+lua(x) for k,x in v.items())+'}'
        return str(v)
    (out/'checks.json').write_text(json.dumps(checks))
    (out/'run.lua').write_text('\n'.join(k+'='+lua(v) for k,v in dict(output=str(out),symbols=symbols,layout=layout,widths=widths,checks=checks).items())+'\n'+(APP/'tests/AS3000Harness.lua').read_text())
    with (out/'mame.log').open('w') as log:
        subprocess.run([str(ROOT/'mame/mame'),'asma3k','-rompath',str(out/'roms')+';'+str(ROOT/'mame/roms'),'-nvram_directory',str(out/'nvram'),'-cfg_directory',str(out/'cfg'),'-applet',str(image),'-video','none','-sound','none','-nothrottle','-seconds_to_run','600','-autoboot_delay','0','-autoboot_script',str(out/'run.lua')],stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},timeout=600,check=True)
    log=(out/'mame.log').read_text();assert 'PASS AS3000 BrainWise complete' in log and 'FAIL' not in log,log[-3000:]
    for index,c in enumerate(checks,1):
        raw=(out/f'state-{index:02}.bin').read_bytes()
        s={k:int.from_bytes(raw[layout[k]:layout[k]+widths[k]],'big') for k in widths if k not in ['enemies','input']}
        s['input']=raw[layout['input']:layout['input']+5].split(b'\0')[0].decode();s['enemies']=[]
        for i in range(4):
            p=layout['enemies']+i*layout['enemy_size'];e={}
            for k in EFIELDS:
                a=p+layout['enemy_'+k];n=48 if k=='expression' else 5 if k=='answer' else 1 if k=='active' else 2
                b=raw[a:a+n];e[k]=b.split(b'\0')[0].decode() if k in ['expression','answer'] else int.from_bytes(b,'big')
            s['enemies'].append(e)
        assert all(s[k]==v for k,v in c['expect'].items())
        h=cells=None
        if s['activity'] and s['mode']:
            raw=(out/f'hunt-{index:02}.bin').read_bytes()
            h={k:int.from_bytes(raw[layout['hunt_'+k]:layout['hunt_'+k]+n],'big') for k,n in [('target',2),('cursor',1),('eaten',4)]}
            raw=(out/f'cells-{index:02}.bin').read_bytes();cells=[raw[i*28:i*28+24].split(b'\0')[0].decode() for i in range(12)]
            assert all(len(c)<=7 for c in cells)
        actual=(out/f'screen-{index:02}.txt').read_text()
        expected=reference(s,h,cells)
        assert actual==expected,(c['name'],repr(actual),repr(expected))
    print(f'PASS AS3000: {len(checks)} native checkpoints, exact DDRAM, three stable samples, hidden cursor/controller flags, both games, infix fractions/powers, focus and refresh recovery')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path);a=p.parse_args()
    if a.output:a.output.mkdir(parents=True,exist_ok=False);run(a.output.resolve())
    else:
        with tempfile.TemporaryDirectory(prefix='brainwise-as3000-') as tmp:run(Path(tmp))
