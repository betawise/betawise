"""Offline, approximate section placement experiment. Never modifies build artifacts."""
import bisect, collections, hashlib, json, pathlib, re, sys, time
import numpy as np
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
from elf_reader import Image, GOT_OFFSETS, R_68K_PC16
import pc_islands
P = ROOT / 'applets/MicroPython/build/extra/MicroPython.elf'
im = Image(P)
from elftools.elf.elffile import ELFFile
with P.open('rb') as f:
    elf = ELFFile(f); sec = elf.get_section_by_name('.rom'); raw = sec.data(); origin = sec['sh_addr']
def word(a): return int.from_bytes(raw[a-origin:a-origin+2], 'big')
# Parse allocated input sections only, after the output .rom declaration.
text = pathlib.Path(str(P)+'.map').read_text().split('\n.rom ',1)[1].split('\n.ram ',1)[0]
pat = re.compile(r'^ (\.[\w.$-]+)\s+(?:\n\s*)?0x([0-9a-f]+)\s+0x([0-9a-f]+)\s+([^\n]+)',re.M)
sections=[]; islands={}
for m in pat.finditer(text):
    name,a,n,provider=m.groups(); a,n=int(a,16),int(n,16)
    if not n or not origin <= a < origin+len(raw): continue
    if name.startswith('.bw_pc_island_'):
        assert n==4; islands[a]=name[1:]; continue
    if name.startswith(('.text','.rodata')):
        sections.append(dict(name=name,start=a,size=n,provider=provider.strip()))
# GNU ld can report pre-merge string input sizes overlapping subsequent inputs.
# Retain only each contribution's actual nonoverlapping address extent.
sections.sort(key=lambda s:(s['start'], s['name'].startswith('.text')))
for a,b in zip(sections,sections[1:]):
    a['size']=min(a['size'],b['start']-a['start'])
sections=[s for s in sections if s['size']]
assert all(a['start']+a['size']<=b['start'] for a,b in zip(sections,sections[1:]))
starts=[s['start'] for s in sections]
def owner(a):
    j=bisect.bisect_right(starts,a)-1
    return j if j>=0 and a<starts[j]+sections[j]['size'] else -1
rels={r.offset:r for r in im.relocations}
island_target={a:rels[a+2].target for a in islands}
def final_target(a):
    seen=set()
    while a in island_target:
        assert a not in seen;seen.add(a);a=island_target[a]
    return a
labels={s.value+2:s.name for s in im.symbols if s.name.startswith('__bw_call_') and not s.name.endswith('__ea')}
labels.update({s.value:s.name for s in im.symbols if s.name.startswith('__bw_call_') and s.name.endswith('__ea')})
calls=[];hard=[]; other_slots=set(); original_slots=set()
for r in im.relocations:
    if r.kind in GOT_OFFSETS: original_slots.add(r.target)
    a=owner(r.offset)
    if a<0: continue
    generated=r.offset in labels
    branch=r.kind==R_68K_PC16 and word(r.offset-2) in (0x6100,0x6000)
    # A GOT load followed by JSR/JMP is an eligible call, as opposed to address formation.
    gotcall=r.kind in GOT_OFFSETS and (word(r.offset+2)&0xfff8) in (0x4e90,0x4ed0)
    if generated and (branch or gotcall):
        target=final_target(r.target);b=owner(target)
        assert b>=0,(r.offset,target)
        calls.append(dict(a=a,b=b,off=r.offset-starts[a],toff=target-starts[b],target=target,oldgot=gotcall,label=labels[r.offset]))
    elif r.kind in GOT_OFFSETS:
        other_slots.add(r.target)
    elif r.kind == 5 and owner(r.target)>=0:
        hard.append((a,owner(r.target),r.offset-starts[a],r.target-starts[owner(r.target)],r.kind))
