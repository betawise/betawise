#!/usr/bin/env python3
"""GCC-compatible, opt-in remote C compiler; local assembler and project headers.

Used through CROSS_COMPILE by the unchanged production build adapters. Cached
responses are mandatory unless CE_FETCH=1; C compilation never falls back local.
"""
import base64
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'rtl-corpus'))
from run import request
from executable import canonical


def read_request(cache):
    path=cache/'request.json'
    try:return path.read_bytes()
    except FileNotFoundError:return gzip.decompress((cache/'request.json.gz').read_bytes())


def compact_request(cache):
    path=cache/'request.json'
    if path.exists():
        try:data=path.read_bytes()
        except FileNotFoundError:return
        temp=cache/('request.json.gz.'+str(os.getpid())+'.tmp')
        temp.write_bytes(gzip.compress(data,mtime=0));temp.replace(cache/'request.json.gz')
        path.unlink(missing_ok=True)


def bundle(args, root, source_override=None):
    source = Path(source_override).resolve() if source_override else next(Path(a).resolve() for a in args if a.endswith('.c'))
    output = Path(args[args.index('-o')+1])
    flags = []
    skip = False
    dump = None
    for i, arg in enumerate(args):
        if skip:
            skip = False
            continue
        if arg == '-o':
            skip = True
        elif arg.startswith('-fdump-rtl-final='):
            dump = Path(arg.split('=', 1)[1])
        elif arg in ('-c', '-S') or arg.endswith('.c') or arg == '-dP' or arg == source_override:
            continue
        elif arg in ('-MF','-MT','-MQ'):
            skip = True
        elif arg in ('-MD','-MMD','-MP'):
            continue
        elif arg == '-I':
            flags.append('-I' + Path(args[i+1]).resolve().relative_to(root).as_posix())
            skip = True
        elif arg.startswith('-I'):
            flags.append('-I' + Path(arg[2:]).resolve().relative_to(root).as_posix())
        elif arg.startswith(('-flto', '-save-temps', '@')):
            raise ValueError('unsupported remote compilation option: ' + arg)
        else:
            flags.append(arg)
    profile=root/'.ce-profile.json'
    if profile.exists():
        standards=json.loads(profile.read_text()).get('language_standards',{})
        for prefix,standard in sorted(standards.items(),key=lambda item:len(item[0]),reverse=True):
            directory=(root/prefix).resolve();directory.relative_to(root)
            if source.is_relative_to(directory):
                if not re.fullmatch(r'(?:gnu|c)(?:89|90|99|11|17|2x|23)',standard):
                    raise ValueError('unsupported C language profile: '+standard)
                selected=[flag for flag in flags if flag.startswith('-std=')]
                if selected and selected!=['-std='+standard]:raise ValueError('conflicting C language profile')
                if not selected:flags.append('-std='+standard)
                break
    extra_roots = json.loads(os.environ.get('CE_HEADER_ROOTS', 'null'))
    cwd_flags = ['-I' + Path.cwd().relative_to(root).as_posix()] if extra_roots is not None else []
    flags = ['-I' + source.parent.relative_to(root).as_posix(), *cwd_flags, *flags,
             '-g0', '-fno-verbose-asm', '-dP']
    if extra_roots is not None and '-E' not in args:
        # CE enumerates every enabled RTL pass. Discard unused diagnostics,
        # retaining the final pass under a filename CE can discover.
        flags += ['-fdump-rtl-all-lineno=/dev/null','-fdump-rtl-final-lineno=ce.999r.final']
    req = request('#line 1 "' + source.relative_to(root).as_posix() + '"\n' + source.read_text(),
                  shlex.join(flags))
    if extra_roots is not None:
        req['options']['compilerOptions']['produceGccDump']['libraryFunctions']=True
    directories = extra_roots if extra_roots is not None else (
        ['os3k', 'fonts'] if source.parent == root/'fonts' else ['os3k'])
    suffixes = {'.h', '.inc', '.def'} if extra_roots is not None else {'.h'}
    headers = []
    seen = set()
    for directory in directories:
        base = root/directory
        candidates = [base] if base.is_file() else sorted(base.rglob('*'))
        for path in candidates:
            if path.is_file() and path.suffix in suffixes and '__pycache__' not in path.parts:
                path = path.resolve()
                if path not in seen:
                    headers.append(path)
                    seen.add(path)
    for directory in json.loads(os.environ.get('CE_EMBED_C_ROOTS','[]')):
        for path in sorted((root/directory).rglob('*.c')):
            if path.resolve() not in seen:
                headers.append(path.resolve());seen.add(path.resolve())
    req['files'] = [dict(filename=p.relative_to(root).as_posix(), contents=p.read_text())
                    for p in headers]
    return req, output, dump


def local_assembly(raw):
    """Lossless data-directive adaptation for binutils before .base64 support.

    Keep exactly one output line per input line so RTL/assembly UIDs retain
    their positions. This only changes the spelling of literal data bytes.
    """
    lines=[]
    for line in canonical(raw).splitlines():
        if line.startswith('\t.base64 '):
            match=re.fullmatch(r'\t\.base64 "([A-Za-z0-9+/=]*)"',line)
            if not match:raise ValueError('unsupported .base64 syntax')
            data=base64.b64decode(match[1],validate=True)
            line='\t.byte '+','.join(map(str,data)) if data else '\t.space 0'
        lines.append(line)
    return '\n'.join(lines)+'\n'


