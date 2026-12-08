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
FIELDS=['random','score','hits','misses','elapsed','motion','spawn','lock','enemies','input','mode','topic','difficulty','menu_row','lives','lanes','input_length','beam_lane','beam_x','beam_ms','activity','wave','wave_hits','boss','boss_ms','round']
EFIELDS=['expression','answer','x','width','height','active']
TOPICS=['Addition','Subtraction','Multiplication','Division','Fractions','Powers','Mixed']
def reference(s,h=None,cells=None):
    if s['mode'] and s['boss']==4:
        from reference import wave_rows
        return wave_rows(s['round'],TOPICS[s['topic']],s['mode']==2)
    rows=[[' ']*40 for _ in range(4)]
    def put(row,x,text):
        for ch in str(text):
            if x>=39:break
            rows[row][x]=ch;x+=1
    if s['mode']==0:
        for row,field,title,text,col in [(0,0,'Game','Number Hunter' if s['activity'] else 'Math Defender',7),(1,1,'Practice',TOPICS[s['topic']],11),(2,2,'Level',['Starter','Standard','Challenge'][s['difficulty']],8)]:
            if row==0 and s['activity']>=2:text=['Word Defense','Word Hunter'][s['activity']-2]
            if row==1 and s['activity']>=2:title='Words';text=['Built-in','Thesaurus','Home row','Letters','Numbers','Symbols','Mixed keys'][s['topic']]
            put(row,0,('>' if s['menu_row']==field else ' ')+title+': ');put(row,col,text)
        put(3,0,'BrainWise')
    else:
        if s['activity']:
            put(0,0,f"Hunter Find:{h['target']} HP:{s['lives']} Pts:{s['score']}")
            for i,c in enumerate(cells):
                row=1+i//4;x=i%4*10
                if i==h['cursor']:rows[row][x]='[';rows[row][x+8]=']'
                if not h['eaten']>>i&1:put(row,x+1,c)
                if h['chomp_ms'] and h['chomp_cell']==i and h['eaten']>>i&1:rows[row][x+4]='C' if (240-h['chomp_ms'])//60%2 else 'o'
        elif s['boss']:
            put(0,0,f"Defender Boss {min(s['wave'],8)+1} HP:{s['lives']} Pts:{s['score']}")
            put(1,0,'Shields - type answers' if s['boss']==1 else 'Core - type answer' if s['boss']==2 else 'Bonus:')
            if s['boss']==3:put(1,7,100*(s['difficulty']+1)*(min(s['wave'],8)+1))
            for i,e in enumerate(s['enemies'][:s['lanes']]):
                if e['active']:put(2+i,1,e['expression'])
        else:
            put(0,0,f"Defender HP:{s['lives']} Pts:{s['score']} Ans:"+('WAIT' if s['lock'] else s['input'] or '_')+f" W:{min(s['wave'],8)+1}")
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
def run(out,prepare=False,play=False,word_games=False,thesaurus=False):
    subprocess.run(['make','-s','-C',str(APP),'PLATFORM=as3000'],check=True)
    image=APP/'build/as3000/BrainWise.OS3KApp';cross=REPO/'toolchain/build/install/bin/m68k-elf-'
    names=FIELDS+['enemy_'+k for k in EFIELDS]+['size','enemy_size']+['hunt_'+k for k in ['cells','seed','eaten','target','cursor','round','hop_ms','chomp_ms','origin','facing','chomp_cell','feedback']]+['hunt_size','view_initialized']
    values=['offsetof(BWGame,'+k+')' for k in FIELDS]+['offsetof(BWEnemy,'+k+')' for k in EFIELDS]+['sizeof(BWGame)','sizeof(BWEnemy)']+['offsetof(BWHunt,'+k+')' for k in ['cells','seed','eaten','target','cursor','round','hop_ms','chomp_ms','origin','facing','chomp_cell','feedback']]+['sizeof(BWHunt)','offsetof(BWView,initialized)']
    import word_native
    names+=word_native.NAMES;values+=word_native.VALUES
    (out/'layout.c').write_text('#include <stddef.h>\n#include "NumberHunt.h"\n#include "MathDefenseDisplay.h"\n#include "WordGames.h"\nconst unsigned short offsets[]={'+','.join(values)+'};\n')
    subprocess.run([str(cross)+'gcc','-DBW_AS3000=1','-DBW_CACHE_BITMAPS=0','-I'+str(APP),'-c',str(out/'layout.c'),'-o',str(out/'layout.o')],check=True)
    subprocess.run([str(cross)+'objcopy','-O','binary','-j','.rodata',str(out/'layout.o'),str(out/'layout.bin')],check=True)
    layout=dict(zip(names,struct.unpack('>'+str(len(names))+'H',(out/'layout.bin').read_bytes())))
    symbols={p[2]:int(p[0],16)&0x7fffffff for l in subprocess.check_output([str(cross)+'nm',str(image.with_suffix('.elf'))],text=True).splitlines() if len(p:=l.split())==3}
    r=next(r for r in json.loads((REPO/'research/abi-audit/rom-inventory.json').read_text()) if r['name']=='as3000')
    rom=ROOT/r['path'];assert hashlib.sha256(rom.read_bytes()).hexdigest()==r['sha256']
    romdir=out/'roms/asma3k';romdir.mkdir(parents=True)
    (romdir/'os3krom.os3kos').symlink_to(rom)
    (romdir/'smallos3krom.os3kos').symlink_to(ROOT/'mame/roms/asma3k/smallos3krom.os3kos')
    if thesaurus:
        with (out/'seed.log').open('w') as log:
            subprocess.run([str(ROOT/'mame/mame'),'asma3k','-rompath',str(out/'roms')+';'+str(ROOT/'mame/roms'),'-nvram_directory',str(out/'nvram'),'-cfg_directory',str(out/'cfg'),'-applet',str(ROOT/'Ghidra/Alphasmart 3000/SmartApplets/Thesaurus Small USA.OS3KApp'),'-video','none','-sound','none','-nothrottle','-seconds_to_run','1', '-noreadconfig'],stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},timeout=60,check=True, cwd=out.resolve())
    if prepare:
        import shlex
        command=[str(ROOT/'mame/mame'),'asma3k','-rompath',str(out/'roms')+';'+str(ROOT/'mame/roms'),'-nvram_directory',str(out/'nvram'),'-cfg_directory',str(out/'cfg'),'-applet',str(image),'-window','-resolution','1200x240','-nofilter','-skip_gameinfo', '-noreadconfig']
        print('Disposable AS3000 manual session:',out)
        print(shlex.join(command))
        if play:subprocess.run(command,check=True, cwd=out.resolve())
        return
    checks=[
      dict(name='practice menu',expect=dict(mode=0,topic=0,activity=0)),
      dict(name='choose powers',keys=['Cursor Right']*5+['Cursor Down']+['Cursor Right']*2+['Cursor Up'],expect=dict(mode=0,topic=5,difficulty=2)),
      dict(name='three power lanes',text='\r',seed=1,min_active=3,expect=dict(mode=1,lanes=3,lives=3,hits=0)),
      dict(name='power auto-zap',answer=True,expect=dict(mode=1,hits=1,score=30)),
      dict(name='pause powers',keys=['Esc'],expect=dict(mode=2)),
      dict(name='resume powers',text=' ',expect=dict(mode=1)),
      dict(name='pause again',text=' ',expect=dict(mode=2)),
      dict(name='practice return',keys=['Esc'],expect=dict(mode=0,topic=5)),
      dict(name='choose fractions',keys=['Cursor Left'],expect=dict(mode=0,topic=4)),
      dict(name='fraction lanes',text='\r',seed=2,min_active=3,expect=dict(mode=1,lanes=3,lives=3,hits=0)),
      dict(name='fraction auto-zap',answer=True,expect=dict(mode=1,hits=1,score=30)),
      dict(name='pause fractions',keys=['Esc'],expect=dict(mode=2)),
      dict(name='leave fractions',keys=['Esc'],expect=dict(mode=0)),
      dict(name='choose hunt',keys=['Cursor Up'],expect=dict(mode=0,menu_row=0)),
      dict(name='hunt selector',keys=['Cursor Right','Cursor Down','Cursor Right'],expect=dict(mode=0,activity=1,topic=5)),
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
      dict(name='return to defense',keys=['Cursor Up','Cursor Left'],expect=dict(mode=0,activity=0)),
      dict(name='restart defense',text='\r',expect=dict(mode=1,activity=0,lanes=3,lives=3)),
      dict(name='mixed hunt menu',keys=['Esc','Esc','Cursor Right','Cursor Down','Cursor Right'],expect=dict(mode=0,activity=1,topic=6)),
      dict(name='mixed negative powers',text='\r',seed=65,expect=dict(mode=1,activity=1,lives=3,hits=0)),
      dict(name='mixed collect',pick=True,expect=dict(mode=1,hits=1,score=30)),
    ]
    checks += [dict(name='boss menu',keys=['Esc','Esc','Cursor Up','Cursor Left','Cursor Down']+['Cursor Left']*6,expect=dict(mode=0,topic=0,activity=0)),
               dict(name='boss wave start',text='\r',seed=101,expect=dict(mode=1,boss=0,wave=0,hits=0,score=0))]
    checks += [dict(name=f'wave fact {i}',answer=True,expect=dict(mode=1,boss=0,wave=0,hits=i,score=30*i)) for i in range(1,10)]
    checks += [
        dict(name='boss shields',answer=True,expect=dict(mode=1,boss=1,wave=0,hits=10,score=300,lanes=2)),
        dict(name='boss first shield',answer=True,lane=0,expect=dict(mode=1,boss=1,hits=11,score=330)),
        dict(name='boss core',answer=True,lane=1,expect=dict(mode=1,boss=2,hits=12,score=360,lanes=1)),
        dict(name='pause core',keys=['Esc'],expect=dict(mode=2,boss=2)),
        dict(name='core refresh',refresh=True,expect=dict(mode=2,boss=2)),
        dict(name='resume core',text=' ',expect=dict(mode=1,boss=2)),
        dict(name='boss bonus',answer=True,expect=dict(mode=1,boss=3,hits=13,score=690)),
        dict(name='math wave complete card',expect=dict(mode=1,boss=4,wave=1,round=2,hits=13,score=690)),
        dict(name='next wave',expect=dict(mode=1,boss=0,wave=1,hits=13,score=690)),
    ]
    if word_games:checks=word_native.checks(thesaurus,True)
    widths={k:4 if k in FIELDS[:8] else 2 if k in ['beam_x','beam_ms','boss_ms','round'] else 1 for k in FIELDS}
    def lua(v):
        if isinstance(v,bool):return str(v).lower()
        if isinstance(v,str):return json.dumps(v)
        if isinstance(v,list):return '{'+','.join(map(lua,v))+'}'
        if isinstance(v,dict):return '{'+','.join('['+lua(k)+']='+lua(x) for k,x in v.items())+'}'
        return str(v)
    (out/'checks.json').write_text(json.dumps(checks))
    (out/'run.lua').write_text('\n'.join(k+'='+lua(v) for k,v in dict(output=str(out),symbols=symbols,layout=layout,widths=widths,checks=checks).items())+'\n'+(APP/'tests/AS3000Harness.lua').read_text())
    with (out/'mame.log').open('w') as log:
        subprocess.run([str(ROOT/'mame/mame'),'asma3k','-rompath',str(out/'roms')+';'+str(ROOT/'mame/roms'),'-nvram_directory',str(out/'nvram'),'-cfg_directory',str(out/'cfg'),'-applet',str(image),'-video','none','-sound','none','-nothrottle','-seconds_to_run','600','-autoboot_delay','0','-autoboot_script',str(out/'run.lua'), '-noreadconfig'],stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},timeout=600,check=True, cwd=out.resolve())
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
        if s['activity']==1 and s['mode']:
            raw=(out/f'hunt-{index:02}.bin').read_bytes()
            h={k:int.from_bytes(raw[layout['hunt_'+k]:layout['hunt_'+k]+n],'big') for k,n in [('target',2),('cursor',1),('eaten',4),('hop_ms',2),('chomp_ms',2),('origin',1),('facing',1),('chomp_cell',1),('feedback',1)]}
            raw=(out/f'cells-{index:02}.bin').read_bytes();cells=[raw[i*28:i*28+24].split(b'\0')[0].decode() for i in range(12)]
            assert all(len(c)<=7 for c in cells)
            if s['topic']==6:
                assert any('^-' in c for c in cells) and any('/' in c for c in cells)
        actual=(out/f'screen-{index:02}.txt').read_text()
        if s['activity']>=2 and s['mode']:
            from word_reference import rows
            w=word_native.decode((out/f'words-{index:02}.bin').read_bytes(),layout)
            word_native.vocabulary(w,s['activity']==3)
            assert all(w[k]==v for k,v in c.get('word_expect',{}).items()),(c,w)
            expected=rows(w,s)
        else:expected=reference(s,h,cells)
        assert actual==expected,(c['name'],repr(actual),repr(expected))
    print(f'PASS AS3000: {len(checks)} native checkpoints, exact DDRAM, three stable samples, hidden cursor/controller flags, '+('word games, correction, synonym rounds, optional provider and refresh' if word_games else 'both math games, infix fractions/powers, focus and refresh recovery'))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path);p.add_argument('--words',action='store_true');p.add_argument('--thesaurus',action='store_true');p.add_argument('--prepare-only',action='store_true');p.add_argument('--play',action='store_true',help='build and launch a fresh interactive session');a=p.parse_args();a.prepare_only=a.prepare_only or a.play
    if a.output:a.output.mkdir(parents=True,exist_ok=False);run(a.output.resolve(),a.prepare_only,a.play,a.words,a.thesaurus)
    elif a.prepare_only:run(Path(tempfile.mkdtemp(prefix='brainwise-as-play-')),True,a.play,a.words,a.thesaurus)
    else:
        with tempfile.TemporaryDirectory(prefix='brainwise-as3000-') as tmp:run(Path(tmp),word_games=a.words,thesaurus=a.thesaurus)