# Assert every retained GOT use is classified; islands are separate and removed from model.
assert sum(c['oldgot'] for c in calls)+sum(r.kind in GOT_OFFSETS and not (r.offset in labels and (word(r.offset+2)&0xfff8) in (0x4e90,0x4ed0)) for r in im.relocations)==len([r for r in im.relocations if r.kind in GOT_OFFSETS])
# Recover alignment from retained canonical objects; use the maximum for duplicate names.
alignment=collections.defaultdict(lambda:2)
for directory in [ROOT/'applets/MicroPython/build/extra',ROOT/'os3k/build',ROOT/'os3k/compiler-rt/build']:
    for obj in directory.rglob('*.o'):
        with obj.open('rb') as stream:
            objelf=ELFFile(stream)
            for inputsec in objelf.iter_sections():
                if inputsec.name.startswith(('.text','.rodata')):
                    alignment[inputsec.name]=max(alignment[inputsec.name],inputsec['sh_addralign'])
assert max(alignment.values())<=4
align4=np.array([alignment[s['name']]==4 for s in sections])
N=len(sections); sizes=np.array([s['size'] for s in sections]); aa=np.array([c['a'] for c in calls]);bb=np.array([c['b'] for c in calls]);off=np.array([c['off'] for c in calls]);toff=np.array([c['toff'] for c in calls]);old=np.array([c['oldgot'] for c in calls]);targets=np.array([c['target'] for c in calls]); uniq,ti=np.unique(targets,return_inverse=True);protected=np.isin(uniq,list(other_slots)); h=np.array(hard,dtype=int)
oldrom=im.values['__os3k_rom_size'];oldram=im.values['__os3k_ram_size'];oldgot=im.values['__os3k_got_size']
old_call_got=sum(old); old_island_bytes=4*len(islands)
# Pack each input section on an even boundary; fixed entry stays first.
assert sections[0]['name']=='.text.Os3kEntry'
base_order=list(range(N)); pinned=0

def evaluate(order,margin=512,details=False):
    ix=np.array(order); aligned=(sizes[ix]+1)//2*2; bases=np.empty(N,dtype=int);bases[ix]=np.cumsum(np.r_[origin,aligned[:-1]])
    # Evaluate exact input alignment when producing the final estimates.
    if details:
        for at in np.flatnonzero(align4[ix]):
            extra=(-int(bases[ix[at]]))%4
            bases[ix[at:]]+=extra
    distance=bases[bb]+toff-bases[aa]-off
    far=(distance < -32768+margin)|(distance>32767-margin)
    slotcounts=np.bincount(ti,weights=far,minlength=len(uniq)); retained=(slotcounts>0)|protected
    removed=len(original_slots)-len(other_slots|set(uniq[retained]))
    delta_calls=2*(int(sum(far))-int(old_call_got))
    padding=int(sum(aligned)-sum(sizes))
    # Existing input padding is removed, all existing islands are removed.
    original_span=sections[-1]['start']+sections[-1]['size']-origin
    packing=int(bases[ix[-1]]+aligned[-1]-origin)-original_span
    rom=oldrom+packing+delta_calls-4*removed
    ram=oldram-4*removed
    hd=bases[h[:,1]]+h[:,3]-bases[h[:,0]]-h[:,2]
    limits=np.where(h[:,4]==4,127,32767)
    bad=(hd < -limits-1+np.where(h[:,0]!=h[:,1],margin,0))|(hd>limits-np.where(h[:,0]!=h[:,1],margin,0))
    # Penalize unsupported PC-relative references. Within-section references retain offsets.
    # A larger call-search guard does not redefine the safety guard for unchanged
    # PC-relative instructions, which cannot fall back to GOT.
    bad=((hd < -32768+512)|(hd>32767-512)) & (h[:,0]!=h[:,1])
    score=(ram-oldram)*4+(rom-oldrom)+int(sum(bad))*100000
    if details:return dict(rom=int(rom),ram=int(ram),got=int(oldgot-4*removed),far_calls=int(sum(far)),direct_calls=int(sum(~far)),hard_overflows=int(sum(bad)),score=int(score),bases=bases,far=far,packing_delta=packing,padding=padding)
    return score

# Deterministic stochastic local search; both improvements and bounded uphill moves.
rng=np.random.default_rng(20261129)
best=base_order.copy(); bestscore=evaluate(best); summaries=[]; t=time.monotonic()
# Weighted affinity gives a second starting layout, including hard PC-relative dependencies.
adj=[collections.Counter() for _ in sections]
for a,b in zip(aa,bb):
    if a!=b:adj[a][int(b)]+=1;adj[b][int(a)]+=1
