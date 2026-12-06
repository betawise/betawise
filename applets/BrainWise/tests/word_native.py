"""Shared target-ABI descriptions and word-game native test actions."""
FIELDS=['pool','input','enemies','count','related','source','length','error','cursor','round','cells','matches','eaten','revision','explosion_ms','used_words','group_index','group_name']
WIDTHS=dict(pool=264,input=11,enemies=9,count=1,related=1,source=1,length=1,error=1,cursor=1,round=1,cells=9,matches=2,eaten=2,revision=4,explosion_ms=6,used_words=4,group_index=2,group_name=41)
NAMES=['words_'+k for k in FIELDS]+['words_size']
VALUES=['offsetof(BWWordGame,'+k+')' for k in FIELDS]+['sizeof(BWWordGame)']
BUILTIN_GROUPS=[set(s.split()) for s in [
    'happy glad joyful merry cheerful','cold chilly icy frosty freezing',
    'quick fast rapid swift speedy','large big huge enormous gigantic',
    'quiet silent hushed noiseless soundless','brave bold daring fearless courageous']]


def vocabulary(w,hunter):
    """Check the authored lesson meanings independently of C game state."""
    if w['source'] in (1,3):return  # Original provider API is exercised natively.
    assert set(w['pool'][:w['count']])<=set.union(*BUILTIN_GROUPS)
    if hunter:
        family=next(group for group in BUILTIN_GROUPS if w['pool'][0] in group)
        assert all(bool(w['matches']>>i&1)==(w['pool'][w['cells'][i]] in family) for i in range(9))


def decode(raw,layout):
    w={k:int.from_bytes(raw[layout['words_'+k]:layout['words_'+k]+WIDTHS[k]],'big') for k in FIELDS if k not in ['pool','input','enemies','cells','explosion_ms','group_name']}
    def data(k):return raw[layout['words_'+k]:layout['words_'+k]+WIDTHS[k]]
    w['pool']=[data('pool')[i*11:(i+1)*11].split(b'\0')[0].decode('ascii') for i in range(24)]
    w['input']=data('input').split(b'\0')[0].decode('ascii')
    w['group_name']=data('group_name').split(b'\0')[0].decode('ascii')
    w['enemies']=[dict(zip(['word','column','active'],data('enemies')[i*3:(i+1)*3])) for i in range(3)]
    w['cells']=list(data('cells'))
    w['explosion_ms']=[int.from_bytes(data('explosion_ms')[i*2:i*2+2],'big') for i in range(3)]
    assert 4<=w['count']<=24 and 0<=w['length']<=10 and w['length']==len(w['input'])
    pool=w['pool'][:w['count']]
    assert not (w['used_words']>>w['count']) and w['used_words'].bit_count()<=11
    assert len(set(pool))==len(pool) and all((1<=len(x)<=3 and all(33<=ord(ch)<=126 for ch in x)) if w['source']==3 else (2<=len(x)<=10 and x.isascii() and x.isalpha() and x.islower()) for x in pool)
    live=[e for e in w['enemies'] if e['active']]
    assert all(e['active'] in (1,2) and e['word']<w['count'] and e['column']+len(pool[e['word']])<=37 for e in live)
    assert all(w['used_words']&(1<<e['word']) for e in live)
    live_words=[pool[e['word']] for e in live]
    assert len(set(live_words))==len(live_words)
    assert all(not a.startswith(b) for a in live_words for b in live_words if a!=b)
    assert all((e['active']==2 and 0<w['explosion_ms'][i]<=320)or(e['active']!=2 and w['explosion_ms'][i]==0) for i,e in enumerate(w['enemies']))
    return w


