#!/usr/bin/env python3
"""Independent Number Hunt arithmetic, board, controls and pixel acceptance."""
import sys
AS3000='--as3000' in sys.argv
COUNT=12 if AS3000 else 18
sys.argv.append('--dialog')
import check as base
from reference import expression,hunt_reference
from fractions import Fraction
import ctypes as C
from pathlib import Path
import subprocess
import tempfile
from PIL import Image
class Cell(C.Structure):
    _fields_=[('expression',C.c_char*24),('answer',C.c_uint16),('width',C.c_uint8),('height',C.c_uint8)]
class Hunt(C.Structure):
    _fields_=[('cells',C.POINTER(Cell)),('seed',C.c_uint32),('eaten',C.c_uint32),('target',C.c_uint16),('cursor',C.c_uint8),('round',C.c_uint8),('hop_ms',C.c_uint16),('chomp_ms',C.c_uint16),('origin',C.c_uint8),('facing',C.c_uint8),('chomp_cell',C.c_uint8),('feedback',C.c_uint8)]
def value(n):
    if n[0]=='num':return Fraction(int(n[1]))
    a=value(n[1])
    if n[0]=='group':return a
    if n[0]=='neg':return -a
    b=value(n[2])
    if n[0]=='+':return a+b
    if n[0]=='-':return a-b
    if n[0]=='*':return a*b
    if n[0]=='/':return a/b
    assert b.denominator==1
    return a**int(b)
