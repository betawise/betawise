"""Bounded straight-line symbolic call targets, checked against final RTL."""
import os
import re
import asm_liveness

LOAD = re.compile(r'\tmove\.l ([\w.$]+)@GOT\(%a5\),(%a[0-46])(?=\n)')
COPY = re.compile(r'\t(?:move|movea)\.l (%a[0-46]),(%a[0-46])$')
CALL = re.compile(r'\t(jsr|jmp) \((%a[0-46])\)$')


class Match:
    def __init__(self, assembly, start, end, target, register, detail):
        self.assembly, self.first, self.last = assembly, start, end
        self.target, self.register, self.detail = target, register, detail
    def start(self): return self.first
    def end(self): return self.last
    def __getitem__(self, i):
        return [self.assembly[self.first:self.last], self.target, self.register][i]


def candidates(assembly, hints):
    if os.environ.get('OS3K_RTL_HINTS', '1') != '1' or not hints:
        return []
    lines, inline, scopes, _ = asm_liveness.context(assembly)
    positions=[];position=0
    for line in lines:
        positions.append(position);position+=len(line)+1
    result=[]
    for load in LOAD.finditer(assembly):
        first=assembly.count('\n',0,load.start())
        if first in inline or first not in scopes:continue
        aliases={load[2]};removed=[first];gap=[]
        for index in range(first+1,min(first+17,len(lines))):
            text=lines[index]
            if index in inline or scopes.get(index)!=scopes[first]:break
            call=CALL.fullmatch(text)
            if call:
                proof=hints.get(index,{})
                mask=sum(1<<asm_liveness.register_number(r)for r in aliases)
                if (call[2]in aliases and proof.get('call')
                    and not (proof.get('after',65535)|proof.get('call_usage',65535)) & mask):
                    detail=dict(call_gap=gap,call_saved=2+2*(len(removed)-1),
                        call_removed_lines=removed,call_line=index,tail=call[1]=='jmp',
                        call_proof='rtl-target-dead',call_rtl=proof,call_aliases=sorted(aliases))
                    result.append(Match(assembly,load.start(),positions[index]+len(text),load[1],load[2],detail))
                break
            copy=COPY.fullmatch(text)
            if copy and copy[1]in aliases and copy[2]not in aliases:
                aliases.add(copy[2]);removed.append(index);continue
            # No branches, labels, metadata, opaque effects or another GOT load.
            if '@GOT'in text or not re.match(r'\t[a-z]',text):break
            if any(asm_liveness.effect(text,r)!='preserve'for r in aliases):break
            if text.strip()=='move.l (%sp)+,%a5':break
            gap.append(text)
    return result
