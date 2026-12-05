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
    _fields_=[('expression',C.c_char*48),('answer',C.c_char*5),('x',C.c_uint16),('width',C.c_uint16),('height',C.c_uint16),('active',C.c_uint8)]+([('bitmap',C.c_uint8*144)] if CACHED else [('bitmap',C.POINTER(C.c_uint8))] if DIALOG else [])
class Game(C.Structure):
    _fields_=[(k,C.c_uint32) for k in ['magic','random','score','hits','misses','elapsed','motion','spawn','lock']]+[('enemies',Enemy*4),('input',C.c_char*5)]+[(k,C.c_uint8) for k in ['mode','topic','difficulty','menu_row','lives','lanes','input_length','beam_lane','activity']]+[('beam_x',C.c_uint16),('beam_ms',C.c_uint16)]
class Canvas(C.Structure):
    _fields_=[('bits',C.POINTER(C.c_uint8)),('width',C.c_uint16),('height',C.c_uint16),('x',C.c_int16),('y',C.c_int16)]
class Box(C.Structure):
    _fields_=[(k,C.c_uint16) for k in ['x','y','width','height']]+[('active',C.c_uint8)]
class View(C.Structure):
    _fields_=[('previous',Box*4),('score',C.c_uint32),('input',C.c_char*5)]+[(k,C.c_uint8) for k in ['initialized','mode','lanes','lives','locked','beam_lane','beam_active']]+[('beam_x',C.c_uint16)]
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
    cases={'2^3^2':512,'(2^3)^2':64,'(2^3)^4':4096,'3/4+1/2':Fraction(5,4),'1/2*6':3,'-2^2':-4,'(-2)^2':4,'9-3-2':4,'8/2/2':2,'2+3*4':14,'(2+3)*4':20,'0/4':0,'2^0':1,'12/(2+4)':2}
    for s,want in cases.items():
        assert lib.bw_parse(C.byref(m),s.encode()),s
        n=m.nodes[m.root];assert Fraction(n.numerator,n.denominator)==want,s
    for s in ['', '2+', '1/0', '0^0','2^-1','2^13','2**3','(2+3','2+3)','x','1000001','999999*999999','1/(1-1)','('*14+'1'+')'*14,'1+'*25+'1']:
        assert not lib.bw_parse(C.byref(m),s.encode()),s
    # Independent, hand-positioned 5x7 and 3x5 glyph fixtures. Not produced by renderer.
    normal={'*':['00000','10001','01010','00100','01010','10001','00000'], '2':['01110','10001','00001','00010','00100','01000','11111'], '3':['11110','00001','00001','01110','00001','00001','11110'], '4':['00010','00110','01010','10010','11111','00010','00010']}
    tiny={'2':['111','001','111','100','111'],'3':['111','001','111','001','111']}
    def pixels(shapes,lines):
        result=set()
        for ch,x,y,small in shapes:
            for dy,row in enumerate((tiny if small else normal)[ch]):
                for dx,b in enumerate(row):
                    if b=='1':result.add((x+dx,y+dy))
        for x,y,w in lines:result.update((xx,y) for xx in range(x,x+w))
        return result
    fixtures=[('2^3^2',[("2",0,8,False),("3",6,4,True),("2",10,0,True)],[],(13,15)),('3/4',[("3",2,0,False),("4",2,12,False)],[(0,9,9)],(9,19))]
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
    lib.bw_practice_move(C.byref(menu),-1);assert menu.topic==0
    for _ in range(9):lib.bw_practice_move(C.byref(menu),1)
    assert menu.topic==6
    for _ in range(5):lib.bw_game_arrow(C.byref(menu),1)
    assert menu.difficulty==2 and menu.topic==6
    lib.bw_practice_tab(C.byref(menu));assert menu.menu_row==2
    lib.bw_practice_tab(C.byref(menu));assert menu.menu_row==3
    lib.bw_practice_tab(C.byref(menu));assert menu.menu_row==0
    lib.bw_game_arrow(C.byref(menu),1);assert menu.activity==1
    lib.bw_game_arrow(C.byref(menu),-1);assert menu.activity==0
    lib.bw_practice_tab(C.byref(menu));assert menu.menu_row==1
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
                active=[e.answer for e in g.enemies if e.active]
                for j,a in enumerate(active):
                    for b in active[j+1:]:assert not lib.bw_answers_conflict(a,b)
                if g.mode==3:lib.bw_game_start(C.byref(g))
    g=Game();lib.bw_game_init(C.byref(g),1);lib.bw_game_start(C.byref(g))
    answer=bytes(g.enemies[0].answer)
    for c in answer:lib.bw_game_char(C.byref(g),bytes([c]))
    assert g.hits==1 and g.score==10 and not g.enemies[0].active and g.input_length==0
    lib.bw_game_char(C.byref(g),b'9');assert g.misses==1 and g.lock==550
    lib.bw_game_char(C.byref(g),b'9');assert g.misses==1
    lib.bw_game_tick(C.byref(g),250);assert g.lock==300
    lib.bw_game_pause(C.byref(g));old=bytes(g);lib.bw_game_tick(C.byref(g),100000);assert bytes(g)==old
    lib.bw_game_char(C.byref(g),b' ');assert g.mode==1
    lib.bw_game_char(C.byref(g),b'\x1b');assert g.mode==2
    lib.bw_game_char(C.byref(g),b'\x1b');assert g.mode==0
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
    g=Game();v=View();lib.bw_game_init(C.byref(g),42);lib.bw_view_reset(C.byref(v))
    lib.bw_view_draw(C.byref(v),C.byref(g),False);assert_screen(g)
    g.topic=6;g.difficulty=2;lib.bw_game_start(C.byref(g))
    for frame in range(320):
        if frame in [80,160]:
            lib.bw_game_char(C.byref(g),b' ')
        if frame in [83,163]:lib.bw_game_char(C.byref(g),b' ')
        if frame in [100,200]:
            e=next((e for e in g.enemies if e.active),None)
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
