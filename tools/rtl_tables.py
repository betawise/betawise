"""Complete GCC switch successors, independently checked against emitted tables."""
import re


def collect(nodes):
    import rtl_hints as rtl
    tables={};byuid={n['uid']:n for n in nodes}
    for index,n in enumerate(nodes):
        if n['kind']!='jump_table_data':continue
        if not index or nodes[index-1]['kind']!='code_label':
            raise rtl.Unsupported('table-without-label')
        base=nodes[index-1];pattern=n['pattern']
        if not isinstance(pattern,list)or not pattern:raise rtl.Unsupported('unsupported-table-format')
        kind=pattern[0]
        if kind=='addr_diff_vec:HI' and len(pattern)==5 and rtl.head(pattern[1])=='label_ref' and int(pattern[1][1])==base['uid']:
            vector=pattern[2];mode='relative'
        elif kind=='addr_vec:SI' and len(pattern)==2:
            vector=pattern[1];mode='absolute'
        else:raise rtl.Unsupported('unsupported-table-format')
        if rtl.head(vector)!='vector' or not 1<=len(vector)-1<=4096:
            raise rtl.Unsupported('table-entry-budget')
        entries=[]
        for ref in vector[1:]:
            if rtl.head(ref)!='label_ref' or len(ref)!=2:
                raise rtl.Unsupported('non-label-table-entry')
            uid=int(ref[1]);target=byuid.get(uid)
            if not target or target['kind']!='code_label' or uid==base['uid']:
                raise rtl.Unsupported('missing-table-target')
            entries.append(uid)
        tables[base['uid']]=dict(base=base['uid'],mode=mode,entries=entries,
            label=base['label_name'],labels=[byuid[uid]['label_name']for uid in entries])
    if any(uid in tables for table in tables.values()for uid in table['entries']):
        raise rtl.Unsupported('table-target-is-data')
    return tables


def successors(node,tables,byuid):
    import rtl_hints as rtl
    if not re.search(r'\{\*?tablejump(?:_\w+)?\}',node['raw']):
        raise rtl.Unsupported('computed-control-flow')
    uses=rtl.find(node['pattern'],'use')
    if len(uses)!=1 or len(uses[0])!=2 or rtl.head(uses[0][1])!='label_ref':
        raise rtl.Unsupported('missing-switch-table')
    table=tables.get(int(uses[0][1][1]))
    if not table:raise rtl.Unsupported('missing-switch-table')
    value=next(x for x in rtl.find(node['pattern'],'set')if rtl.head(x[1])=='pc')[2]
    if table['mode']=='relative':
        if not (rtl.head(value)=='plus' and len(value)==3 and rtl.head(value[1])=='pc'
                and rtl.head(value[2])=='sign_extend' and len(value[2])==2
                and rtl.head(value[2][1])=='reg' and value[2][1][0].endswith(':HI')):
            raise rtl.Unsupported('unsupported-table-dispatch')
        register=int(value[2][1][1])
        if not 0<=register<=7:raise rtl.Unsupported('unsupported-table-register')
        instruction=r'jmp\s+%pc@\(2,%d'+str(register)+r':w\)'
    else:
        if rtl.head(value)!='reg' or not value[0].endswith(':SI'):
            raise rtl.Unsupported('unsupported-table-dispatch')
        register=int(value[1])
        if not 8<=register<=14:raise rtl.Unsupported('unsupported-table-register')
        instruction=r'jmp\s+\(%a'+str(register-8)+r'\)'
    node['table']=dict(table,instruction=instruction)
    return [byuid[uid]for uid in dict.fromkeys(table['entries'])]


def verify(node,lines,positions):
    """Compare all emitted entries, including duplicates, in their exact order."""
    table=node['table']
    if len(positions)!=1:return False
    at=positions[0]
    from assembly_analysis import context
    _, inline, scopes, labels = context('\n'.join(lines)+'\n')
    scope=scopes.get(at)
    if scope is None or at in inline:return False
    if any(name not in labels or scopes.get(labels[name])!=scope or labels[name]in inline
           for name in table['labels']+[table['label']]):return False
    if not re.fullmatch(r'\s*'+table['instruction']+r'\s*',lines[at]):return False
    if table['mode']=='relative':
        at+=1
        while at<len(lines) and (not lines[at].strip() or re.fullmatch(r'\s*\.balignw\s+2,0x[0-9a-fA-F]+\s*',lines[at])):at+=1
        if at>=len(lines)or lines[at].strip()!=table['label']+':':return False
    else:
        found=[i for i,line in enumerate(lines)if line.strip()==table['label']+':']
        if len(found)!=1:return False
        at=found[0]
    entries=[];at+=1
    directive='.word'if table['mode']=='relative'else'.long'
    while at<len(lines):
        text=lines[at].strip()
        if not text:at+=1;continue
        match=re.fullmatch(re.escape(directive)+r'\s+(.+)',text)
        if not match:break
        entries.append(re.sub(r'\s+','',match[1]));at+=1
    expected=[label+('-'+table['label']if table['mode']=='relative'else'')for label in table['labels']]
    return entries==expected and all(sum(line.strip()==label+':'for line in lines)==1 for label in set(table['labels']))
