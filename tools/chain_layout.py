"""Deterministic size-aware call-chain clustering and RAM-first refinement.

Chains fit inside the conservative PC16 window. A merge earns code bytes
for newly internal calls and RAM bytes only when it closes every modeled
use of an unprotected target. These are proposal scores: final checked
links, including islands and real GOT storage, decide the winner.
"""
from collections import Counter, defaultdict
import heapq
import time


class _Ratio:
    """Exact heap priority without normalizing or allocating Fraction objects.

    Only ratios with positive denominators are compared with one another.
    Cross products preserve equality, so heap tuples still break ties by ID.
    """
    __slots__ = ('numerator', 'denominator')

    def __init__(self, numerator, denominator):
        if denominator <= 0:
            raise ValueError('ratio denominator must be positive')
        self.numerator = numerator
        self.denominator = denominator

    def __eq__(self, other):
        return self.numerator * other.denominator == other.numerator * self.denominator

    def __lt__(self, other):
        return self.numerator * other.denominator < other.numerator * self.denominator


def cluster(model, limit=30000):
    chains = {i: [i] for i in range(1, len(model.sections))}
    sizes = {i:model.strides[i] for i in chains}
    edges = defaultdict(Counter)
    hard_edges = defaultdict(Counter)
    users = defaultdict(set)
    for call in model.calls:
        a,b = call['a'],call['b']
        users[call['target']].update((a,b))
        if a != b and a and b:
            edges[a][b] += 1
            edges[b][a] += 1
    for a,b,_,_ in model.hard:
        if a != b and a and b:
            hard_edges[a][b] += 1
            hard_edges[b][a] += 1
            edges[a][b] += 0
            edges[b][a] += 0
    # Track target membership counts incrementally: no profile frequencies.
    memberships = {i:Counter({t:1 for t,ns in users.items() if i in ns}) for i in chains}
    heap = []
    def push(a,b):
        if a>b:a,b=b,a
        if a not in chains or b not in chains or sizes[a]+sizes[b]>limit:return
        count = edges[a][b]
        hard = hard_edges[a][b]
        if not count and not hard:return
        slots = sum(t not in model.other_slots and memberships[a][t] and memberships[b][t]
                    and memberships[a][t]+memberships[b][t]==len(users[t])
                    for t in memberships[a].keys() & memberships[b].keys())
        # RAM first, then code savings per byte occupied, then stable IDs.
        heapq.heappush(heap,(-hard,-slots*4,_Ratio(-2*count,sizes[a]+sizes[b]),a,b,count))
    for a in sorted(edges):
        for b in sorted(edges[a]):
            if a<b:push(a,b)
    merges=0
    while heap:
        _,_,_,a,b,count=heapq.heappop(heap)
        if a not in chains or b not in chains or edges[a][b]!=count:continue
        # IDs are never reused: a newly merged chain gets a fresh identity.
        # Pick orientation by total internal call distance, with stable ties.
        # All orientations contain these same members. Filter once per merge,
        # retaining source order and duplicate edges in both sums.
        members=set(chains[a]) | set(chains[b])
        local_calls=[c for c in model.calls if c['a'] in members and c['b'] in members]
        local_hard=[row for row in model.hard if row[0] in members and row[1] in members]
        def distance(order):
            pos={};cursor=0
            for node in order:pos[node]=cursor;cursor+=model.strides[node]
            return sum(abs(pos[c['b']]+c['toff']-pos[c['a']]-c['off'])
                       for c in local_calls) + sum(
                       100*abs(pos[b]+toff-pos[a]-off) for a,b,off,toff in local_hard)
        options=[x+y for x in (chains[a],chains[a][::-1]) for y in (chains[b],chains[b][::-1])]
        options += [x+y for x in (chains[b],chains[b][::-1]) for y in (chains[a],chains[a][::-1])]
        merged=min(options,key=lambda order:(distance(order),order))
        new=len(model.sections)+merges;merges+=1
        chains[new]=merged;sizes[new]=sizes[a]+sizes[b]
        memberships[new]=memberships[a]+memberships[b]
        neighbors=(set(edges[a])|set(edges[b]))-{a,b}
        for other in sorted(neighbors):
            if other not in chains:continue
            edges[new][other]=edges[a][other]+edges[b][other]
            hard_edges[new][other]=hard_edges[a][other]+hard_edges[b][other]
            hard_edges[other][new]=hard_edges[new][other]
            edges[other].pop(a,None);edges[other].pop(b,None)
            edges[other][new]=edges[new][other]
        del chains[a],chains[b]
        for other in sorted(neighbors):push(new,other)
    ordered=sorted(chains.values(),key=lambda chain:min(chain))
    return [0]+[node for chain in ordered for node in chain],dict(merges=merges,chains=len(ordered),chain_limit=limit)


def refine(model, start, scorer, rounds=3):
    """Stable best-improvement node moves around graph neighbors, then swaps.

    Keep the entry fixed. Every accepted proposal strictly improves the
    lexicographic hard-constraint/RAM/ROM model, with a bounded iteration count.
    """
    order=list(start);score=scorer(order);evaluations=0;accepted=0
    positions=None
    for _ in range(rounds):
        changed=False
        for node in range(1,len(order)):
            if positions is None:
                positions={key:i for i,key in enumerate(order)}
            at=positions[node];best=order;best_score=score
            # Include strongest neighbors, avoiding unbounded hub fanout.
            peers=sorted(model.adj[node],key=lambda x:(-model.adj[node][x],x))[:12]
            destinations={max(1,min(len(order)-1,positions[p]+offset)) for p in peers for offset in (0,1)}
            for to in sorted(destinations):
                if to==at:continue
                candidate=order.copy();candidate.insert(to,candidate.pop(at))
                value=scorer(candidate);evaluations+=1
                if value<best_score:best,best_score=candidate,value
                candidate=order.copy();candidate[at],candidate[to]=candidate[to],candidate[at]
                value=scorer(candidate);evaluations+=1
                if value<best_score:best,best_score=candidate,value
            if best_score<score:
                order,score=best,best_score;accepted+=1;changed=True
                positions=None
        if not changed:break
    return order,dict(evaluations=evaluations,accepted_moves=accepted,model_score=score)


def candidates(model, incumbent, scorer):
    started=time.perf_counter()
    chain,report=cluster(model)
    refined,refinement=refine(model,chain,scorer)
    improved,incumbent_refinement=refine(model,incumbent,scorer)
    return [('cluster',chain),('cluster-refined',refined),('incumbent-refined',improved)],dict(
        algorithm='deterministic-call-chains',**report,refinement=refinement,
        incumbent_refinement=incumbent_refinement,seconds=time.perf_counter()-started)
