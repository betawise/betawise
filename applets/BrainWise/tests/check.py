#!/usr/bin/env python3
"""Host acceptance: exact rational arithmetic, independent pixels, targeting and lifecycle."""
import ctypes as C
from fractions import Fraction
from pathlib import Path
import ast
from PIL import Image
from reference import reference
import subprocess
import tempfile
import sys
DIALOG="--dialog" in sys.argv
CACHED=not DIALOG and "--expression" not in sys.argv and "--screen" not in sys.argv
SCREEN="--screen" in sys.argv

APP=Path(__file__).resolve().parents[1]
class Node(C.Structure):
    _fields_=[('numerator',C.c_int32),('denominator',C.c_int32),('width',C.c_uint16),('ascent',C.c_uint16),('descent',C.c_uint16),('left',C.c_int8),('right',C.c_int8),('kind',C.c_uint8),('small',C.c_uint8)]
class Math(C.Structure):
    _fields_=[('nodes',Node*40),('used',C.c_uint),('root',C.c_int),('input',C.c_char_p),('error',C.c_bool)]
class Enemy(C.Structure):
    _fields_=[('expression',C.c_char*48),('answer',C.c_char*5),('x',C.c_uint16),('width',C.c_uint16),('height',C.c_uint16),('active',C.c_uint8),('explosion_ms',C.c_uint16)]+([('bitmap',C.c_uint8*144)] if CACHED else [('bitmap',C.POINTER(C.c_uint8))] if DIALOG else [])
class Game(C.Structure):
    _fields_=[(k,C.c_uint32) for k in ['magic','random','score','hits','misses','elapsed','motion','spawn','lock']]+[('enemies',Enemy*4),('input',C.c_char*5)]+[(k,C.c_uint8) for k in ['mode','topic','difficulty','menu_row','lives','lanes','input_length','beam_lane','activity']]+[('beam_x',C.c_uint16),('beam_ms',C.c_uint16),('wave',C.c_uint8),('wave_hits',C.c_uint8),('boss',C.c_uint8),('boss_ms',C.c_uint16),('round',C.c_uint16)]
class Canvas(C.Structure):
    _fields_=[('bits',C.POINTER(C.c_uint8)),('width',C.c_uint16),('height',C.c_uint16),('x',C.c_int16),('y',C.c_int16)]
class Box(C.Structure):
    _fields_=[(k,C.c_uint16) for k in ['x','y','width','height']]+[('active',C.c_uint8),('effect',C.c_uint8)]
class View(C.Structure):
    _fields_=[('previous',Box*4),('score',C.c_uint32),('input',C.c_char*5)]+[(k,C.c_uint8) for k in ['initialized','mode','lanes','lives','locked','beam_lane','beam_active']]+[('beam_x',C.c_uint16),('boss',C.c_uint8)]
def library(path):
    lib=C.CDLL(str(path))
    for n,args,res in [('bw_parse',[C.POINTER(Math),C.c_char_p],C.c_bool),('bw_answer',[C.POINTER(Math),C.POINTER(C.c_uint32)],C.c_bool),('bw_game_init',[C.POINTER(Game),C.c_uint32],None),('bw_game_start',[C.POINTER(Game)],None),('bw_game_tick',[C.POINTER(Game),C.c_uint32],None),('bw_game_char',[C.POINTER(Game),C.c_char],None),('bw_game_pause',[C.POINTER(Game)],None),('bw_practice_move',[C.POINTER(Game),C.c_int],None),('bw_practice_tab',[C.POINTER(Game)],None),('bw_game_arrow',[C.POINTER(Game),C.c_int],None),('bw_generate',[C.POINTER(Game),C.POINTER(Enemy)],C.c_bool),('bw_answers_conflict',[C.c_char_p,C.c_char_p],C.c_bool),('bw_math_draw',[C.POINTER(Math),C.POINTER(Canvas),C.c_int,C.c_int],None),('bw_game_render',[C.POINTER(Game),C.POINTER(Canvas)],None),('bw_view_reset',[C.POINTER(View)],None),('bw_view_draw',[C.POINTER(View),C.POINTER(Game),C.c_bool],None),('bw_game_cache',[C.POINTER(Game),C.POINTER(C.c_uint8)],None)]:
        f=getattr(lib,n);f.argtypes=args;f.restype=res
    if DIALOG:
        original=lib.bw_game_init
        arenas=[]
        def initialize(g,seed):
            original(g,seed)
            arena=(C.c_uint8*576)();arenas.append(arena)
            lib.bw_game_cache(g,arena)
        lib.bw_game_init=initialize
    return lib

