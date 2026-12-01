#!/usr/bin/env python3
"""Frozen GCC 12 A/B builds: only OS3K_RTL_HINTS changes between profiles."""
import argparse,csv,gzip,hashlib,json,os,shutil,subprocess,sys,time
from pathlib import Path
from elftools.elf.elffile import ELFFile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BUILD=HERE/'build';WORK=BUILD/'source';ART=BUILD/'artifacts'

def sha(path):
    h=hashlib.sha256()
    with path.open('rb')as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2)+'\n')

def ignored(folder,names):
    return [n for n in names if n in {'.git','__pycache__','.relative-calls','build'} or n.startswith('build-') or n.endswith(('.o','.a','.elf','.OS3KApp','.pyc','.original.s','.rtl'))]

def stage():
    if WORK.exists():raise RuntimeError('refusing to replace existing frozen source')
    WORK.mkdir(parents=True)
    names=['tools','os3k','fonts','applets','research/fonts/superscript-3x5.json']
    for name in names:
        src=ROOT/name;dest=WORK/name
        if src.is_dir():shutil.copytree(src,dest,ignore=ignored)
        else:dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dest)
    for src in sorted((ROOT/'research/fonts').iterdir()):
        if src.is_file() and src.suffix in {'.py','.json'}:shutil.copy2(src,WORK/'research/fonts'/src.name)
    shutil.copy2(ROOT/'Makefile.common',WORK/'Makefile.common')
    # Freeze version content, so later tags/working-tree edits cannot skew A/B.
    header=subprocess.check_output([sys.executable,str(ROOT/'os3k/versiongen.py')],cwd=ROOT,text=True)
    generator=WORK/'os3k/versiongen.py'
    generator.write_text('#!/usr/bin/env python3\nprint('+repr(header)+',end="")\n')
    refs={}
    for name in ['UCBLogo','MicroPython','BibleWise']:
        upstream=ROOT/'applets'/name/'upstream'
        refs[name]=subprocess.check_output(['git','-C',str(upstream),'rev-parse','HEAD'],text=True).strip()
    # prepare.py only reads the Logo revision. Private standalone metadata keeps
    # the pinned revision independent of later source-checkout changes.
    gitdir=WORK/'applets/UCBLogo/upstream/.git'
    gitdir.mkdir();(gitdir/'objects').mkdir();(gitdir/'refs').mkdir();(gitdir/'HEAD').write_text(refs['UCBLogo']+'\n')
    (gitdir/'config').write_text('[core]\nrepositoryformatversion = 0\nbare = false\n')
    manifest={str(p.relative_to(WORK)):sha(p)for p in sorted(WORK.rglob('*'))if p.is_file()}
    save(HERE/'source-manifest.json',dict(files=manifest,submodules=refs,version_header=header,source_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),stage_override='versiongen output frozen; private Logo revision metadata'))
    print('Frozen',len(manifest),'files',flush=True)

def verify():
    m=json.loads((HERE/'source-manifest.json').read_text())['files']
    bad=[n for n,v in m.items()if not(WORK/n).is_file()or sha(WORK/n)!=v]
    if bad:raise RuntimeError('frozen source changed: '+str(bad[:10]))
    return hashlib.sha256(json.dumps(m,sort_keys=True).encode()).hexdigest()

def environment(mode):
    env={k:os.environ[k]for k in ['PATH','HOME']if k in os.environ}
    env.update(LANG='C.UTF-8',LC_ALL='C.UTF-8',PYTHONHASHSEED='0',SOURCE_DATE_EPOCH='1795996800',
        CROSS_COMPILE='/usr/bin/m68k-linux-gnu-',HOSTCC='/usr/bin/cc',OS3K_RTL_HINTS=str(int(mode=='on')),
        OS3K_OPTIMIZE='full',OS3K_FIXUPS='1',OS3K_ORDER_SEED='',
        MICROPY_GIT_TAG='v1.29.0',MICROPY_GIT_HASH='0fd6c57',TMPDIR=str(BUILD/'tmp'))
    (BUILD/'tmp').mkdir(exist_ok=True)
    return env

