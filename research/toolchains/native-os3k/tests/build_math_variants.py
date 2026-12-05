#!/usr/bin/env python3
"""Build isolated Newlib IEEE and generic-C Musl math archives, never install."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess


def run(args, **kw):
    subprocess.run([str(a) for a in args], check=True, **kw)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--work',type=Path,required=True)
    ap.add_argument('--musl-source',type=Path,required=True)
    a=ap.parse_args();w=a.work.resolve();root=w/'math-comparison';root.mkdir(exist_ok=True)
    pre=str(w/'install/bin/m68k-elf-');gcc=pre+'gcc'
    import os
    env=dict(os.environ,PATH=str(w/'install/bin')+os.pathsep+os.environ['PATH'])
    nb=root/'newlib-ieee';nb.mkdir(exist_ok=True)
    if not (nb/'Makefile').exists():
        run([w/'newlib-4.2.0.20211231/configure','--target=m68k-elf','--prefix='+str(nb/'unused-install'),'--disable-multilib','--disable-nls','--disable-newlib-supplied-syscalls','--disable-newlib-multithread','CFLAGS_FOR_TARGET=-Os -ffunction-sections -fdata-sections -D_IEEE_LIBM'],cwd=nb,env=env)
    run(['make','configure-target-newlib'],cwd=nb,env=env)
    run(['make','stmp-targ-include'],cwd=nb/'m68k-elf/newlib',env=env)
    run(['make','-j4','AR_FLAGS=rcs','all'],cwd=nb/'m68k-elf/newlib/libm',env=env)
    regular=w/'build-standalone-math/m68k-elf/newlib/libm'
    run(['make','-j4','AR_FLAGS=rcs','all'],cwd=regular,env=env)
    support=root/'support';support.mkdir(exist_ok=True)
    here=Path(__file__).resolve().parents[1]
    for n in ['math-errno','math-signgam']:
        run([gcc,'-Os','-ffunction-sections','-fdata-sections','-c',here/'runtime'/(n+'.c'),'-o',support/(n+'.o')])
    run([pre+'ar','rcs',support/'libsupport.a',support/'math-errno.o',support/'math-signgam.o'])
    musl=a.musl_source.resolve();out=root/'musl-c99';out.mkdir(exist_ok=True)
    run(['make','ARCH=m68k','obj/include/bits/alltypes.h','obj/include/bits/syscall.h'],cwd=musl)
    # Musl's Linux m68k headers assume 68881 evaluation. Our soft-float SDK
    # evaluates float/double in their declared types; match the compiler.
    overlay=out/'include/bits';overlay.mkdir(parents=True,exist_ok=True)
    float_h=(musl/'arch/m68k/bits/float.h').read_text().replace('#define FLT_EVAL_METHOD 2','#define FLT_EVAL_METHOD __FLT_EVAL_METHOD__')
    (overlay/'float.h').write_text(float_h)
    alltypes=(musl/'obj/include/bits/alltypes.h').read_text().replace('#if __mcffpu__','#if __mcffpu__ || __FLT_EVAL_METHOD__ == 0')
    (overlay/'alltypes.h').write_text(alltypes)
    flags=['-Os','-std=c99','-ffreestanding','-fexcess-precision=standard','-frounding-math','-ffunction-sections','-fdata-sections','-fno-builtin','-nostdinc','-D_GNU_SOURCE','-D__signgam=os3k_musl_signgam','-include',musl/'src/include/features.h']
    for inc in [out/'include',musl/'arch/m68k',musl/'arch/generic',musl/'obj/include',musl/'src/internal',musl/'include']:
        flags+=['-I',inc]
    check=out/'evaluation.c'
    check.write_text('#include <math.h>\n_Static_assert(sizeof(float_t)==4,"SDK float evaluation");\n_Static_assert(sizeof(double_t)==8,"SDK double evaluation");\n')
    run([gcc,*flags,'-c',check,'-o',out/'evaluation.o'])
    objects=out/'objects';objects.mkdir(exist_ok=True)
    sources=sorted((musl/'src/math').glob('*.c'))
    def compile_source(src):
        obj=objects/(src.stem+'.o')
        if src.name=='signgam.c':
            local=out/'signgam.c'
            local.write_text(src.read_text().replace('weak_alias(__signgam, signgam);','weak_alias(os3k_musl_signgam, signgam);'))
            src=local
        p=subprocess.run([str(x) for x in [gcc,*flags,'-c',src,'-o',obj]],capture_output=True,text=True)
        if p.returncode:raise RuntimeError(str(src)+'\n'+p.stderr)
        return obj
    with ThreadPoolExecutor(max_workers=4) as pool:objs=list(pool.map(compile_source,sources))
    run([pre+'ar','rcs',out/'libm.a',*objs])
    bridge=out/'bridge.c';bridge.write_text('extern int os3k_musl_signgam; int *__signgam(void){return &os3k_musl_signgam;}\n')
    run([gcc,'-Os','-ffunction-sections','-fdata-sections','-c',bridge,'-o',out/'bridge.o'])
    run([pre+'ar','rcs',out/'libsupport.a',out/'bridge.o',support/'math-errno.o'])
    (out/'build.json').write_text(json.dumps({'flags':list(map(str,flags)),'objects':len(objs),'float_eval_method':'compiler __FLT_EVAL_METHOD__','arch_specific_math':'generic C only'},indent=2)+'\n')
    profiles={
        'newlib': {'libraries':[str(regular/'libm.a'),str(support/'libsupport.a')]},
        'newlib-ieee': {'includes':['-D_IEEE_LIBM'], 'libraries':[str(nb/'m68k-elf/newlib/libm/libm.a'),str(support/'libsupport.a')]},
        'picolibc': {'includes':['-isystem',str(w/'picolibc-investigation/install/include')], 'libraries':[str(w/'picolibc-investigation/install/lib/libc.a')]},
        'musl': {'libraries':[str(out/'libm.a'),str(out/'libsupport.a')]},
    }
    noerrno=root/'pico-noerrno/install'
    if (noerrno/'lib/libc.a').is_file():
        profiles['picolibc-noerrno']={'includes':['-isystem',str(noerrno/'include')], 'libraries':[str(noerrno/'lib/libc.a')]}
    (root/'profiles.json').write_text(json.dumps(profiles,indent=2)+'\n')
    for name,entry in profiles.items():
        entry['includes']=entry.get('includes',[])+[
            '-DEXPECT_MATH_ERRNO='+str(int(name in ('newlib','picolibc'))),
            '-DEXPECT_LDEXP_ERRNO='+str(int(name in ('newlib','newlib-ieee','picolibc')))]
    (root/'profiles-errors.json').write_text(json.dumps(profiles,indent=2)+'\n')
    print('PASS standalone Musl math build:',len(objs),'objects')


if __name__=='__main__':main()