def run(lib):
    for name,args in [('bw_hunt_start',[C.POINTER(Hunt),C.POINTER(base.Game),C.POINTER(C.c_uint8)]),('bw_hunt_cache',[C.POINTER(Hunt),C.POINTER(base.Game),C.POINTER(C.c_uint8)]),('bw_hunt_collect',[C.POINTER(Hunt),C.POINTER(base.Game)]),('bw_hunt_move',[C.POINTER(Hunt),C.POINTER(base.Game),C.c_int,C.c_int]),('bw_hunt_draw',[C.POINTER(Hunt),C.POINTER(base.Game)]),('bw_hunt_tick',[C.POINTER(Hunt),C.POINTER(base.Game),C.c_uint32])]:
        getattr(lib,name).argtypes=args;getattr(lib,name).restype=None
    arena=(C.c_uint8*912)();C.memset(arena,0xa5,912)
    storage=C.cast(C.byref(arena,8),C.POINTER(C.c_uint8))
    g=base.Game();h=Hunt();boards=0
    def cells():return [dict(expression=h.cells[i].expression.decode(),answer=h.cells[i].answer,width=h.cells[i].width,height=h.cells[i].height) for i in range(COUNT)]
    def assert_screen():
        if AS3000:return
        lib.bw_hunt_draw(C.byref(h),C.byref(g))
        state={k:getattr(g,k) for k in ['score','mode','lives']}
        hs={k:getattr(h,k) for k in ['target','cursor','round','eaten','hop_ms','chomp_ms','origin','facing','chomp_cell','feedback']}
        expected=hunt_reference(state,hs,cells())
        panel=(C.c_uint8*2112).in_dll(lib,'test_panel')
        actual=Image.new('1',(264,65))
        actual.putdata([bool(panel[y//8*264+x]>>(y%8)&1) if y<64 else False for y in range(65) for x in range(264)])
        assert actual.tobytes()==expected.tobytes()
    for topic in range(7):
        for level in range(3):
            for seed in range(1,49 if (topic,level)==(6,2) else 11):
                lib.bw_game_init(C.byref(g),seed);g.topic=topic;g.difficulty=level;g.activity=1
                lib.bw_hunt_start(C.byref(h),C.byref(g),storage);boards+=1
                original=cells()
                assert any(c['answer']==h.target for c in original)
                assert len({c['expression'] for c in original})==COUNT,(topic,level,seed,'duplicate expression')
                if topic==5:
                    matches=[c for c in original if c['answer']==h.target]
                    assert len(matches)>=2
                    if level==2:assert len(matches)>=4
                    if h.target==64 and level==2:assert {'2^6','4^3','8^2'} <= {c['expression'] for c in matches}
                if topic==6 and level==2:
                    matches=[c for c in original if c['answer']==h.target]
                    assert 3<=len(matches)<=6
                    assert any('^-' in c['expression'] for c in matches)
                    assert any('/' in c['expression'] for c in matches)
                    assert any('+' in c['expression'] for c in matches)
                    assert any('*' in c['expression'] and '^' not in c['expression'] for c in original)
                    if not AS3000:assert any(c['expression'].count('^')==2 for c in matches)
                for c in original:
                    assert value(expression(c['expression']))==c['answer']
                    assert c['width']<=33 and c['height']<=19
                    if AS3000:assert len(c['expression'])<=7
                if seed==1:assert_screen()
                first=next(i for i,c in enumerate(original) if c['answer']==h.target)
                h.cursor=first
                before=h.seed;lib.bw_hunt_collect(C.byref(h),C.byref(g))
                assert g.hits==1 and g.score==10*(level+1)
                if seed==1:
                    for phase in range(4):
                        assert_screen();lib.bw_hunt_tick(C.byref(h),C.byref(g),60)
                if h.seed==before:
                    assert h.eaten==1<<first
                    old=(h.seed,h.eaten,h.target,h.cursor,h.round)
                    lib.bw_hunt_cache(C.byref(h),C.byref(g),None);assert not h.cells
                    C.memset(storage,0x5a,COUNT*28)
                    lib.bw_hunt_cache(C.byref(h),C.byref(g),storage)
                    assert cells()==original and old==(h.seed,h.eaten,h.target,h.cursor,h.round)
                assert list(arena[:8])==[0xa5]*8 and list(arena[8+COUNT*28:])==[0xa5]*(912-8-COUNT*28)
    h.cursor=0;lib.bw_hunt_move(C.byref(h),C.byref(g),-1,0);assert h.cursor==0
    lib.bw_hunt_move(C.byref(h),C.byref(g),0,-1);assert h.cursor==0
    lib.bw_hunt_move(C.byref(h),C.byref(g),1,0);assert h.cursor==1
    lib.bw_hunt_move(C.byref(h),C.byref(g),0,1);assert h.cursor==(5 if AS3000 else 7)
    g.mode=2;old=h.cursor;lib.bw_hunt_move(C.byref(h),C.byref(g),1,0);assert h.cursor==old
    hits=g.hits;lib.bw_hunt_collect(C.byref(h),C.byref(g));assert g.hits==hits;assert_screen()
    g.mode=1;lib.bw_hunt_start(C.byref(h),C.byref(g),storage)
    while h.round==1:
        lib.bw_hunt_tick(C.byref(h),C.byref(g),240)
        if h.round!=1:break
        h.cursor=next(i for i,c in enumerate(cells()) if not h.eaten>>i&1 and c['answer']==h.target)
        lib.bw_hunt_collect(C.byref(h),C.byref(g))
    assert h.round==2 and h.eaten==0 and h.cursor==0;assert_screen()
    wrong=next(i for i,c in enumerate(cells()) if c['answer']!=h.target);h.cursor=wrong
    for lives in [2,1,0]:
        lib.bw_hunt_tick(C.byref(h),C.byref(g),240)
        lib.bw_hunt_collect(C.byref(h),C.byref(g));assert g.lives==lives
    assert g.mode==3 and g.misses==3;assert_screen()
    print(f'PASS Number Hunt {"AS3000 model" if AS3000 else "Neo"}: {boards} boards / {boards*COUNT} independently evaluated cells, grid bounds, scoring, round completion, loss, pause and cache reconstruction'+('' if AS3000 else ', exact pixels'))
with tempfile.TemporaryDirectory(prefix='hunt-host-') as tmp:
    so=Path(tmp)/'hunt.so'
    subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror','-fPIC','-shared','-O2','-I'+str(base.APP),'-I'+str(base.APP.parents[1]/'os3k'),'-DBW_DIALOG_CACHE=1','-DBW_CACHE_BITMAPS=0','-DBW_AS3000='+str(int(AS3000)),*[str(base.APP/n) for n in ['MathDefense.c','MathExpression.c','Pixels.c','MathDefenseDisplay.c','PracticeMenu.c','NumberHunt.c','tests/LCD.c']],'-o',str(so)],check=True)
    run(base.library(so))
    if '--exhausted' in sys.argv:
        wrapper=Path(tmp)/'exhausted.c'
        wrapper.write_text('#include "MathDefense.h"\nunsigned forced_calls;\nbool __wrap_bw_generate(BWGame *g,BWEnemy *e){(void)g;(void)e;++forced_calls;return false;}\n')
        fallback=Path(tmp)/'fallback.so'
        subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-fPIC','-shared','-O2','-I'+str(base.APP),'-I'+str(base.APP.parents[1]/'os3k'),'-DBW_DIALOG_CACHE=1','-DBW_CACHE_BITMAPS=0','-DBW_AS3000='+str(int(AS3000)),*[str(base.APP/n) for n in ['MathDefense.c','MathExpression.c','Pixels.c','MathDefenseDisplay.c','PracticeMenu.c','NumberHunt.c','tests/LCD.c']],str(wrapper),'-Wl,--wrap=bw_generate','-o',str(fallback)],check=True)
        forced=base.library(fallback);run(forced);assert C.c_uint.in_dll(forced,'forced_calls').value>0
        print('PASS deterministic unique boards after forced random-generation exhaustion')
