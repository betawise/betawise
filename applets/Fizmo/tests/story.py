"""Independently authored Z3 fixture: status, literal output, read and a loop."""
import struct

def text(s):
    codes=[]
    for c in s:
        if c==' ':codes.append(0)
        elif 'a'<=c<='z':codes.append(ord(c)-ord('a')+6)
        elif 'A'<=c<='Z':codes.extend((4,ord(c)-ord('A')+6))
        else:codes.extend((5,6,ord(c)>>5,ord(c)&31))
    while len(codes)%3:codes.append(5)
    words=[(codes[i]<<10)|(codes[i+1]<<5)|codes[i+2] for i in range(0,len(codes),3)]
    words[-1]|=0x8000
    return b''.join(struct.pack('>H',w) for w in words)

def story(size=4096):
    assert 2048<=size<=131070 and size%2==0, "Z3 fixture size must be even, 2048..131070"
    b=bytearray(size);b[0]=3
    def word(off,n):struct.pack_into('>H',b,off,n)
    word(2,1);word(4,0x500);word(6,0x500);word(8,0x400);word(10,0x220)
    word(12,0x40);word(14,0x400);b[18:24]=b'261205';word(26,size//2)
    word(0x40,1);word(0x265,0x280)
    name=text('Test Room');b[0x280]=len(name)//2;b[0x281:0x281+len(name)]=name
    b[0x300]=30;b[0x330]=4
    b[0x400:0x404]=b'\x00\x04\x00\x00'
    code=bytearray();labels={};fixups=[]
    def label(n):labels[n]=0x500+len(code)
    def say(s):code.extend(b'\xb2'+text(s)+b'\xbb')
    def jump(n):
        code.extend(b'\x8c');fixups.append((len(code),n,'jump'));code.extend(b'\x00\x00')
    def branch(n):
        fixups.append((len(code),n,'branch'));code.extend(b'\x00\x00')
    say('Fizmo ready.')
    code.extend(bytes.fromhex('0d132a')) # store global 3 = 42 (variable 19)
    label('loop');code.extend(b'\xb2'+text('Command> '))
    code.extend(bytes.fromhex('e40f03000330'))
    code.extend(bytes.fromhex('d01f03000114')) # loadb text buffer+1 -> variable 20
    code.extend(bytes.fromhex('411473'));branch('save') # je variable 20, 's'
    code.extend(bytes.fromhex('411472'));branch('restore')
    say('Accepted.');jump('loop')
    label('save');code.extend(b'\xb5');branch('saved')
    say('Save failed.');jump('loop')
    label('saved');code.extend(b'\xb2'+text('Saved value '))
    code.extend(bytes.fromhex('e6bf13bb')) # print_num variable 19; newline
    code.extend(bytes.fromhex('0d1363')) # mutate variable 19 to 99
    jump('loop')
    label('restore');code.extend(b'\xb6');branch('loop')
    say('Restore failed.');jump('loop')
    for pos,name,kind in fixups:
        offset=labels[name]-(0x500+pos+2)+2
        if kind=='jump':struct.pack_into('>h',code,pos,offset)
        else:struct.pack_into('>H',code,pos,0x8000|(offset&0x3fff))
    b[0x500:0x500+len(code)]=code
    word(28,sum(b[64:])&65535)
    return bytes(b)
if __name__=='__main__':
    import sys
    from pathlib import Path
    data=story(int(sys.argv[2]) if len(sys.argv)>2 else 4096)
    Path(sys.argv[1]).write_text('static const unsigned char fixture_story[]={'+','.join(map(str,data))+'};\n')
