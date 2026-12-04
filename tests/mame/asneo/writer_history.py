"""Independent BWJ6 framing, checksum and transaction replay assertions."""
import struct

ROOT_SIZE=61

def checksum(data):
    value=2166136261
    for byte in data:value=((value^byte)*16777619)&0xffffffff
    return value

def packet(data,offset):
    assert offset+9<=len(data),'short history packet'
    length=data[offset+1]
    assert 9<=length<=64 and offset+length<=len(data),'packet size'
    raw=data[offset:offset+length]
    assert raw[0]==raw[-1]==0xbf and raw[1]==raw[-2]==length,'packet framing'
    assert int.from_bytes(raw[-6:-2],'big')==checksum(raw[2:-6]),'packet checksum'
    return chr(raw[2]),raw[3:-6],length

def split(data):
    if len(data)<ROOT_SIZE or data[-ROOT_SIZE:-ROOT_SIZE+3]!=b'\xbf=R':return data,None
    kind,payload,length=packet(data,len(data)-ROOT_SIZE)
    assert kind=='R' and length==ROOT_SIZE
    fields=struct.unpack('>13I',payload)
    names=('magic','bytes','current','next','group','kind','stamp','total','raw_caret','caret','count','offset','reserved')
    root=dict(zip(names,fields))
    assert root['magic']==0x42574a36 and root['reserved']==0,'root identity'
    assert ROOT_SIZE<=root['bytes']<=min(16384,len(data)) and root['count']<=16,'history bounds'
    trailer=data[-root['bytes']:];position=0;transactions=[];operation=None
    def finish_operation():
        if operation is not None:
            assert len(operation['before'])==operation['removed'],'removed payload count'
            assert len(operation['after'])==operation['added'],'added payload count'
    while position<len(trailer)-ROOT_SIZE:
        kind,payload,length=packet(trailer,position)
        if kind=='T':
            finish_operation();operation=None
            values=struct.unpack('>13I',payload)
            tx=dict(zip(('id','bc','ba','bs','bv','ac','aa','selected','av','minimum','wide','previous','next'),values))
            tx.update(offset=position,operations=[])
            assert tx['bs']<=1 and tx['selected']<=1
            assert tx['previous']==(position-transactions[-1]['offset'] if transactions else 0),'previous transaction link'
            if transactions:
                assert transactions[-1]['id']<tx['id'] and transactions[-1]['next']==position-transactions[-1]['offset'],'next transaction link'
            transactions.append(tx)
        elif kind=='O':
            finish_operation()
            ident,start,removed,added=struct.unpack('>4I',payload)
            assert transactions and ident==transactions[-1]['id'],'operation owner'
            operation=dict(position=start,removed=removed,added=added,before=bytearray(),after=bytearray())
            transactions[-1]['operations'].append(operation)
        else:
            assert kind in ('A','B') and operation is not None,'operation data ordering'
            assert all((c>=32 and c!=127)or c in (9,10,13)for c in payload),'invalid source byte in history'
            operation['before' if kind=='B' else 'after'].extend(payload)
        position+=length
    finish_operation()
    assert position==len(trailer)-ROOT_SIZE and len(transactions)==root['count'],'transaction count'
    assert not transactions or transactions[-1]['next']==0,'final next link'
    if root['current']:
        tx=next(t for t in transactions if t['id']==root['current'])
        assert root['offset']==tx['offset'],'current transaction bookmark'
    root['transactions']=transactions
    return data[:-root['bytes']],root

def validate_source(source,root):
    if root is None:return
    current=source.encode('latin1')
    assert len(current)==root['total'],'persisted source count'
    applied=[t for t in root['transactions']if t['id']<=root['current']]
    def apply(value,operation,redo):
        before=bytes(operation['before' if redo else 'after']);after=bytes(operation['after' if redo else 'before'])
        start=operation['position']
        assert start<=len(value) and value[start:start+len(before)]==before,'journal source precondition'
        return value[:start]+after+value[start+len(before):]
    value=current
    for tx in reversed(applied):
        for op in reversed(tx['operations']):value=apply(value,op,False)
    for tx in root['transactions']:
        for op in tx['operations']:value=apply(value,op,True)
        if tx['id']==root['current']:assert value==current,'applied history source'