def run(lib):
    m=Math()
    cases={'2^3^2':512,'(2^3)^2':64,'(2^3)^4':4096,'3/4+1/2':Fraction(5,4),'1/2*6':3,'-2^2':-4,'(-2)^2':4,'9-3-2':4,'8/2/2':2,'2+3*4':14,'(2+3)*4':20,'0/4':0,'2^0':1,'2^-1':Fraction(1,2),'(-2)^-3':Fraction(-1,8),'(2/3)^-2':Fraction(9,4),'2^3*2^-1':4,'2^-12':Fraction(1,4096),'12/(2+4)':2}
    for s,want in cases.items():
        assert lib.bw_parse(C.byref(m),s.encode()),s
        n=m.nodes[m.root];assert Fraction(n.numerator,n.denominator)==want,s
    for s in ['', '2+', '1/0', '0^0','0^-1','2^-13','2^(1/2)','2^13','2**3','(2+3','2+3)','x','1000001','999999*999999','1/(1-1)','('*14+'1'+')'*14,'1+'*25+'1']:
        assert not lib.bw_parse(C.byref(m),s.encode()),s
    # Independent, hand-positioned 5x7 and 3x5 glyph fixtures. Not produced by renderer.
    normal={'*':['00000','10001','01010','00100','01010','10001','00000'], '2':['01110','10001','00001','00010','00100','01000','11111'], '3':['11110','00001','00001','01110','00001','00001','11110'], '4':['00010','00110','01010','10010','11111','00010','00010']}
    tiny={'-':['000','000','111','000','000'],'1':['010','110','010','010','111'],'2':['111','001','111','100','111'],'3':['111','001','111','001','111']}
    def pixels(shapes,lines):
        result=set()
        for ch,x,y,small in shapes:
            for dy,row in enumerate((tiny if small else normal)[ch]):
                for dx,b in enumerate(row):
                    if b=='1':result.add((x+dx,y+dy))
        for x,y,w in lines:result.update((xx,y) for xx in range(x,x+w))
        return result
    fixtures=[('2^3^2',[("2",0,8,False),("3",6,4,True),("2",10,0,True)],[],(13,15)),('3/4',[("3",2,0,False),("4",2,12,False)],[(0,9,9)],(9,19))]
    fixtures.append(('2^-1',[("2",0,4,False),("-",6,0,True),("1",10,0,True)],[],(13,11)))
    fixtures.append(('3/4*2',[("3",2,0,False),("4",2,12,False),("*",11,6,False),("2",19,6,False)],[(0,9,9)],(24,19)))
    arcs=[(3,4,1),(2,5,1)]+[(1,y,1) for y in range(6,13)]+[(2,13,1),(3,14,1)]
    arcs += [(16,4,1),(17,5,1)]+[(18,y,1) for y in range(6,13)]+[(17,13,1),(16,14,1)]
    fixtures.append(('(2^3)^2',[("2",6,8,False),("3",12,4,True),("2",22,0,True)],arcs,(25,15)))
    for s,shapes,lines,size in fixtures:
        buffer=(C.c_uint8*2112)();canvas=Canvas(buffer,264,64,0,0);assert lib.bw_parse(C.byref(m),s.encode())
        n=m.nodes[m.root];assert (n.width,n.ascent+n.descent)==size
        lib.bw_math_draw(C.byref(m),C.byref(canvas),0,0)
        actual={(x,y) for y in range(64) for x in range(264) if canvas.bits[(y//8)*264+x] & 1<<(y%8)}
        assert actual==pixels(shapes,lines),(s,len(actual^pixels(shapes,lines)))
    for a,b,want in [('6','64',True),('64','6',True),('64','64',True),('64','625',False),('0','10',False)]:assert lib.bw_answers_conflict(a.encode(),b.encode())==want
    menu=Game();lib.bw_game_init(C.byref(menu),1)
    assert menu.menu_row==1
    lib.bw_game_char(C.byref(menu),b'6');assert menu.topic==0
    lib.bw_practice_move(C.byref(menu),-1);assert menu.menu_row==0
    lib.bw_game_arrow(C.byref(menu),1);assert menu.activity==1
    lib.bw_game_arrow(C.byref(menu),-1);assert menu.activity==0
    lib.bw_practice_move(C.byref(menu),1);assert menu.menu_row==1
    for _ in range(9):lib.bw_game_arrow(C.byref(menu),1)
    assert menu.topic==6
    lib.bw_practice_move(C.byref(menu),1);assert menu.menu_row==2
    for _ in range(5):lib.bw_game_arrow(C.byref(menu),1)
    assert menu.difficulty==2 and menu.topic==6
    lib.bw_practice_move(C.byref(menu),1);assert menu.menu_row==2
    lib.bw_practice_move(C.byref(menu),-1);assert menu.menu_row==1
    for name in ['bw_defense_stage','bw_motion_period','bw_spawn_period','bw_defense_points']:
        getattr(lib,name).argtypes=[C.POINTER(Game)];getattr(lib,name).restype=C.c_uint
    for hits,stage in [(0,0),(9,0),(10,1),(80,8),(999,8)]:
        menu.hits=hits;menu.wave=stage;assert lib.bw_defense_stage(C.byref(menu))==stage
        assert lib.bw_motion_period(C.byref(menu))==80-80*stage//16
        assert lib.bw_spawn_period(C.byref(menu))==3000-200*stage
        assert lib.bw_defense_points(C.byref(menu))==30+5*stage
    count=0
    for topic in range(7):
        for level in range(3):
            g=Game();lib.bw_game_init(C.byref(g),12345);g.topic=topic;g.difficulty=level;lib.bw_game_start(C.byref(g))
            for _ in range(300):
                e=Enemy();assert lib.bw_generate(C.byref(g),C.byref(e)),(topic,level)
                s=e.expression.decode()
                def exact(n):
                    if isinstance(n,ast.Constant):return Fraction(n.value)
                    if isinstance(n,ast.UnaryOp):return -exact(n.operand)
                    a,b=exact(n.left),exact(n.right)
                    return {ast.Add:lambda:a+b,ast.Sub:lambda:a-b,ast.Mult:lambda:a*b,ast.Div:lambda:a/b,ast.Pow:lambda:a**int(b)}[type(n.op)]()
                want=exact(ast.parse(s.replace('^','**'),mode='eval').body)
                assert want==int(e.answer),(s,want,e.answer)
                assert e.width<=48 and e.height<=24 and e.height<=64//g.lanes-2
                count+=1
            # Live board must always remain prefix-free through many spawns/impacts.
            for _ in range(1000):
                lib.bw_game_tick(C.byref(g),100)
                active=[e.answer for e in g.enemies if e.active==1]
                for j,a in enumerate(active):
                    for b in active[j+1:]:assert not lib.bw_answers_conflict(a,b)
                if g.mode==3:lib.bw_game_start(C.byref(g))
    g=Game();lib.bw_game_init(C.byref(g),1);lib.bw_game_start(C.byref(g))
    lane=next(i for i,e in enumerate(g.enemies) if e.active==1)
    answer=bytes(g.enemies[lane].answer)
    for c in answer:lib.bw_game_char(C.byref(g),bytes([c]))
    assert g.hits==1 and g.score==10 and g.enemies[lane].active==2 and g.input_length==0
    lib.bw_game_char(C.byref(g),b'9');assert g.misses==1 and g.lock==550
    lib.bw_game_char(C.byref(g),b'9');assert g.misses==1
    lib.bw_game_tick(C.byref(g),250);assert g.lock==300
    lib.bw_game_pause(C.byref(g));old=bytes(g);lib.bw_game_tick(C.byref(g),100000);assert bytes(g)==old
    lib.bw_game_char(C.byref(g),b' ');assert g.mode==1
    lib.bw_game_char(C.byref(g),b'\x1b');assert g.mode==2
    lib.bw_game_char(C.byref(g),b'\x1b');assert g.mode==0
    ramp=Game();lib.bw_game_init(C.byref(ramp),9);lib.bw_game_start(C.byref(ramp))
    ramp.hits=9;ramp.score=90;ramp.wave_hits=9
    for ch in next(e for e in ramp.enemies if e.active==1).answer:lib.bw_game_char(C.byref(ramp),bytes([ch]))
    assert (ramp.hits,ramp.score,ramp.boss,ramp.wave)==(10,100,1,0)
    ramp.boss=0;ramp.wave=1
    target=ramp.enemies[1];assert lib.bw_generate(C.byref(ramp),C.byref(target));target.active=1;target.x=200
    for ch in target.answer:lib.bw_game_char(C.byref(ramp),bytes([ch]))
    assert (ramp.hits,ramp.score)==(11,115)
    # Each burst frame matches independent pixels, leaves cached bits raw,
    # ignores repeated answers and vacates the lane when the animation ends.
    fx=Game();fv=View();lib.bw_game_init(C.byref(fx),7);lib.bw_game_start(C.byref(fx))
    lane=next(i for i,e in enumerate(fx.enemies) if e.active==1);e=fx.enemies[lane];raw=bytes(e.bitmap[:]) if CACHED else C.string_at(e.bitmap,144) if DIALOG else None
    for ch in e.answer:lib.bw_game_char(C.byref(fx),bytes([ch]))
    assert fx.enemies[lane].active==2
    for ch in e.answer:lib.bw_game_char(C.byref(fx),bytes([ch]))
    assert fx.hits==1
    panel=(C.c_uint8*2112).in_dll(lib,'test_panel')
    for phase in range(4):
        lib.bw_view_draw(C.byref(fv),C.byref(fx),False)
        state={k:getattr(fx,k) for k,_ in Game._fields_ if k not in ['enemies','input']}
        state['input']=fx.input.decode()
        state['enemies']=[{k:(getattr(enemy,k).decode() if k in ['expression','answer'] else getattr(enemy,k)) for k,_ in Enemy._fields_ if k!='bitmap'} for enemy in fx.enemies]
        expected=reference(state);actual=Image.new('1',(264,65))
        actual.putdata([bool(panel[y//8*264+x]>>(y%8)&1) if y<64 else False for y in range(65) for x in range(264)])
        assert actual.tobytes()==expected.tobytes(),('burst phase',phase)
        if raw is not None:assert raw==(bytes(e.bitmap[:]) if CACHED else C.string_at(e.bitmap,144))
        lib.bw_game_tick(C.byref(fx),80)
    assert fx.enemies[lane].active==0
    lib.bw_view_draw(C.byref(fv),C.byref(fx),False)
    assert all(panel[y//8*264+x]>>(y%8)&1==0 for y in range(64) for x in range(60,264))
    # Drive the incremental presenter against an independent full-image oracle.
    # This catches trailing ink, cleared overlaps, beam damage, modal recovery,
    # respawns, and unchanged-frame traffic, without a forced full refresh.
    panel=(C.c_uint8*2112).in_dll(lib,'test_panel')
    blits=C.c_uint32.in_dll(lib,'test_blits')
    def assert_screen(game):
        state={k:getattr(game,k) for k,_ in Game._fields_ if k not in ['enemies','input']}
        state['input']=game.input.decode()
        state['enemies']=[{k:(getattr(e,k).decode() if k in ['expression','answer'] else getattr(e,k)) for k,_ in Enemy._fields_ if k!='bitmap'} for e in game.enemies]
        expected=reference(state)
        actual=Image.new('1',(264,65))
        actual.putdata([bool(panel[(y//8)*264+x] & 1<<(y%8)) if y<64 else False for y in range(65) for x in range(264)])
        assert actual.tobytes()==expected.tobytes(),(game.mode,game.elapsed,game.hits,game.beam_ms)
    # Complete one encounter in every topic/level, including exact large-core
    # pixels, cache restoration, single bonus, wave progression and timeouts.
    for topic in range(7):
        for level in range(3):
            boss=Game();view=View();lib.bw_game_init(C.byref(boss),200+topic*3+level)
            boss.topic=topic;boss.difficulty=level;lib.bw_game_start(C.byref(boss))
            boss.hits=9;boss.wave_hits=9;boss.score=90*(level+1)
            def shoot(lane):
                answer=bytes(boss.enemies[lane].answer)
                for ch in answer:lib.bw_game_char(C.byref(boss),bytes([ch]))
            def picture():
                lib.bw_view_draw(C.byref(view),C.byref(boss),False);assert_screen(boss)
            shoot(next(i for i,e in enumerate(boss.enemies) if e.active==1));assert boss.boss==1 and boss.wave==0 and boss.wave_hits==10
            assert boss.lanes==2 and all(e.active==1 for e in boss.enemies[:2]);picture()
            assert not lib.bw_answers_conflict(boss.enemies[0].answer,boss.enemies[1].answer)
            shoot(0);picture()
            for _ in range(4):lib.bw_game_tick(C.byref(boss),80);picture()
            shoot(1);picture()
            for _ in range(4):lib.bw_game_tick(C.byref(boss),80);picture()
            assert boss.boss==2 and boss.lanes==1 and boss.wave==0
            core=boss.enemies[0];assert exact(ast.parse(core.expression.decode().replace('^','**'),mode='eval').body)==int(core.answer)
            assert core.width<=48 and core.height<=24
            if topic<=2:assert sum(core.expression.count(op) for op in [b'+',b'-',b'*'])==2
            if DIALOG:
                C.memset(core.bitmap,0x5a,144);arena=(C.c_uint8*576)();lib.bw_game_cache(C.byref(boss),arena);picture()
            before=boss.score;shoot(0);picture()
            assert boss.boss==3 and boss.wave==0 and boss.score==before+110*(level+1)
            score=boss.score;shoot(0);assert boss.score==score
            lib.bw_game_pause(C.byref(boss));old=bytes(boss);lib.bw_game_tick(C.byref(boss),250);assert bytes(boss)==old;picture()
            lib.bw_game_char(C.byref(boss),b' ')
            for _ in range(4):lib.bw_game_tick(C.byref(boss),200);picture()
            assert boss.boss==4 and boss.wave==1 and boss.round==2 and boss.lives==3
            lib.bw_game_tick(C.byref(boss),1499);picture()
            assert boss.boss==4 and boss.boss_ms==1
            lib.bw_game_tick(C.byref(boss),1);picture()
            assert boss.boss==0 and boss.wave_hits==0
            assert lib.bw_defense_points(C.byref(boss))==10*(level+1)+5
            boss.wave_hits=9
            # Remove leftover prefix cooldown from the intentional extra shot.
            boss.lock=0;shoot(next(i for i,e in enumerate(boss.enemies) if e.active==1));assert boss.boss==1
            for life in [2,1,0]:
                for _ in range(80):lib.bw_game_tick(C.byref(boss),250)
                assert boss.lives==life
            assert boss.mode==3;picture()
    print('PASS bosses: 21 topic/level encounters, shields/core/bonus, exact pixels, focus cache, pause, wave and timeout lifecycle')
    g=Game();v=View();lib.bw_game_init(C.byref(g),42);lib.bw_view_reset(C.byref(v))
    lib.bw_view_draw(C.byref(v),C.byref(g),False);assert_screen(g)
    g.topic=6;g.difficulty=2;lib.bw_game_start(C.byref(g))
    for frame in range(320):
        if frame in [80,160]:
            lib.bw_game_char(C.byref(g),b' ')
        if frame in [83,163]:lib.bw_game_char(C.byref(g),b' ')
        if frame in [100,200]:
            e=next((e for e in g.enemies if e.active==1),None)
            if e:
                for c in e.answer:lib.bw_game_char(C.byref(g),bytes([c]))
        if frame==110:lib.bw_game_char(C.byref(g),b'0')
        if g.mode==3:lib.bw_game_char(C.byref(g),b'\r')
        lib.bw_game_tick(C.byref(g),[25,160,250][frame%3])
        lib.bw_view_draw(C.byref(v),C.byref(g),False);assert_screen(g)
        before=blits.value
        lib.bw_view_draw(C.byref(v),C.byref(g),False)
        assert blits.value==before,'stationary frame wrote LCD'
    if DIALOG:
        # Firmware dialogs can replace every byte: recover from the expressions,
        # Drop pointers while inactive, then reacquire before any drawing.
        arena=(C.c_uint8*576)();C.memset(arena,0xa5,576)
        lib.bw_game_cache(C.byref(g),None)
        assert all(not e.bitmap for e in g.enemies)
        lib.bw_game_cache(C.byref(g),arena)
        lib.bw_view_draw(C.byref(v),C.byref(g),True);assert_screen(g)
    # An explicit two-pixel move and a jump wider than the sprite exercise
    # both exposed-strip and complete-old-box erasure paths.
    g.mode=1;g.beam_ms=0
    for distance in [2,60]:
        for e in g.enemies:
            if e.active:e.x=max(65,e.x-distance)
        lib.bw_view_draw(C.byref(v),C.byref(g),False);assert_screen(g)
    lib.bw_view_draw(C.byref(v),C.byref(g),True);assert_screen(g)
    # A replacement sprite may spawn underneath an existing beam. Its white
    # background must not punch holes in that overlay; expiry must repair it.
    e=g.enemies[0]
    if not e.active:
        assert lib.bw_generate(C.byref(g),C.byref(e));e.active=1
    e.x=180;g.beam_lane=0;g.beam_x=230;g.beam_ms=100
    lib.bw_view_draw(C.byref(v),C.byref(g),False);assert_screen(g)
    e.x-=2
    lib.bw_view_draw(C.byref(v),C.byref(g),False);assert_screen(g)
    g.beam_ms=0
    lib.bw_view_draw(C.byref(v),C.byref(g),False);assert_screen(g)
    print('PASS incremental LCD: 320 evolving frames, idle write suppression, two-pixel/jump erasure, beam and modal recovery')
    print(f'PASS BrainWise host ({"dialog" if DIALOG else "cached" if CACHED else "screen" if SCREEN else "expression"}): {count} generated questions, 21 live-board runs, exact math pixels, auto-zap/lock/pause')

def main():
    with tempfile.TemporaryDirectory(prefix='brainwise-host-') as tmp:
        so=Path(tmp)/'brain.so'
        subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror','-fPIC','-shared','-O2','-I'+str(APP),'-I'+str(APP.parents[1]/'os3k'),'-DBW_CACHE_BITMAPS='+str(int(CACHED)),'-DBW_DIALOG_CACHE='+str(int(DIALOG)),'-DBW_SCREEN_SPRITES='+str(int(SCREEN)),*[str(APP/n) for n in ['MathDefense.c','MathExpression.c','Pixels.c','MathDefenseDisplay.c','PracticeMenu.c','tests/LCD.c']],'-o',str(so)],check=True)
        run(library(so))
if __name__=='__main__':main()
