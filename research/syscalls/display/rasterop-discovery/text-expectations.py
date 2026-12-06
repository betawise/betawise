"""Reviewed native text contracts, expressed independently of captured output.

Expected bitmaps are a literal reviewed system-font glyph in the Lua fixture;
this module checks text/file/API results, never derives expectations from runs.
"""

def expected(name):
    old=name=='neo_3_4';latest=name=='neo_3_15'
    term=0x9d if latest else 0xa9
    values={'cursor-font':'reset' if old else 'preserved'}
    values.update({
        'sysint-1000':'a5a5a5a5' if old else '00031520' if latest else '00030720',
        'sysint-3000':'00005dbe' if latest else 'a5a5a5a5',
        'sysint-4000':'a5a5a5a5' if old else '0044d592' if latest else '0044961c',
        'sysint-5000':'00002000' if latest else 'a5a5a5a5',
        'sysint-8000':'00000001' if latest else 'a5a5a5a5',
    })
    classifications={'INPUT>':1,'input>':1,' INPUT>':1,'INPUTTING>':0,'INPUT/>':0,
                     'PRE>':2,'/PRE>':3,'BR>':10,'NOBR>':4,'/NOBR>':5,
                     'FORM>':6,'/FORM>':7,'FORMDATA>':8,'/FORMDATA>':9,
                     'BODY>':0,'X>':0,'2>':0,'FORM':0}
    values.update({'classify-'+k:str(v)for k,v in classifications.items()})
    sources={
        'empty':b'<FORM></FORM>',
        'input':b'<FORM><INPUT TYPE="TEXT" NAME="a" VALUE="hello"></FORM>',
        'literal-lt':b'<FORM>1<2>3</FORM>',
        'unknown':b'<FORM>x<FOO>y</FOO>z</FORM>',
        'body':b'<FORM><BODY>Hello</BODY></FORM>',
        'dangling-lt':b'<FORM>x<q</FORM>',
        'literal-comparison':b'<FORM>1 < 2</FORM>',
        'quoted-lt':b'<FORM><INPUT TYPE="TEXT" NAME="a" VALUE="1<2>3"></FORM>',
        'wrapped-a9':b'\xa8<FORM></FORM>\xa9',
        'wrapped-9d':b'\xa8<FORM></FORM>\x9d',
    }
    for key,source in sources.items():
        wrapped=key.startswith('wrapped-')
        invalid=(old and key in ('dangling-lt','literal-comparison')) or (wrapped and source[-1]!=term)
        status=0x04000001 if invalid else 0
        controls=int(key in ('input','quoted-lt'))
        contents=(b'hello' if key=='input' else b'1<2>3').ljust(20,b' ') if controls else b''
        generated=b'<FORMDATA>'+contents+b'</FORMDATA>'
        result=source if invalid else source[:-1]+generated+source[-1:] if wrapped else source+generated
        values['form-'+key]=f'{status:08x}:{len(result)}:{0 if invalid else controls}:{result.hex()}'
    for key in ['literal-lt','unknown','body']:values['find-'+key]='0'
    for closing in [0xa9,0x9d]:
        for expand in [0,1]:
            plain=b'ab' if closing==term else b'a'
            if expand:plain+=sources['empty']
            values[f'scan-{closing:02x}-{expand}']=str(len(plain))+':'+plain.hex()
    for key,closing in [('plain',None),('a9',0xa9),('9d',0x9d)]:
        if closing is None:compact=b'\xb0<\xb0FORM></FORM>'
        elif closing==term:compact=b'\xa8'+sources['empty']+b'<FORMDATA></FORMDATA>'+bytes([closing])
        else:compact=b'\xb0\xa8\xb0'+sources['empty']+bytes([closing])
        values['editor-form-'+key]=f'00000000:{len(compact)+512}:{compact.hex()}'
    for flags in [0,4,8,12,16,28]:
        stored=0 if old else flags&28 if latest else 8 if flags&8 else flags&4
        values['editor-flags-'+str(flags)]=f'00000000:{stored:08x}'
    stored=0 if old else 12 if latest else 8
    values['refresh-flags']=f'00000000:{stored:08x}:{stored:08x}'
    values['readonly-work-1']='full'
    values['readonly-work-3']='reduced'
    values['readonly-defer-1']='3:616263'
    values['readonly-defer-3']='3:616263'
    for flags in [0,4,8,12]:
        values['margin-'+str(flags)]='drawn' if not old and flags==4 else 'blank'
        values['wrap-'+str(flags)]='43+1' if not old and flags else '44'
    if latest:
        values.update({'speech-0-1-8':'0:','speech-16-1-8':'1:a',
                       'speech-16-0-8':'0:','speech-16-1-0':'0:'})
    values['file-flag-4']='00000001'
    values['file-flag-16']='00000000' if latest else 'fffffff2'
    values['serial-disabled-status']='ffff' if latest else '0000'
    values['span-restore']='glyph'
    values['span-highlight']='inverse-glyph' if latest else 'solid'
    return values


def validate(result):
    actual={r['id']:r['value']for r in result['observations']}
    assert len(actual)==len(result['observations']),'duplicate observation IDs'
    wanted=expected(result['name'])
    assert actual.keys()==wanted.keys(),('different case IDs',actual.keys()-wanted.keys(),wanted.keys()-actual.keys())
    failures=[(key,wanted[key],actual[key])for key in wanted if wanted[key]!=actual[key]]
    assert not failures,failures
    return len(wanted)