def clean():
    # Only disposable generated outputs inside this experiment's private tree.
    for directory,dirs,files in os.walk(WORK,topdown=True):
        for name in list(dirs):
            if name in {'build','.relative-calls','__pycache__'} or name.startswith('build-'):
                shutil.rmtree(Path(directory)/name);dirs.remove(name)

def targets():
    result=[('SDK','os3k',[]),('fonts','fonts',[])]
    for app in ['HelloWorld','DebugTool','FileManager','UCBLogo','CoWriterBetaWise']:
        result.append((app,'applets/'+app,[]))
    for version in ['KJV','NKJV','ESV','NIV','NASB','CSB']:
        result.append(('BibleWise-'+version,'applets/BibleWise',['VERSION='+version]))
    result.extend([('MicroPython','applets/MicroPython',[]),('BetaWriter-private','applets/BetaWriter',['PRODUCTION=0']),('BetaWriter-a000','applets/BetaWriter',['PRODUCTION=1']),('EhBASIC','applets/EhBASIC',[])])
    return result

def collect(mode):
    dest=ART/mode;rows=[]
    for elf in sorted(WORK.glob('applets/**/build/**/*.elf'))+sorted(WORK.glob('fonts/build/**/*.elf')):
        image=elf.with_suffix('.OS3KApp')
        if not image.exists():continue
        with elf.open('rb')as f:
            e=ELFFile(f);values={s.name:s['st_value']for s in e.get_section_by_name('.symtab').iter_symbols()}
        rel=str(elf.relative_to(WORK));target=dest/rel;target.parent.mkdir(parents=True,exist_ok=True)
        for suffix in ['', '.calls.json','.order.json','.package.json']:
            src=Path(str(elf)+suffix)
            if src.exists():shutil.copy2(src,Path(str(target)+suffix))
        shutil.copy2(image,target.with_suffix('.OS3KApp'))
        callpath=Path(str(elf)+'.calls.json');calls=json.loads(callpath.read_text())if callpath.exists()else{}
        cleanup=calls.get('tst_cleanup',{});fold=cleanup.get('operand_folding',{});live=cleanup.get('asm_liveness',{})
        regs=[s for s in live.get('sites',[])if s.get('scratch') and s['proof'].get(s['scratch'])=='rtl-free']
        row=dict(image=rel,rom=values['__os3k_rom_size'],ram=values['__os3k_ram_size'],got=values['__os3k_got_size'],
            image_sha256=sha(image),elf_sha256=sha(elf),folded=fold.get('folded',0),fold_rtl_proofs=fold.get('rtl_proofs',0),
            fold_bytes_removed=fold.get('instruction_bytes_removed',0),stack_pairs=live.get('stack_pairs_replaced',0),
            rtl_stack_pairs=len(regs),tst_removed=cleanup.get('removed_live_tst',0),direct=calls.get('direct',0),fallback=calls.get('fallback',0),
            a5=cleanup.get('a5_cleanup',{}),rtl_stack_sites=regs)
        rows.append(row)
    objects={str(p.relative_to(WORK)):sha(p)for p in sorted(WORK.rglob('*.o'))if '/build/'in str(p) and '/.relative-calls/'not in str(p)}
    save(dest/'objects.json',objects)
    headers={str(p.relative_to(WORK)):sha(p)for p in sorted(WORK.rglob('*.h'))if '/build/'in str(p)}
    save(dest/'headers.json',headers)
    registry=WORK/'.relative-calls'
    records={p.stem:json.loads(p.read_text())for p in registry.glob('*.json')}
    with gzip.open(dest/'records.json.gz','wt')as f:json.dump(records,f)
    save(dest/'sizes.json',rows)
    return rows,len(records)

