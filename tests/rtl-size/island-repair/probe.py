#!/usr/bin/env python3
"""Reproduce an island failure with caches toggled and prediction/ld evidence."""
import argparse,gzip,hashlib,json,os,sys,re,tempfile
from pathlib import Path
from types import SimpleNamespace
from contextlib import nullcontext
HERE=Path(__file__).resolve().parent
EXP=HERE.parent;ART=EXP/'build/artifacts';WORK=EXP/'build/source'
sys.path.insert(0,str(EXP));import run as experiment

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--tag',default='');ap.add_argument('--ordered-archive',action='store_true');ap.add_argument('--normal',action='store_true');ap.add_argument('--mode',choices=['on','off'],default='on');ap.add_argument('--uncached',action='store_true');ap.add_argument('--current',action='store_true');ap.add_argument('--variant',default='basic');ap.add_argument('--anchored',action='store_true');ap.add_argument('--retain',nargs='*',default=[]);args=ap.parse_args()
    name=('current-'if args.current else'baseline-')+('uncached'if args.uncached else'cached')+'-'+args.variant+('-anchored'if args.anchored else'')+('-retained'if args.retain else'')+('-ordered'if args.ordered_archive else'')+('-normal'if args.normal else'')+('-off'if args.mode=='off'else'')+('-'+args.tag if args.tag else'')
    out=EXP/'build/island-repair'/name;out.mkdir(parents=True,exist_ok=True)
    env=experiment.environment(args.mode);env.update(OS3K_LAYOUT_CACHE=str(int(not args.uncached)),OS3K_RENDER_CACHE=str(int(not args.uncached)))
    os.environ.clear();os.environ.update(env)
    sys.path.insert(0,str((experiment.ROOT if args.current else WORK)/'tools'))
    import relative_calls as adapter,full_search,pc_islands
    from elf_reader import Image,GOT_OFFSETS,R_68K_PC16
    adapter.ROOT=WORK
    if args.retain:
        import order_solver
        evaluate=order_solver.LayoutResults.evaluate
        def retained(cache,*a,**kw):
            result=evaluate(cache,*a,**kw)
            result['disabled'].update(args.retain);result['rom_labels'].difference_update(args.retain)
            return result
        order_solver.LayoutResults.evaluate=retained
    reg=out/'registry';reg.mkdir(exist_ok=True)
    with gzip.open(ART/args.mode/'records.json.gz','rt')as f:records=json.load(f)
    for key,record in records.items():(reg/(key+'.json')).write_text(json.dumps(record))
    adapter.REGISTRY=reg
    case=f'applets/MicroPython/build/{args.variant}/MicroPython.elf'
    original=ART/'off'/case
    report=json.loads(Path(str(original)+'.calls.json').read_text());state=json.loads(Path(str(original)+'.order.json').read_text())
    split=sorted((g for g in state['groups']if 'input_section'in g),key=lambda g:int(g['id'][1:]))
    sections=[dict(name=g['input_section'],provider=g['provider'])for g in split]
    context=dict(phase='selected',model=SimpleNamespace(sections=sections,layout_sections=sections),order=[int(x[1:])for x in state['order']if x.startswith('s')and x[1:].isdigit()],parent_order=state['order'],report={})
    evidence=dict(environment=env,plans=[],failed_links=[])
    native_plan=pc_islands.plan
    def traced_plan(image,records,state,*a,**kw):
        if args.anchored:
            anchor=EXP/'build/island-repair'/('baseline-cached-'+args.variant)/'MicroPython.elf'
            actual=Image(anchor);state=json.loads(Path(str(anchor)+'.order.json').read_text())
            labels={s['label']for rec,_,_ in records for s in rec['sites']}
            places={actual.values[label]+2:label for label in labels if label in actual.values}
            disabled={places[rel.offset]for rel in actual.relocations if rel.kind in GOT_OFFSETS and rel.offset in places}
            image=SimpleNamespace(values=actual.values,sections=actual.sections,relocations=actual.relocations,direct_ranges=[dict(source=rel.offset,target=rel.target)for rel in actual.relocations if rel.kind==R_68K_PC16])
            a=(disabled,*a[1:])
        plans,detail=native_plan(image,records,state,*a,**kw)
        moved,addresses=pc_islands._placement(image,state,plans)
        evidence['plans'].append(dict(detail=detail,refs=[dict(ref,old=ref['target']-ref['source'],predicted_source=moved(ref['source']),predicted_target=moved(ref['target']),predicted_delta=moved(ref['target'])-moved(ref['source']))for ref in image.direct_ranges],state=state,plans=plans))
        return plans,detail
    pc_islands.plan=traced_plan
    native_run=adapter.run
    extraction={}
    def traced_run(command,*a,**kw):
        command=list(command)
        is_ld=str(command[0])==adapter.LD
        discovery=is_ld and '-Map' in command and str(command[command.index('-Map')+1]).endswith('.discovery.map')
        saved={}
        if args.ordered_archive and is_ld and not discovery:
            for archive,members in extraction.items():
                if archive not in command:continue
                archive_path=Path(archive);saved[archive]=archive_path.read_bytes()
                with tempfile.TemporaryDirectory(dir=out) as td:
                    files=[]
                    for member in members:
                        target=Path(td)/member
                        target.write_bytes(native_run([adapter.AR,'p',archive,member],capture_output=True).stdout)
                        files.append(target)
                    archive_path.unlink()
                    native_run([adapter.AR,'rcs',archive,*files],check=True,capture_output=True)
                index=command.index(archive)
                command[index:index+1]=['--whole-archive',archive,'--no-whole-archive']
        try:result=native_run(command,*a,**kw)
        finally:
            for archive,data in saved.items():Path(archive).write_bytes(data)
        if args.ordered_archive and discovery and not result.returncode:
            extraction.clear()
            text=Path(command[command.index('-Map')+1]).read_text().split('Discarded input sections')[0]
            for archive,member in re.findall(r'^(/[^\n]+\.a)\(([^()]+)\)\s*$',text,re.M):
                if archive in command and member not in extraction.setdefault(archive,[]):extraction[archive].append(member)
            evidence['ordered_extraction']=extraction.copy()
        if result.returncode and str(command[0])==adapter.LD:
            diag=out/('rejected-'+str(len(evidence['failed_links']))+'.elf')
            diagnostic=list(command);diagnostic[diagnostic.index('-o')+1]=str(diag);diagnostic+=['--noinhibit-exec']
            diagnostic_result=native_run(diagnostic,capture_output=True,text=True)
            faults=[]
            if diag.exists():
                e=Image(diag)
                for rel in e.relocations:
                    if rel.kind==5 and not -32768<=rel.target-rel.offset<=32767:
                        label=next((n for n,v in e.values.items()if n.startswith('__bw_call_') and (v+2==rel.offset or n.endswith('__ea')and v==rel.offset)),None)
                        faults.append(dict(offset=rel.offset,target=rel.target,delta=rel.target-rel.offset,symbol=rel.symbol.name,label=label))
            evidence['failed_links'].append(dict(code=result.returncode,stderr=result.stderr,diagnostic=str(diag),faults=faults))
        return result
    adapter.run=traced_run
    invocation=report['invocation'].copy();output=out/'MicroPython.elf';invocation[invocation.index('-o')+1]=str(output)
    before=Path.cwd();os.chdir(report['cwd'])
    try:
        with (nullcontext() if args.normal else full_search.phase(context)):code=adapter.package(invocation)
    finally:os.chdir(before)
    final=json.loads(Path(str(output)+'.calls.json').read_text());img=Image(output)
    evidence.update(code=code,image_sha256=experiment.sha(output.with_suffix('.OS3KApp')),sizes={k:img.values['__os3k_'+k+'_size']for k in ['rom','ram','got']},islands=final['fast_layout']['pc_islands'])
    experiment.save(out/'results.json',evidence)
    print(name,'failures',len(evidence['failed_links']),evidence['sizes'],evidence['image_sha256'],flush=True)
    for failed in evidence['failed_links']:
        print(failed['stderr'])
        for ref in failed['faults'][:8]:
            predicted=next((r for p in evidence['plans']for r in p['refs']if r.get('label')==ref.get('label')),None)
            print('FAULT',ref,'PREDICTED',predicted)
if __name__=='__main__':main()
