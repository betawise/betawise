"""Reconstruct tagged release sources for symbols; compare bytes before trusting them."""
import io,os,subprocess,tarfile,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
DEST=Path('/tmp/alphasmart-v03-audit');DEST.mkdir(exist_ok=True)
def archive(repo,rev,dest):
    dest.mkdir(parents=True,exist_ok=True)
    raw=subprocess.check_output(['git','-C',str(repo),'archive',rev])
    with tarfile.open(fileobj=io.BytesIO(raw))as t:t.extractall(dest)
archive(REPO,'v0.3',DEST)
for name,rev in [('MicroPython','0fd6c573ea815774668bbb16b8e197c8822368b2'),('UCBLogo','a0215433f07384e4c42fe247525867f11e6f32f7')]:
    archive(REPO/'applets'/name/'upstream',rev,DEST/'applets'/name/'upstream')
# Retain read-only upstream git identity for the pinned prepare step.
gitdir=subprocess.check_output(['git','-C',str(REPO/'applets/UCBLogo/upstream'),'rev-parse','--absolute-git-dir'],text=True).strip()
(DEST/'applets/UCBLogo/upstream/.git').write_text('gitdir: '+gitdir+'\n')
# CI built before v0.3 was tagged: the saved artifact name records v0.2-61-ge2a900a.
(DEST/'os3k/versiongen.py').write_text('#!/usr/bin/env python3\nprint(\'#define BETAWISE_VERSION_MAJOR 0\\n#define BETAWISE_VERSION_MINOR 2\\n#define BETAWISE_VERSION_REVISION "+"\')\n')
bin=DEST/'bin';bin.mkdir(exist_ok=True)
root=Path('/tmp/alphasmart-ubuntu-ci/root')
for tool in ['gcc','cpp']:
    name='m68k-linux-gnu-'+tool+'-13'
    (bin/('audit-'+tool)).write_text('#!/bin/sh\nexec '+str(root/'usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2')+' --library-path '+str(root/'usr/lib/x86_64-linux-gnu')+' '+str(root/'usr/bin'/name)+' -B'+str(bin)+'/'+' -wrapper /tmp/alphasmart-ubuntu-ci/run-subprogram --sysroot='+str(root)+' "$@"\n');(bin/('audit-'+tool)).chmod(0o755)
for tool in ['as','ld','ar','objcopy','readelf','size','strip','nm','objdump']:
    p=bin/('audit-'+tool)
    if p.is_symlink():p.unlink()
    if not p.exists():
        p.write_text('#!/bin/sh\nexec '+str(root/'usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2')+' --library-path '+str(root/'usr/lib/x86_64-linux-gnu')+' '+str(root/'usr/bin'/('m68k-linux-gnu-'+tool))+' \"$@\"\n');p.chmod(0o755)
for name in ['as','ld']:
    p=bin/name
    if p.is_symlink():p.unlink()
    if not p.exists():p.symlink_to(root/'usr/bin'/('m68k-linux-gnu-'+name))
env=os.environ.copy();env.update(MICROPY_GIT_TAG='v1.29.0',MICROPY_GIT_HASH='0fd6c57',SOURCE_DATE_EPOCH='1795220100')
subprocess.run(['make','CROSS_COMPILE='+str(bin/'audit-'),'clean'],cwd=DEST,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
with (HERE/'rebuild.log').open('w')as log:
    r=subprocess.run(['make','-j2','CROSS_COMPILE='+str(bin/'audit-'),'os3k','applets'],cwd=DEST,env=env,stdout=log,stderr=subprocess.STDOUT)
print('build',r.returncode)
(HERE/'rebuild-results.json').write_text(json.dumps(dict(code=r.returncode,path=str(DEST)),indent=2)+'\n')
