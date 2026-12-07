"""Remote preprocessing for generated interpreter headers; no local C fallback."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import sys


def preprocess(args):
    from godbolt_cc import bundle, capture
    root=Path(os.environ['CE_PROJECT_ROOT']).resolve()
    version=os.environ['CE_VERSION'];compiler='cm68kg'+version.replace('.','')+'0'
    stdin_source = None
    if '-' in args:
        stdin_source = root/'.ce-input/stdin.c'
        stdin_source.parent.mkdir(parents=True,exist_ok=True)
        stdin_source.write_text(sys.stdin.read())
        args=[str(stdin_source) if a=='-' else a for a in args]
    sources=[a for a in args if a.endswith(('.c','.h')) and Path(a).is_file()]
    # Do not classify forced includes as independent source files.
    forced={args[i+1] for i,a in enumerate(args[:-1]) if a in ('-include','-imacros','-o','-MF','-MT','-MQ')}
    sources=[a for a in sources if a not in forced]
    if not sources:raise ValueError('preprocessor needs explicit project C/header input')
    output=Path(args[args.index('-o')+1]) if '-o' in args else None
    if output and len(sources)!=1:raise ValueError('multiple preprocessor inputs with -o')
    common=[];skip=False
    for arg in args:
        if skip:skip=False;continue
        if arg=='-o':skip=True
        elif arg not in sources:common.append(arg)
    chunks=[]
    for source in sources:
        req,_,_=bundle([*common,source,'-o',str(root/'.preprocessor-output.i')],root,source_override=source)
        if stdin_source is not None and Path(source)==stdin_source:
            req['source']='#line 1 "<stdin>"\n'+stdin_source.read_text()
        flags=[flag for flag in shlex.split(req['options']['userArguments']) if flag!='-dP']
        req['options']['userArguments']=shlex.join(flags)
        req['options']['compilerOptions']={'skipAsm':True,'producePp':{'filter-headers':False,'clang-format':False}}
        req['source']='CE_PREPROCESSOR_VERSION __GNUC__ __GNUC_MINOR__ __GNUC_PATCHLEVEL__\n'+req['source']
        key=hashlib.sha256(json.dumps([compiler,req],sort_keys=True).encode()).hexdigest()
        cache=Path(os.environ['CE_CACHE'])/compiler/key;cache.mkdir(parents=True,exist_ok=True)
        response=capture(cache,req,compiler,compact=True)
        if response['code'] or response.get('truncated') or response.get('timedOut'):
            raise ValueError('remote preprocessing failed: '+str(cache)+' '+str(response.get('stderr')))
        pp=response.get('ppOutput')
        if not pp or pp.get('numberOfLinesFiltered'):
            raise ValueError('unavailable/filtered preprocessor output: '+str(cache))
        text=pp['output']
        pattern=r'^CE_PREPROCESSOR_VERSION\s+'+version.replace('.',r'\s+')+r'\s+0\s*$'
        text,count=re.subn(pattern,'',text,count=1,flags=re.M)
        if count!=1:raise ValueError('missing/mismatched preprocessor compiler identity: '+str(cache))
        (cache/'preprocessed.i').write_text(text)
        chunks.append(text)
    text=''.join(chunks)
    if output:output.write_text(text)
    else:sys.stdout.write(text)
    return 0
