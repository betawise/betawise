#!/usr/bin/env python3
"""Build isolated, relocated 68000 library probes; never install a libc.

Requires the existing ELF prototype, isolated nano build, and installed
Picolibc prefix, or explicit --profiles JSON. See ../STATUS.md.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / 'tests'))
from check import HEADER, elf, symbols


def run(args, **kw):
    p = subprocess.run([str(a) for a in args], capture_output=True, text=True, **kw)
    if p.returncode:
        raise RuntimeError(f'{args}\n{p.stdout}\n{p.stderr}')
    return p.stdout


PROBES = {
    'empty': 'return 0;',
    'errno-behavior': 'volatile double bad=-1,zero=0,large=1000,one=1; errno=23; double z=sqrt(bad); if(!isnan(z) || errno!=(EXPECT_MATH_ERRNO?EDOM:23))return 1; errno=23; z=log(zero); if(!isinf(z) || z>=0 || errno!=(EXPECT_MATH_ERRNO?ERANGE:23))return 2; errno=23; z=exp(large); if(!isinf(z) || errno!=(EXPECT_MATH_ERRNO?ERANGE:23))return 3; errno=23; z=ldexp(one,-2000); if(z!=0 || errno!=(EXPECT_LDEXP_ERRNO?ERANGE:23))return 4; return 0;',
    'errno-float-behavior': 'volatile float bad=-1,zero=0,large=1000,one=1; errno=23; float z=sqrtf(bad); if(!isnan(z) || errno!=(EXPECT_MATH_ERRNO?EDOM:23))return 1; errno=23; z=logf(zero); if(!isinf(z) || z>=0 || errno!=(EXPECT_MATH_ERRNO?ERANGE:23))return 2; errno=23; z=expf(large); if(!isinf(z) || errno!=(EXPECT_MATH_ERRNO?ERANGE:23))return 3; errno=23; z=ldexpf(one,-2000); if(z!=0 || errno!=(EXPECT_LDEXP_ERRNO?ERANGE:23))return 4; return 0;',
    'fix-widen-infinity': 'volatile union { unsigned u; float f; } x={.u=0x7f800000}; union { unsigned long long u; double d; } y={.d=x.f}; return y.u!=0x7ff0000000000000ULL;',
    'fix-float-overflow': 'volatile union { unsigned u; float f; } x={.u=0x7f7fffff}; union { unsigned u; float f; } y={.f=x.f+x.f}; return y.u!=0x7f800000;',
    'fix-double-subnormal': 'volatile union { unsigned long long u; double d; } x={.u=0x8000000000000001ULL}; volatile double z=0; union { unsigned long long u; double d; } y={.d=z+x.d}; return y.u!=0x8000000000000001ULL;',
    'fix-divide-underflow': 'volatile double x=-1e-300,z=1e300; union { unsigned long long u; double d; } y={.d=x/z}; return y.u!=0x8000000000000000ULL;',
    'arithmetic': 'volatile double x=1.5,y=0.25; return x+y!=1.75 || x*y!=0.375 || x/y!=6;',
    'sqrt': 'volatile double x=4; return sqrt(x)!=2;',
    'trig-double': 'volatile double x=0.5; double s=sin(x),c=cos(x); return s<0.4794255385 || s>0.4794255387 || c<0.8775825618 || c>0.8775825620;',
    'trig-float': 'volatile float x=0.5f; float s=sinf(x),c=cosf(x); return s<0.47942f || s>0.47943f || c<0.87758f || c>0.87759f;',
    'log-pow': 'volatile double x=2,y=4; double z=log(x); return z<0.6931471805 || z>0.6931471807 || pow(x,y)!=16;',
    'gamma': 'volatile double x=-0.5; double z=lgamma(x); return z<1.2655121233 || z>1.2655121237 || signgam!=-1;',
    'heap': 'unsigned char *p=malloc(24); if(!p)return 1; for(int i=0;i<24;i++)p[i]=i; p=realloc(p,64); if(!p)return 2; for(int i=0;i<24;i++)if(p[i]!=i)return 3; free(p); p=calloc(12,3); if(!p)return 4; for(int i=0;i<36;i++)if(p[i])return 5; free(p); return 0;',
    'snprintf-integer': 'char b[32]; int n=snprintf(b,sizeof b,"%d:%04x",-123,42); static const char expected[]="-123:002a"; if(n!=9)return 1; for(int i=0;i<10;i++)if(b[i]!=expected[i])return 2; return 0;',
    'snprintf-double': 'char b[32]; volatile double x=1.25; int n=snprintf(b,sizeof b,"%.2f",x); return n!=4 || b[0]!=49 || b[1]!=46 || b[2]!=50 || b[3]!=53 || b[4]!=0;',
}


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--work',type=Path,required=True)
    ap.add_argument('--libgcc',type=Path)
    ap.add_argument('--output',type=Path)
    ap.add_argument('--profiles',type=Path,help='JSON map of named include flags and archive paths')
    ap.add_argument('--math-only',action='store_true')
    ap.add_argument('--check-errno',action='store_true',help='profile flags must define expected errno behavior')
    ap.add_argument('--probes',nargs='+',choices=list(PROBES),help='selected probes only')
    a=ap.parse_args(); w=a.work.resolve(); out=a.output.resolve() if a.output else w/'picolibc-investigation/probes';out.mkdir(parents=True,exist_ok=True)
    pre=str(w/'install/bin/m68k-elf-'); gcc=pre+'gcc'; ld=pre+'ld'
    libgcc=a.libgcc.resolve() if a.libgcc else Path(run([gcc,'-print-libgcc-file-name']).strip())
    base=w/'install/m68k-elf/lib'; nano=w/'nano-investigation/build/m68k-elf/newlib'; pico=w/'picolibc-investigation/install'
    profiles={
        'standalone': ([],[base/'libm.a',base/'libos3k-support.a']),
        'nano': (['-D__SINGLE_THREAD__','-isystem',nano/'targ-include','-isystem',w/'newlib-4.2.0.20211231/newlib/libc/include'],[nano/'libm.a',nano/'libc.a']),
        'picolibc': (['-isystem',pico/'include'],[pico/'lib/libc.a']),
    }
    if a.profiles:
        profiles={name:(entry.get('includes',[]),entry['libraries']) for name,entry in json.loads(a.profiles.read_text()).items()}
    header=out/'header.s';header.write_text(HEADER)
    run([pre+'as','-m68000',header,'-o',out/'header.o'])
    run([gcc,'-c',HERE/'crt0-native.S','-o',out/'crt.o'])
    # These are integration stubs, not a heap or a firmware implementation.
    stubs=out/'stubs.c';stubs.write_text('int _write(int f,const void*p,int n){return -1;} int _read(int f,void*p,int n){return -1;} int _close(int f){return -1;} int _fstat(int f,void*p){return -1;} int _isatty(int f){return 0;} int _lseek(int f,int o,int w){return -1;} void *_sbrk(int n){return (void*)-1;} void _exit(int n){for(;;){}}\n')
    with stubs.open('a') as f:
        f.write('int errno;\n' + ''.join('__typeof__(_'+n+') '+n+' __attribute__((alias("_'+n+'")));\n' for n in ['write','read','close','fstat','isatty','lseek','sbrk']))
    run([gcc,'-Os','-ffunction-sections','-fdata-sections','-c',stubs,'-o',out/'stubs.o'])
    heap=out/'heap-stubs.c'
    heap.write_text(stubs.read_text().replace('void *_sbrk(int n){return (void*)-1;}', 'static unsigned char arena[4096] __attribute__((aligned(8))); static int used; void *_sbrk(int n){if(n<0 || n>4096-used)return (void*)-1; void *p=arena+used; used+=n; return p;}'))
    run([gcc,'-Os','-ffunction-sections','-fdata-sections','-c',heap,'-o',out/'heap-stubs.o'])
    rows=[]
    for profile,(inc,libs) in profiles.items():
        for name,body in PROBES.items():
            if a.probes and name not in a.probes:continue
            if name.startswith('errno-') and not a.check_errno:continue
            if a.math_only and (name.startswith('snprintf') or name=='heap'):continue
            if profile=='standalone' and (name.startswith('snprintf') or name=='heap'):continue
            d=out/(profile+'-'+name);d.mkdir(exist_ok=True)
            src=d/'probe.c';src.write_text('#include <math.h>\n#include <stdio.h>\n#include <errno.h>\n#include <stdlib.h>\nint BwProcessMessage(int msg,int arg,void*param){'+body+'}\n')
            run([gcc,'-Os','-fno-builtin','-ffunction-sections','-fdata-sections',*inc,'-c',src,'-o',d/'probe.o'])
            extra=['-u','_printf_float'] if profile=='nano' and name=='snprintf-double' else []
            # Integer is Picolibc's configured default; select double explicitly.
            if profile=='picolibc' and name=='snprintf-double':
                shim=d/'format-shim.c'
                shim.write_text('#include <stdio.h>\n#include <stdarg.h>\nextern int __d_vfprintf(FILE*, const char*, va_list);\nint __wrap_vfprintf(FILE*f,const char*s,va_list a){return __d_vfprintf(f,s,a); }\n')
                run([gcc,'-Os',*inc,'-c',shim,'-o',d/'format-shim.o'])
                extra=['--wrap=vfprintf',d/'format-shim.o']
            if profile=='nano' and not (name.startswith('snprintf') or name=='heap'):
                libs=[base/'libm.a',base/'libos3k-support.a']
            elif profile=='nano':
                libs=[nano/'libm.a',nano/'libc.a']
            image=d/'probe.elf'
            try:
                run([ld,'--os3k','--os3k-size-placement','--gc-sections','--emit-relocs','-static','-T',HERE/'os3k-native.lds',out/'header.o',out/'crt.o',d/'probe.o',out/('heap-stubs.o' if name=='heap' else 'stubs.o'),*extra,'--start-group',*libs,libgcc,'--end-group','-Map='+str(d/'probe.map'),'-o',image])
            except RuntimeError as e:
                row={'profile':profile,'probe':name,'link_error':str(e)}
                rows.append(row);print(json.dumps(row),flush=True);continue
            v=symbols(elf(image));ram=max(512,v['__os3k_ram_size']);entry=v['Os3kEntry'];flat=d/'probe.bin'
            run([pre+'objcopy','-O','binary',image,flat])
            asm='.text\n.globl _start\n_start:\n'
            for idx in (1,2):
                asm+=f' lea ram{idx},%a5\n lea image{idx}+{entry},%a4\n clr.l -(%sp)\n clr.l -(%sp)\n move.l #24,-(%sp)\n jsr (%a4)\n lea 12(%sp),%sp\n tst.l %d0\n bne fail\n'
            asm+=' moveq #0,%d1\n bra exit\nfail: move.l %d0,%d1\nexit: moveq #1,%d0\n trap #0\n.balign 2\n'
            asm+=f'image1: .incbin "{flat}"\n.space 514\nimage2: .incbin "{flat}"\n.bss\n.balign 4\nram1: .space {ram}\n.space 256\nram2: .space {ram}\n'
            (d/'driver.s').write_text(asm)
            run(['m68k-linux-gnu-as','-m68000',d/'driver.s','-o',d/'driver.o'])
            run(['m68k-linux-gnu-ld','-static',d/'driver.o','-o',d/'driver'])
            p=subprocess.run(['qemu-m68k','-cpu','m68000',str(d/'driver')],capture_output=True,timeout=30)
            row={'profile':profile,'probe':name,'rom':v['__os3k_rom_size'],'ram':v['__os3k_ram_size'],'exit':p.returncode,'stderr':p.stderr.decode()}
            rows.append(row);print(json.dumps(row),flush=True)
    result={'rows':rows,'libgcc_sha256':hashlib.sha256(libgcc.read_bytes()).hexdigest()}
    (out/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    for row in rows:
        if 'link_error' in row:
            if row['profile']=='nano' and row['probe'] in ('heap','snprintf-integer','snprintf-double'):
                continue
            raise RuntimeError('unexpected link failure: '+str(row))
        if row['exit']:
            if not a.libgcc and row['probe'].startswith('fix-') and row['exit']==1:
                continue  # Known failures in the installed pre-fix runtime.
            raise RuntimeError('unexpected execution failure: '+str(row))


if __name__=='__main__':main()