def run(mode):
    version=subprocess.check_output(['/usr/bin/m68k-linux-gnu-gcc','-dumpfullversion'],text=True).strip()
    if not version.startswith('12.'):raise RuntimeError('requires GCC 12, got '+version)
    identity=subprocess.check_output(['/usr/bin/m68k-linux-gnu-gcc','-v'],stderr=subprocess.STDOUT,text=True)
    verify();clean();verify();dest=ART/mode;dest.mkdir(parents=True,exist_ok=True);env=environment(mode)
    report=dict(status='running',mode=mode,compiler=identity,source_sha256=verify(),environment=env,targets=[])
    save(dest/'run.json',report)
    for name,folder,args in targets():
        start=time.monotonic();log=dest/(name+'.log')
        command=['make','--no-print-directory','-j2','-C',str(WORK/folder),*args]
        with log.open('w')as f:r=subprocess.run(command,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=3600)
        report['targets'].append(dict(name=name,code=r.returncode,seconds=time.monotonic()-start,command=command,log=str(log)))
        save(dest/'run.json',report);print(mode,name,r.returncode,round(time.monotonic()-start,1),flush=True)
        if r.returncode and name in ['SDK','fonts']:raise RuntimeError('core build failed: '+str(log))
    rows,n=collect(mode);report.update(status='complete',images=len(rows),records=n,final_source_sha256=verify());save(dest/'run.json',report)
    print(mode,'images',len(rows),'records',n,flush=True)

def compare():
    a=json.loads((ART/'off/sizes.json').read_text());b=json.loads((ART/'on/sizes.json').read_text());off={r['image']:r for r in a};on={r['image']:r for r in b};assert off.keys()==on.keys()
    ra=json.loads((ART/'off/run.json').read_text());rb=json.loads((ART/'on/run.json').read_text())
    assert ra['source_sha256']==rb['source_sha256']==verify();assert ra['compiler']==rb['compiler']
    assert {x['name']:x['code']for x in ra['targets']}=={x['name']:x['code']for x in rb['targets']}
    ea=ra['environment'].copy();eb=rb['environment'].copy();ea.pop('OS3K_RTL_HINTS');eb.pop('OS3K_RTL_HINTS');assert ea==eb
    oa=json.loads((ART/'off/objects.json').read_text());ob=json.loads((ART/'on/objects.json').read_text());assert oa.keys()==ob.keys()
    changed_objects=[n for n,v in oa.items()if ob[n]!=v]
    assert not changed_objects,('canonical compiler objects changed',changed_objects[:10])
    ha=json.loads((ART/'off/headers.json').read_text());hb=json.loads((ART/'on/headers.json').read_text());assert ha==hb
    rows=[]
    for key in off:
        x,y=off[key],on[key]
        rows.append(dict(image=key,off={k:x[k]for k in ['rom','ram','got']},on={k:y[k]for k in ['rom','ram','got']},delta={k:y[k]-x[k]for k in ['rom','ram','got']},
            same_image=x['image_sha256']==y['image_sha256'],additional={k:y[k]-x[k]for k in ['folded','fold_bytes_removed','stack_pairs','tst_removed','direct']},rtl_fold_proofs=y['fold_rtl_proofs'],rtl_stack_pairs=y['rtl_stack_pairs']))
    result=dict(status='measured',source_sha256=verify(),compiler=ra['compiler'],optimization_eligibility_changed=False,
        settings_identical_except='OS3K_RTL_HINTS',canonical_objects=len(oa),changed_canonical_objects=changed_objects,generated_headers_identical=True,
        build_failures={m:[t for t in r['targets']if t['code']]for m,r in [('off',ra),('on',rb)]},images=rows,
        totals={k:dict(off=sum(x['off'][k]for x in rows),on=sum(x['on'][k]for x in rows),delta=sum(x['delta'][k]for x in rows))for k in ['rom','ram','got']})
    save(HERE/'results.json',result)
    with (HERE/'sizes.csv').open('w')as f:
        w=csv.writer(f);w.writerow(['image','off_ROM','on_ROM','delta_ROM','off_RAM','on_RAM','delta_RAM','off_GOT','on_GOT','delta_GOT','RTL_fold_proofs','RTL_stack_pairs','additional_folds','additional_stack_pairs'])
        for x in rows:w.writerow([x['image'],*[v for k in ['rom','ram','got']for v in [x['off'][k],x['on'][k],x['delta'][k]]],x['rtl_fold_proofs'],x['rtl_stack_pairs'],x['additional']['folded'],x['additional']['stack_pairs']])
    print(json.dumps({k:result[k]for k in ['canonical_objects','changed_canonical_objects','totals']},indent=2));print('images',len(rows))

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('action',choices=['stage','off','on','compare','all']);args=ap.parse_args()
    if args.action in ['stage','all']:stage()
    if args.action in ['off','all']:run('off')
    if args.action in ['on','all']:run('on')
    if args.action in ['compare','all']:compare()