def checks(thesaurus=False,as3000=False):
    up,down,left,right,esc=('Cursor Up','Cursor Down','Cursor Left','Cursor Right','Esc') if as3000 else ('Up','Down','Left','Right','Escape')
    def keys(name,seq,expect,**kw):return dict(name=name,keys=seq,expect=expect,**kw)
    return [
        keys('Math Defender menu',[],dict(mode=0,activity=0,topic=0)),
        keys('Number Hunter menu',[up,right],dict(mode=0,activity=1,menu_row=0)),
        keys('word menu',[right,down],dict(mode=0,activity=2,topic=0)),
        keys('start Word Defense',['Enter'] if not as3000 else [],dict(mode=1,activity=2,lives=3,hits=0),**({'text':'\r'} if as3000 else {}),seed=7,word_expect=dict(source=0)),
        keys('highlight typed prefix',[],dict(mode=1,hits=0),word_prefix=True,word_expect=dict(length=1,error=0)),
        keys('ignore typo and flash target',[],dict(mode=1,misses=1),word_typo=True,word_flash=True,word_expect=dict(length=1)),
        keys('flash expires with prefix intact',[],dict(mode=1,misses=1,lock=0),word_expect=dict(length=1,error=0)),
        keys('complete word auto fires',[],dict(mode=1,hits=1,score=10),word_finish=True,word_unique=True,word_beam=not as3000,word_expect=dict(length=0,error=0)),
        *[keys(f'unique wave word {i}',[],dict(mode=1,hits=i,score=10*i),word_finish=True,word_unique=True) for i in range(2,11)],
        keys('single word boss',[],dict(mode=1,hits=10,boss=1)),
        keys('defeat single word boss',[],dict(mode=1,hits=11,score=210,boss=2),word_finish=True,word_beam=not as3000),
        keys('wave complete card',[],dict(mode=1,hits=11,score=210,lives=3,boss=4,wave=1),word_expect=dict(round=2)),
        keys('pause Word Defense',[esc],dict(mode=2)),
        keys('word refresh',[],dict(mode=2,hits=11),refresh=True),
        *([] if as3000 else [keys('word focus round trip',['Applets','Home','Enter','Applets','Home','Down','Enter'],dict(mode=2,activity=2,hits=11))]),
        keys('select Thesaurus',[esc,right],dict(mode=0,activity=2,topic=1)),
        keys('start optional Thesaurus',['Enter'] if not as3000 else [],dict(mode=1,hits=0),**({'text':'\r'} if as3000 else {}),seed=17,word_expect=dict(source=1 if thesaurus else 2)),
        keys('type optional-source word',[],dict(mode=1,hits=1),word_finish=True),
        keys('choose Word Hunter',[esc,esc,up,right,down],dict(mode=0,activity=3)),
        keys('start Word Hunter',['Enter'] if not as3000 else [],dict(mode=1,activity=3,lives=3,hits=0),**({'text':'\r'} if as3000 else {}),seed=21,word_expect=dict(round=1,source=1 if thesaurus else 2)),
        keys('collect synonym',[],dict(mode=1,hits=1,score=10),word_pick=True),
        keys('reject non-synonym',[],dict(mode=1,misses=1,lives=2),word_wrong=True,word_expect=dict(error=1)),
        keys('pause Word Hunter',[esc],dict(mode=2)),
        keys('hunter refresh',[],dict(mode=2,activity=3,hits=1,lives=2),refresh=True),
        keys('resume Hunter',['Space'] if not as3000 else [],dict(mode=1),**({'text':' '} if as3000 else {})),
        keys('second synonym',[],dict(mode=1,hits=2),word_pick=True),
        keys('complete synonym round',[],dict(mode=1,hits=3),word_pick=True,word_expect=dict(round=2,eaten=0)),
        keys('choose numeric key drill',[esc,esc,up,left,down,right,right,right],dict(mode=0,activity=2,topic=4)),
        keys('start numeric key drill',['Enter'] if not as3000 else [],dict(mode=1,activity=2,hits=0),**({'text':'\r'} if as3000 else {}),seed=31,word_expect=dict(source=3)),
        keys('type numeric key',[],dict(mode=1,hits=1,score=10),word_finish=True),
    ]
