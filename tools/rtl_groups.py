"""Physical GP transfers and flag boundaries inside one final-RTL instruction."""
import re
from instruction_facts import REG, _REGISTERS, _ORDINARY, operands, register_number, register_list, flag_effect, CONDITION
SP=1<<15


def bits(text):
    return sum(1<<register_number(r)for r in set(REG.findall(text)))


def effects(text,node,labels):
    words=text.strip().split(None,1)
    if not words:return None
    op=words[0];args=operands(words[1])if len(words)==2 else []
    if args is None or any(c in text for c in [';','/*','*/','|']):return None
    if set(_REGISTERS.findall(text))-_ORDINARY:return None
    branch=re.fullmatch(r'(?:j|b)'+CONDITION+r'(?:\.[bswl])?',op)
    jump=op in {'bra','bra.w','bra.s','jra'}
    if branch or jump:
        if node['kind']!='jump_insn' or len(args)!=1:return None
        import rtl_hints as rtl
        sets=[entry for entry in rtl.find(node['pattern'],'set')if rtl.head(entry[1])=='pc']
        if len(sets)!=1:return None
        source=sets[0][2]
        if branch and rtl.head(source)!='if_then_else':return None
        if jump and rtl.head(source)!='label_ref':return None
        targets={labels.get(int(ref[1]))for ref in rtl.find(source,'label_ref')}
        if args[0]not in targets:return None
        return 0,0,'read'if branch else'preserve',True
    if op=='rts' and not args:
        import rtl_hints as rtl
        if not (rtl.find(node['pattern'],'return')or rtl.find(node['pattern'],'simple_return')):return None
        return SP,SP,'preserve',True
    flags=flag_effect(text)
    if flags=='barrier':return None
    used=defined=0
    # Auto-update EAs always read the original address, even when they write it.
    for arg in args:
        for name in re.findall(r'(?:-\((%[ad][0-7]|%sp|%fp)\)|\((%[ad][0-7]|%sp|%fp)\)\+)',arg):
            used|=bits(''.join(name));defined|=bits(''.join(name))
    if op in {'moveq','move.b','move.w','move.l','movea.w','movea.l','lea'} and len(args)==2:
        if op in {'lea','movea.w','movea.l'} and not re.fullmatch(r'%a[0-7]|%sp|%fp',args[1]):return None
        if op=='moveq' and not re.fullmatch(r'%d[0-7]',args[1]):return None
        used|=bits(args[0])
        if re.fullmatch(r'%(?:[ad][0-7]|sp|fp)',args[1]):
            dest=bits(args[1]);defined|=dest
            if args[1].startswith('%d')and op.endswith(('.b','.w')):used|=dest
        else:used|=bits(args[1])
    elif op in {'clr.b','clr.w','clr.l'} and len(args)==1:
        if re.fullmatch(r'%d[0-7]',args[0]):
            defined|=bits(args[0])
            if not op.endswith('.l'):used|=bits(args[0])
        else:used|=bits(args[0])
    elif op.startswith(('cmp.','cmpi.','cmpa.','tst.')) and args:
        used|=bits(','.join(args))
    elif op=='pea' and len(args)==1:
        used|=bits(args[0])|SP;defined|=SP
    elif op in {'movem.l','movem.w'}and len(args)==2:
        stored=register_list(args[0],reverse=args[1].startswith('-('));loaded=register_list(args[1])
        if (stored is None)==(loaded is None):return None
        if stored is not None:used|=sum(1<<r for r in stored)|bits(args[1])
        else:used|=bits(args[0]);defined|=sum(1<<r for r in loaded)
    elif op in {'adda.l','adda.w','suba.l','suba.w'}and len(args)==2 and re.fullmatch(r'%a[0-7]|%sp|%fp',args[1]):
        used|=bits(','.join(args));defined|=bits(args[1])
    elif op in {'unlk'}and len(args)==1 and re.fullmatch(r'%a[0-7]|%fp',args[0]):
        used|=bits(args[0]);defined|=bits(args[0])|SP
    elif op=='nop'and not args:pass
    else:return None
    return used,defined,flags,False


def analyze(node,lines,positions,labels):
    if len(positions)<2 or node['kind']=='call_insn':return None
    if any(lines[i].strip()for i in range(positions[0],positions[-1]+1)if i not in positions):return None
    rows=[];uses=defs=0
    for index,line in enumerate(positions):
        effect=effects(lines[line],node,labels)
        if effect is None:return None
        used,defined,flags,control=effect
        if control and index!=len(positions)-1:return None
        uses|=used&~defs;defs|=defined;rows.append((used,defined,flags))
    if uses & ~(node['uses']|SP) or defs & ~(node['defs']|SP):return None
    live=node['after']&65535;result={}
    for line,(used,defined,flags)in reversed(list(zip(positions,rows))):
        after=live;live=used|(live&~defined)
        result[line]=dict(before=live,after=after,uses=used,defs=defined,
            group_size=len(positions),group_flags=flags)
    if live & ~(node['before']|SP):return None
    return result
