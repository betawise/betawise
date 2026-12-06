#!/usr/bin/env python3
"""Word targeting, correction, vocabulary bounds, synonym boards and exact pixels."""
import ctypes as C
from pathlib import Path
import subprocess
import tempfile
import sys
import string
from PIL import Image,ImageChops
sys.argv.append('--dialog')
import check as base
from word_reference import pixels,rows
from word_native import vocabulary

FIELDS=['count','related','source','length','error','cursor','round']
class Enemy(C.Structure):
    _fields_=[(k,C.c_uint8) for k in ['word','column','active']]
class Words(C.Structure):
    _fields_=[('pool',(C.c_char*11)*24),('input',C.c_char*11),('enemies',Enemy*3)]+[(k,C.c_uint8) for k in FIELDS]+[('cells',C.c_uint8*9),('matches',C.c_uint16),('eaten',C.c_uint16),('revision',C.c_uint32),('explosion_ms',C.c_uint16*3),('used_words',C.c_uint32),('group_index',C.c_uint16),('group_name',C.c_char*41)]


def snapshot(w):
    return dict(group_name=w.group_name.decode(),used_words=w.used_words,group_index=w.group_index,pool=[bytes(s).split(b'\0')[0].decode() for s in w.pool],input=w.input.decode(),enemies=[{k:getattr(e,k) for k in ['word','column','active']} for e in w.enemies],explosion_ms=list(w.explosion_ms),cells=list(w.cells),matches=w.matches,eaten=w.eaten,**{k:getattr(w,k) for k in FIELDS})