def capture(cache,req,compiler,compact=False):
    cache.mkdir(parents=True,exist_ok=True)
    with (cache/'.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        path = cache/'response.json.gz'
        if not path.exists():
            if os.environ.get('CE_FETCH') != '1':
                raise ValueError('missing remote capture (enable CE_FETCH=1): ' + str(cache))
            (cache/'request.json').write_text(json.dumps(req, indent=2)+'\n')
            command = ['curl', '--fail', '--silent', '--show-error', '--compressed', '--retry', '2', '--retry-delay', '2', '--max-time', '180',
                       '-H', 'Accept: application/json', '-H', 'Content-Type: application/json',
                       '--data-binary', '@'+str(cache/'request.json'),
                       f'https://godbolt.org/api/compiler/{compiler}/compile', '-o', str(cache/'response.json')]
            subprocess.run(command, check=True)
            data=(cache/'response.json').read_bytes()
            json.loads(data)  # Partial JSON must never become a cache hit.
            temporary=cache/('response.json.gz.'+str(os.getpid())+'.tmp')
            temporary.write_bytes(gzip.compress(data,mtime=0));temporary.replace(path)
            (cache/'response.json').unlink()
        if json.loads(read_request(cache)) != req:
            raise ValueError('cache request does not match compilation')
        if compact:compact_request(cache)
        response = json.loads(gzip.decompress(path.read_bytes()))
        return response


def main(args):
    version = os.environ['CE_VERSION']
    local = os.environ.get('CE_LOCAL_CC', 'm68k-linux-gnu-gcc')
    if args == ['-dumpfullversion'] or args == ['-dumpversion']:
        print(version + '.0')
        return 0
    if args == ['--version']:
        print('Godbolt m68k GCC ' + version + '.0; assembly via ' + local)
        return 0
    if '-E' in args:
        from remote_preprocessor import preprocess
        return preprocess(args)
    if not any(a.endswith('.c') for a in args):
        if ({'-c','-S'} & set(args)) and not any(a.endswith(('.s','.S','.asm')) for a in args):
            raise ValueError('unsupported source language; no local C fallback')
        return subprocess.call([local, *args])
    if '-o' not in args or not ({'-c', '-S'} & set(args)):
        raise ValueError('remote driver requires one C source and explicit -c/-S -o')
    root = Path(os.environ['CE_PROJECT_ROOT']).resolve()
    req, output, dump = bundle(args, root)
    compiler = 'cm68kg' + version.replace('.', '') + '0'
    key = hashlib.sha256(json.dumps([compiler, req], sort_keys=True).encode()).hexdigest()
    cache = Path(os.environ['CE_CACHE']) / compiler / key
    cache.mkdir(parents=True, exist_ok=True)
    response = capture(cache,req,compiler,compact='CE_HEADER_ROOTS' in os.environ)
    if response['code'] or response.get('truncated') or response.get('timedOut'):
        raise ValueError('remote compile failed/truncated: '+str(cache)+' '+str(response.get('stderr')))
    if response.get('filteredCount', 0):
        raise ValueError('unexpected remote assembly filtering')
    raw = '\n'.join(line['text'] for line in response['asm'])+'\n'
    if f' {version}.0' not in raw:
        raise ValueError('missing compiler identity')
    assembly = local_assembly(raw)
    selected = response['gccDumpOutput']['selectedPass']
    if selected is None:
        # syscall.c emits only top-level assembler aliases/A-line words. GCC
        # has no functions to run through the final RTL pass in this TU.
        if re.search(r'\|\((?:insn|call_insn|jump_insn)|\.type\s+[^\n]*@function', raw):
            raise ValueError('missing final RTL for a function-bearing unit')
        final = ''
    else:
        assert selected['filename_suffix'] == 'r.final'
        final = response['gccDumpOutput']['currentPassOutput']
    with (cache/'.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        for name,text in [('original.s',raw),('final.rtl',final)]:
            temporary=cache/(name+'.'+str(os.getpid())+'.tmp')
            temporary.write_text(text);temporary.replace(cache/name)
    output.parent.mkdir(parents=True, exist_ok=True)
    if '-S' in args:
        output.write_text(assembly)
        if dump:
            dump.write_text(final)
    else:
        from rtl_hints import strip_debug
        source = Path(str(output)+'.ce.s')
        source.write_text(strip_debug(assembly)[0])
        subprocess.run([local, '-m68000', '-c', str(source), '-o', str(output)], check=True)
    if '-MF' in args:
        dependencies = [next(Path(a).resolve() for a in args if a.endswith('.c')),
                        *(root/item['filename'] for item in req['files'])]
        depfile = Path(args[args.index('-MF')+1])
        target = str(output).removesuffix('.original.s')
        escape = lambda p: str(p).replace(' ', '\\ ')
        depfile.parent.mkdir(parents=True,exist_ok=True)
        depfile.write_text(escape(target)+': '+' '.join(map(escape,dependencies))+'\n')
    (Path(str(output)+'.ce.json')).write_text(json.dumps(dict(
        compiler=compiler, cache=str(cache), request_sha256=key,
        assembly_sha256=hashlib.sha256(assembly.encode()).hexdigest(), args=args), indent=2)+'\n')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print('Godbolt driver FAIL:', error, file=sys.stderr)
        sys.exit(1)