for a,b,*_ in hard:
    if a!=b:adj[a][b]+=100;adj[b][a]+=100
remaining=set(range(1,N)); graph=[0]
while remaining:
    near=collections.Counter()
    for a in graph[-8:]:
        for b,w in adj[a].items():
            if b in remaining:near[b]+=w
    b=min(remaining,key=lambda x:(-near[x],-sum(adj[x].values()),x))
    graph.append(b);remaining.remove(b)
if '--rescore' in sys.argv:
    saved=json.loads(pathlib.Path(__file__).with_name('results.json').read_text())
    keys={(s['start'],s['name']):j for j,s in enumerate(sections)}
    best=[keys[s['start'],s['name']] for s in saved['order']]
for run,start in enumerate([] if '--rescore' in sys.argv else [base_order,graph,base_order]):
    order=start.copy(); score=evaluate(order); localbest=score; stalls=0
    for step in range(22000):
        proposal=order.copy(); n=N
        if rng.random()<.7:
            a=int(rng.integers(1,n));b=int(rng.integers(1,n))
            if rng.random()<.5 and adj[order[a]]:
                peer=int(rng.choice(list(adj[order[a]])))
                b=max(1,order.index(peer))
            item=proposal.pop(a);proposal.insert(b,item)
        else:
            a,b=sorted(rng.integers(1,n,size=2));proposal[a:b+1]=reversed(proposal[a:b+1])
        v=evaluate(proposal); temp=max(1,80*(1-step/22000))
        if v<score or (v-score<1000 and rng.random()<np.exp(min(0,(score-v)/temp))):order,score=proposal,v
        if score<bestscore:best,bestscore=order.copy(),score
    summaries.append(dict(run=run,score=int(score),best_score=int(bestscore)))
    print('search',summaries[-1], 'seconds',round(time.monotonic()-t,1),flush=True)