def run(lib):
    g=base.Game();w=Words();canvas_bits=(C.c_uint8*2112)();canvas=base.Canvas(canvas_bits,264,64,0,0)
    for name,args,result in [('bw_words_start',[C.POINTER(Words),C.POINTER(base.Game)],None),('bw_words_tick',[C.POINTER(Words),C.POINTER(base.Game),C.c_uint32],None),('bw_words_char',[C.POINTER(Words),C.POINTER(base.Game),C.c_char],None),('bw_words_move',[C.POINTER(Words),C.POINTER(base.Game),C.c_int,C.c_int],None),('bw_words_render',[C.POINTER(Words),C.POINTER(base.Game),C.POINTER(base.Canvas)],None),('bw_words_rows',[C.POINTER(Words),C.POINTER(base.Game),C.c_void_p],None),('bw_words_add',[C.POINTER(Words),C.c_char_p,C.c_uint],C.c_bool)]:
        f=getattr(lib,name);f.argtypes=args;f.restype=result
    def char(text):
        for ch in text:lib.bw_words_char(C.byref(w),C.byref(g),ch.encode())
    lib.bw_words_effect_deadline.argtypes=[C.POINTER(Words),C.POINTER(base.Game)]
    lib.bw_words_effect_deadline.restype=C.c_uint
    def screen():
        state=snapshot(w);game={k:getattr(g,k) for k in ['activity','lives','score','mode','wave','beam_ms','beam_lane','beam_x','lock','boss','boss_ms','difficulty','topic']}
        vocabulary(state,g.activity==3)
        if w.source==1:assert set(state['pool'][:w.related])<=set('happy glad joyful merry cheerful'.split())
        lib.bw_words_render(C.byref(w),C.byref(g),C.byref(canvas))
        want=pixels(state,game)
        # Unpack vertical LCD bytes through Pillow, independently of the C
        # painter and without millions of slow per-pixel Python calls.
        vertical=Image.frombytes('1',(8,2112),bytes(canvas_bits),'raw','1;R')
        actual=Image.new('1',(264,64))
        for band in range(8):actual.paste(vertical.crop((0,band*264,8,(band+1)*264)).transpose(Image.Transpose.TRANSPOSE),(0,band*8))
        assert not ImageChops.logical_xor(actual,want.crop((0,0,264,64))).getbbox(),(game,state)
        text=C.create_string_buffer(160);lib.bw_words_rows(C.byref(w),C.byref(g),text)
        actual='\n'.join(text.raw[i*40:(i+1)*40].decode() for i in range(4))
        assert actual==rows(state,game)
    cases=0
    for provider in [0,1,2,3]:
        C.c_uint.in_dll(lib,'test_word_provider').value=provider
        for activity in [2,3]:
            for level in range(3):
                for seed in range(1,11):
                    lib.bw_game_init(C.byref(g),seed);g.activity=activity;g.difficulty=level;g.topic=1
                    lib.bw_words_start(C.byref(w),C.byref(g));cases+=1
                    assert w.source==(1 if provider==1 else 2)
                    pool=snapshot(w)['pool'][:w.count]
                    assert len(set(pool))==w.count and all(2<=len(s)<=10 and s.isascii() and s.isalpha() and s.islower() for s in pool)
                    screen()
                    if activity==2:
                        for _ in range(70):
                            lib.bw_words_tick(C.byref(w),C.byref(g),100)
                            live=[pool[e.word] for e in w.enemies if e.active==1]
                            assert len(set(live))==len(live) and len({text[0] for text in live})==len(live)
                            for a in live:
                                for b in live:
                                    if a!=b:assert not a.startswith(b)
                        screen()
                        e=next(e for e in w.enemies if e.active==1);word=pool[e.word];old=g.hits
                        char(word[:1]);assert w.length==1;screen()
                        char('z' if not word.startswith(word[:1]+'z') else 'x');assert w.error and w.length==1 and w.input.decode()==word[:1] and g.lock==360;screen()
                        if seed==1:
                            for pulse in range(6):
                                lib.bw_words_tick(C.byref(w),C.byref(g),60);screen()
                                assert g.lock==360-(pulse+1)*60 and w.input.decode()==word[:1]
                            assert not w.error and not g.lock
                        char(word[1:]);assert g.hits==old+1 and w.length==0 and g.beam_ms==160;screen()
                        before=bytes(w);char('\x1b');lib.bw_words_tick(C.byref(w),C.byref(g),1500);assert g.mode==2;screen()
                        char(' ');assert g.mode==1
                        for _ in range(2000):
                            lib.bw_words_tick(C.byref(w),C.byref(g),250)
                            if g.mode==3:break
                        assert g.mode==3 and not g.lives;screen();char('\r');assert g.mode==1 and g.lives==3
                    else:
                        assert w.matches.bit_count()==3 and len(set(w.cells))==9
                        right=next(i for i in range(9) if w.matches>>i&1);wrong=next(i for i in range(9) if not w.matches>>i&1)
                        w.cursor=wrong;char(' ');assert g.lives==2 and w.error;screen()
                        w.cursor=right;char(' ');assert g.hits==1 and w.eaten>>right&1;screen()
                        char(' ');assert g.hits==1
                        for i in range(9):
                            if w.matches>>i&1 and not w.eaten>>i&1:w.cursor=i;char(' ')
                            if w.round==2:break
                        assert w.round==2 and w.eaten==0 and g.hits==3;screen()
                        for _ in range(2):
                            w.cursor=next(i for i in range(9) if not w.matches>>i&1);char(' ')
                        assert g.mode==3 and not g.lives;screen()
    # Normalization fails closed on phrases, punctuation, long/non-ASCII data.
    w=Words()
    assert lib.bw_words_add(C.byref(w),b'Happy',5)
    for text in [b'happy',b'a',b'elevenchars',b'two words',b"can't",b'caf\xe9']:
        assert not lib.bw_words_add(C.byref(w),text,len(text))
    # Prefix pairs must remain safe even when a source offers both. A source
    # with only one initial may still fill lanes using distinct full words.
    for word_list in [[b'at',b'atom',b'boat',b'cat',b'dog'],[b'happy',b'huge',b'hushed',b'heart']]:
        lib.bw_game_init(C.byref(g),3);g.activity=2;g.mode=1;g.lives=3;w=Words()
        for word in word_list:assert lib.bw_words_add(C.byref(w),word,len(word))
        for _ in range(6):lib.bw_words_tick(C.byref(w),C.byref(g),2000)
        live=[bytes(w.pool[e.word]).split(b'\0')[0] for e in w.enemies if e.active==1]
        assert len(live)>=2
        assert all(not a.startswith(b) for a in live for b in live if a!=b)
    # Ten distinct regular words lead to a single-word boss.
    C.c_uint.in_dll(lib,'test_word_provider').value=0
    lib.bw_game_init(C.byref(g),7);g.activity=2;lib.bw_words_start(C.byref(w),C.byref(g))
    while g.hits<10:
        live=next((e for e in w.enemies if e.active==1),None)
        if live is None:lib.bw_words_tick(C.byref(w),C.byref(g),1000);continue
        char(bytes(w.pool[live.word]).split(b'\0')[0].decode().upper())
    assert g.wave==0 and g.boss==0 and g.score==100
    lib.bw_words_tick(C.byref(w),C.byref(g),320)
    assert g.boss==1
    boss=next(e for e in w.enemies if e.active==1);text=bytes(w.pool[boss.word]).split(b'\0')[0].decode()
    screen();char(text[:2]);screen();char('z');screen();char(text[2:])
    assert g.hits==11 and g.score==210 and g.boss==2
    for _ in range(4):
        screen();lib.bw_words_tick(C.byref(w),C.byref(g),80)
    assert g.wave==1 and w.round==2 and g.boss==4
    screen();char('\r');assert g.boss==0
    lib.bw_words_start(C.byref(w),C.byref(g));char('z');assert w.error and not w.input and not w.length and g.lock==360;screen()
    char('\b');assert not w.error and not w.length;screen()
    C.c_uint.in_dll(lib,'test_word_provider').value=4
    lib.bw_game_init(C.byref(g),5);g.activity=3;g.topic=1
    lib.bw_words_start(C.byref(w),C.byref(g))
    assert w.source==2 and w.round==1 and w.matches.bit_count()==3
    screen()
    # A defeated word remains visible, frozen, and untargetable throughout
    # the same four 80 ms burst frames used by Math Defender.
    lib.bw_game_init(C.byref(g),7);g.activity=2;lib.bw_words_start(C.byref(w),C.byref(g))
    lane=next(i for i,e in enumerate(w.enemies) if e.active==1)
    target=bytes(w.pool[w.enemies[lane].word]).split(b'\0')[0].decode();column=w.enemies[lane].column
    char(target);assert w.enemies[lane].active==2 and w.explosion_ms[lane]==320 and g.beam_ms==160;screen()
    char(target[0]);assert g.hits==1 and not w.length
    for phase in range(1,5):
        lib.bw_words_tick(C.byref(w),C.byref(g),80)
        assert w.explosion_ms[lane]==320-phase*80 and w.enemies[lane].column==column
        assert w.enemies[lane].active==(2 if phase<4 else 0)
        screen()
    # Every flash boundary requests a foreground wake; partial good input
    # during an error pulse is accepted without canceling the pulse train.
    lib.bw_words_start(C.byref(w),C.byref(g));target=bytes(w.pool[next(e for e in w.enemies if e.active==1).word]).split(b'\0')[0].decode()
    char(target[0]);char('z');revision=w.revision
    lib.bw_words_tick(C.byref(w),C.byref(g),59);assert w.revision==revision
    lib.bw_words_tick(C.byref(w),C.byref(g),1);assert w.revision>revision and g.lock==300;screen()
    if len(target)>2:
        char(target[1]);assert w.length==2 and g.lock==300;screen()
    lib.bw_words_start(C.byref(w),C.byref(g))
    for _ in range(4):lib.bw_words_tick(C.byref(w),C.byref(g),2000)
    assert sum(e.active==1 for e in w.enemies)==3
    for e in w.enemies:
        char(bytes(w.pool[e.word]).split(b'\0')[0].decode())
    assert g.hits==3 and all(e.active==2 for e in w.enemies);screen()
    assert lib.bw_words_effect_deadline(C.byref(w),C.byref(g))==80
    lib.bw_words_tick(C.byref(w),C.byref(g),79)
    assert lib.bw_words_effect_deadline(C.byref(w),C.byref(g))==1
    lib.bw_words_tick(C.byref(w),C.byref(g),1);screen()
    for _ in range(3):lib.bw_words_tick(C.byref(w),C.byref(g),80);screen()
    assert g.lives==3 and all(not e.active for e in w.enemies)
    # A wave consumes a finite bag, including missed words. Small Thesaurus
    # groups finish early; normal bags stop at ten without resetting progress.
    for provider,miss_first in [(0,False),(1,False),(0,True)]:
        C.c_uint.in_dll(lib,'test_word_provider').value=provider
        lib.bw_game_init(C.byref(g),13);g.activity=2;g.topic=int(provider==1)
        lib.bw_words_start(C.byref(w),C.byref(g));budget=min(10,w.count);boss_count=0
        first_group=w.group_index;seen=set();g.score=17;g.misses=3
        if miss_first:
            e=next(e for e in w.enemies if e.active==1)
            seen.add(bytes(w.pool[e.word]).split(b'\0')[0]);e.column=0
            lib.bw_words_tick(C.byref(w),C.byref(g),1000);assert g.lives==2
        for _ in range(3000):
            if w.round==2:break
            live=next((e for e in w.enemies if e.active==1),None)
            if live is not None:
                text=bytes(w.pool[live.word]).split(b'\0')[0]
                assert text not in seen,('repeated within wave',text)
                seen.add(text);boss_count+=int(g.boss==1);char(text.decode())
            else:lib.bw_words_tick(C.byref(w),C.byref(g),100)
        assert w.round==2 and len(seen)==budget+boss_count and g.hits==budget+boss_count-int(miss_first)
        assert g.score==17+10*g.hits+100*boss_count and g.misses==3 and g.lives==3-int(miss_first)
        assert g.wave==1 and g.boss==4 and not g.wave_hits and not w.used_words
        if not provider:assert w.group_index!=first_group
        screen()
    # Prefix-conflicting words can follow one another but cannot be recycled
    # to keep a short wave alive. Pace caps do not cap the actual wave counter.
    lib.bw_game_init(C.byref(g),3);g.activity=2;g.mode=1;g.lives=3;g.wave=8
    w=Words();w.round=9;w.group_index=65535
    for text in [b'at',b'atom',b'bat',b'batch']:assert lib.bw_words_add(C.byref(w),text,len(text))
    seen=set()
    for _ in range(1500):
        if w.round==10:break
        live=next((e for e in w.enemies if e.active==1),None)
        if live is not None:
            text=bytes(w.pool[live.word]).split(b'\0')[0];assert text not in seen
            seen.add(text);boss_count+=int(g.boss==1);char(text.decode())
        else:lib.bw_words_tick(C.byref(w),C.byref(g),100)
    assert len(seen)==4 and w.round==10 and g.wave==8 and g.hits==4 and g.boss==4
    # Key drills exercise exact case and every printable punctuation glyph.
    alphabets=lambda kind,level:[('asdfjkl;' if level==0 else 'asdfghjkl;'),(string.ascii_lowercase if level==0 else string.ascii_letters),string.digits,string.punctuation,string.ascii_letters+string.digits+string.punctuation][kind]
    key_cases=0
    for topic in range(2,7):
        for level in range(3):
            for seed in range(1,9):
                lib.bw_game_init(C.byref(g),seed);g.activity=2;g.topic=topic;g.difficulty=level
                lib.bw_words_start(C.byref(w),C.byref(g));key_cases+=1
                pool=snapshot(w)['pool'][:w.count];allowed=set(alphabets(topic-2,level))
                assert w.source==3 and w.count==min(24,len(allowed)**(level+1))
                assert len(set(pool))==w.count and all(len(text)==level+1 and set(text)<=allowed for text in pool)
                lane=next(i for i,e in enumerate(w.enemies) if e.active==1);target=pool[w.enemies[lane].word]
                wrong=next(ch for ch in string.printable[10:94] if 33<=ord(ch)<=126 and not target.startswith(ch))
                char(wrong);assert not w.length and not g.hits;screen()
                char(target);assert g.hits==1 and not w.length;screen()
    # The lane generator is seeded and reproducible, with all lanes available
    # to fast typists even when every preceding target was destroyed quickly.
    lanes=set();lib.bw_game_init(C.byref(g),123);g.activity=2;g.topic=4
    lib.bw_words_start(C.byref(w),C.byref(g))
    for _ in range(2000):
        if g.hits>=30:break
        if g.boss==4:char('\r');continue
        lane=next((i for i,e in enumerate(w.enemies) if e.active==1),None)
        if lane is None:lib.bw_words_tick(C.byref(w),C.byref(g),100);continue
        lanes.add(lane);char(bytes(w.pool[w.enemies[lane].word]).split(b'\0')[0].decode())
    assert lanes=={0,1,2} and g.hits==30
    # Boss timeouts preserve the match and show the upcoming group before
    # gameplay resumes. Short source groups never require a recycled boss.
    lib.bw_game_init(C.byref(g),7);g.activity=2;lib.bw_words_start(C.byref(w),C.byref(g))
    for _ in range(3000):
        if g.boss==1:break
        lane=next((i for i,e in enumerate(w.enemies) if e.active==1),None)
        if lane is None:lib.bw_words_tick(C.byref(w),C.byref(g),100);continue
        char(bytes(w.pool[w.enemies[lane].word]).split(b'\0')[0].decode())
    assert g.boss==1 and g.hits==10;screen()
    for _ in range(120):lib.bw_words_tick(C.byref(w),C.byref(g),100)
    assert g.boss==4 and w.round==2 and g.lives==2 and g.hits==10;screen()
    char('ignored');assert not w.length and g.boss==4
    lib.bw_words_tick(C.byref(w),C.byref(g),1499);assert g.boss==4;screen()
    lib.bw_words_tick(C.byref(w),C.byref(g),1);assert not g.boss and g.lives==2;screen()
    # Borrowed-cache bounds, cache hits and reconstruction after invalidation.
    arena=(C.c_uint8*912)(*([0xa5]*912));start=C.cast(C.byref(arena,8),C.POINTER(C.c_uint8))
    lib.bw_render_bind.argtypes=[C.POINTER(C.c_uint8)];lib.bw_render_bind(start)
    lib.bw_boss_cache_begin.argtypes=[C.c_char_p,C.c_uint,C.POINTER(C.c_bool)]
    lib.bw_boss_cache_begin.restype=C.POINTER(C.c_uint8)
    build=C.c_bool();cache=lib.bw_boss_cache_begin(b'cache fixture',0,C.byref(build));assert build.value
    # Maximum-size source; test the in-place result against independent bits.
    source=bytes((i*37+19)%256 for i in range(144))
    for i,value in enumerate(source):cache[i]=value
    lib.bw_boss_cache_expand(48,24,2)
    for y in range(48):
        for x in range(96):
            assert bool(cache[y//8*96+x]&(1<<(y%8)))==bool(source[(y//2)//8*48+x//2]&(1<<((y//2)%8)))
    image=bytes(cache[:576]);lib.bw_boss_cache_begin(b'cache fixture',0,C.byref(build))
    assert not build.value and bytes(cache[:576])==image
    assert bytes(arena[:8])==bytes([0xa5]*8) and bytes(arena[904:])==bytes([0xa5]*8)
    assert bytes(arena[640:904])==bytes([0xa5]*264), 'boss cache overwrote drawing band'
    lib.bw_render_bind(start);lib.bw_boss_cache_begin(b'cache fixture',0,C.byref(build));assert build.value
    print('PASS borrowed rendering: 896-byte bounds, independent 2x pixels, cache hit and rebind invalidation')
    print(f'PASS key practice: {key_cases} source/level/seed cases, exact-case singles/pairs/triples, all spawn lanes, boss timeout and wave-card deadlines')
    print(f'PASS word games: {cases} provider/activity/level/seed cases; exact Neo pixels and AS3000 rows; correction, prefix safety, loss/retry, synonym rounds and fallback')


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='brainwise-word-host-') as tmp:
        so=Path(tmp)/'words.so'
        sources=['MathDefense.c','MathExpression.c','Pixels.c','MathDefenseDisplay.c','PracticeMenu.c','WordGames.c','tests/WordSourceStub.c','tests/LCD.c']
        subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror','-fPIC','-shared','-O2','-I'+str(base.APP),'-I'+str(base.APP.parents[1]/'os3k'),'-DBW_DIALOG_CACHE=1','-DBW_CACHE_BITMAPS=0',*[str(base.APP/s) for s in sources],'-o',str(so)],check=True)
        run(base.library(so))