# Reuse production island network scoring on the final candidate, with a bounded
# evenly spaced subset of section boundaries. Every call target keeps its own GOT identity.
def with_islands(order,margin=512):
    d=evaluate(order,margin,True);bases=d.pop('bases');far=d.pop('far')
    points=sorted(set(int(bases[j]+((sizes[j]+1)//2*2)) for j in order))
    # 4KB bins keep the production planner manageable; each point is a real section boundary.
    chosen=[]
    for p in points:
        if not chosen or p-chosen[-1]>=2048:chosen.append(p)
    boundaries=[dict(address=p,padding=0) for p in chosen]
    adjacency={i:[j for j,q in enumerate(chosen) if i!=j and -32768+margin<=q-(p+2)<=32767-margin] for i,p in enumerate(chosen)}
    ram=rom=cnt=converted=0; nets=[]; plans=[]
    for target in uniq:
        indices=np.flatnonzero((targets==target)&far)
        if not len(indices):continue
        group=[dict(target=int(bases[calls[k]['b']]+calls[k]['toff']),pc=int(bases[calls[k]['a']]+calls[k]['off'])) for k in indices]
        plan=pc_islands._network_candidates(group,target in other_slots,boundaries,adjacency,margin,4,2)
        if plan:
            plans.append((indices,plan));ram+=plan['ram'];rom+=plan['rom'];cnt+=len(plan['parents']);converted+=len(plan['assignments'])
            nets.append(dict(target=int(target),calls=len(plan['assignments']),islands=len(plan['parents']),ram=plan['ram'],rom=plan['rom']))
    # Project changed instruction sizes, real input alignment and inserted islands,
    # then validate every modeled PC16 instruction and every island hop.
    got=far.copy()
    for indices,plan in plans:
        for j in plan['assignments']:got[indices[j]]=False
    deltas=2*(got.astype(int)-old.astype(int))
    events=[[] for _ in sections]
    for k,c in enumerate(calls):events[c['a']].append((c['off'],int(deltas[k])))
    def within(section,offset):return offset+sum(delta for at,delta in events[section] if at<offset)
    point_hosts={int(bases[j]+((sizes[j]+1)//2*2)):j for j in order}
    insertions=collections.defaultdict(list)
    for network,(indices,plan) in enumerate(plans):
        for node in sorted(plan['parents']):insertions[point_hosts[chosen[node]]].append((network,node))
    placed={};realbases={};cursor=origin
    for j in order:
        cursor=(cursor+alignment[sections[j]['name']]-1)//alignment[sections[j]['name']]*alignment[sections[j]['name']]
        realbases[j]=cursor;cursor+=int(sizes[j])+sum(delta for _,delta in events[j])
        for key in insertions[j]:
            cursor=(cursor+1)//2*2;placed[key]=cursor;cursor+=4
    def moved(j,offset):return realbases[int(j)]+within(int(j),int(offset))
    def inrange(distance):return -32768<=distance<=32767
    invalid_calls=[];invalid_hops=[]
    assigned={int(indices[k]):(network,node) for network,(indices,plan) in enumerate(plans) for k,node in plan['assignments'].items()}
    for k,c in enumerate(calls):
        if got[k]:continue
        dest=placed[assigned[k]] if k in assigned else moved(c['b'],c['toff'])
        if not inrange(dest-moved(c['a'],c['off'])):invalid_calls.append(k)
    for network,(indices,plan) in enumerate(plans):
        c=calls[int(indices[0])]
        for node,parent in plan['parents'].items():
            dest=placed[network,parent] if parent is not None else moved(c['b'],c['toff'])
            if not inrange(dest-placed[network,node]-2):invalid_hops.append((network,node))
    invalid_hard=[]
    for a,b,source,target,kind in hard:
        if not inrange(moved(b,target)-moved(a,source)):invalid_hard.append([a,b,source,target])
    kept=set(other_slots)|set(targets[got]);removed_slots=len(original_slots)-len(kept)
    # The linker aligns the text/rodata end to two bytes, then emits its four-byte footer.
    exact_rom=((cursor+1)//2*2)+4-4*removed_slots
    d.update(projected_rom=int(exact_rom),projected_ram=int(oldram-4*removed_slots),projected_got=int(oldgot-4*removed_slots),range_audit=dict(invalid_calls=invalid_calls,invalid_hops=invalid_hops,invalid_fixed_pc16=invalid_hard),projection_valid=not(invalid_calls or invalid_hops or invalid_hard))
    d.update(rom=d['rom']-rom,ram=d['ram']-ram,got=d['got']-ram,islands=cnt,island_calls=converted,boundaries=len(boundaries),networks=nets)
    return d
out=dict(artifact=str(P),sha256=hashlib.sha256(P.read_bytes()).hexdigest(),map_sha256=hashlib.sha256(pathlib.Path(str(P)+'.map').read_bytes()).hexdigest(),sections=N,functions=sum(s['name'].startswith('.text') for s in sections),calls=len(calls),original_got_calls=int(old_call_got),other_got_slots=len(other_slots),hard_cross_references=sum(a!=b for a,b,*_ in hard),baseline=dict(rom=oldrom,ram=oldram,got=oldgot,islands=len(islands)),search=summaries,elapsed_search_seconds=time.monotonic()-t)
for name,order in [('current_section_order',base_order),('optimized_section_order',best)]:
    print('planning islands',name,flush=True)
    out[name]={}
    for margin in [512,2048]:
        r=with_islands(order,margin);out[name][str(margin)]=r
        print(name,margin,{k:v for k,v in r.items() if k!='networks'},flush=True)
out['order']=[sections[j] for j in best]
out['search_configuration']=dict(seed=20261129,runs=3,proposals_per_run=22000,objective='4 * RAM + ROM, direct-call model before island replanning')
for name in ['current_section_order','optimized_section_order']:
    for guard,r in out[name].items():
        r['savings_vs_artifact']={k:out['baseline'][k]-r['projected_'+k] for k in ['rom','ram','got']}
path=pathlib.Path(__file__).with_name('results.json');path.write_text(json.dumps(out,indent=2)+'\n');print(path)
