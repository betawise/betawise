#!/usr/bin/env python3
"""Relink the exact original objects with the off build's section order pinned."""
import argparse,gzip,hashlib,json,os,subprocess,sys
from pathlib import Path
from types import SimpleNamespace
import run as experiment
from elftools.elf.elffile import ELFFile
HERE=experiment.HERE;ART=experiment.ART;WORK=experiment.WORK

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--only',nargs='*');ap.add_argument('--trace',action='store_true');args=ap.parse_args()
    output_root=ART/('pinned-trace'if args.trace else'pinned')
    report_file=HERE/('pinned-trace-results.json'if args.trace else'pinned-results.json')
    baseline=json.loads((HERE/'results.json').read_text());rows=[]
    os.environ.clear();os.environ.update(experiment.environment('off'))
    sys.path.insert(0,str(WORK/'tools'))
    import relative_calls,full_search
    failed=[]
    native_run=relative_calls.run
    if args.trace:
        def traced_run(command,*a,**kw):
            result=native_run(command,*a,**kw)
            if result.returncode:failed.append(dict(command=list(map(str,command)),code=result.returncode,stderr=getattr(result,'stderr',None),stdout=getattr(result,'stdout',None)))
            return result
        relative_calls.run=traced_run
    for mode in ['off','on']:
        os.environ.clear();os.environ.update(experiment.environment(mode))
        registry=output_root/mode/'registry';registry.mkdir(parents=True,exist_ok=True)
        with gzip.open(ART/mode/'records.json.gz','rt')as f:records=json.load(f)
        for key,record in records.items():(registry/(key+'.json')).write_text(json.dumps(record))
        relative_calls.REGISTRY=registry
        for row in baseline['images']:
            name=row['image']
            if not name.startswith('applets/')or(args.only and not any(x in name for x in args.only)):continue
            original=ART/'off'/name;report=json.loads(Path(str(original)+'.calls.json').read_text());state=json.loads(Path(str(original)+'.order.json').read_text())
            split=[g for g in state['groups']if 'input_section'in g]
            split.sort(key=lambda g:int(g['id'][1:]))
            sections=[dict(name=g['input_section'],provider=g['provider'])for g in split]
            assert [g['id']for g in split]==['s'+str(i)for i in range(len(split))]
            preferred=[int(key[1:])for key in state['order']if key.startswith('s')and key[1:].isdigit()]
            context=dict(phase='selected',model=SimpleNamespace(sections=sections,layout_sections=sections),order=preferred,parent_order=state['order'],report={})
            output=output_root/mode/name;output.parent.mkdir(parents=True,exist_ok=True)
            invocation=report['invocation'].copy();invocation[invocation.index('-o')+1]=str(output)
            before=Path.cwd();os.chdir(report['cwd'])
            log=Path(str(output)+'.log')
            # Capture tool diagnostics without changing the package/solver code.
            old_stdout=os.dup(1);old_stderr=os.dup(2)
            try:
                with log.open('w')as stream:
                    os.dup2(stream.fileno(),1);os.dup2(stream.fileno(),2)
                    with full_search.phase(context):code=relative_calls.package(invocation)
            finally:
                os.dup2(old_stdout,1);os.dup2(old_stderr,2);os.close(old_stdout);os.close(old_stderr);os.chdir(before)
            if code:raise RuntimeError(str(log))
            actual=json.loads(Path(str(output)+'.order.json').read_text())
            # Native object mode may use parent groups without splitting (bulk
            # resources); section IDs must match exactly whenever split.
            assert actual['order']==state['order'],(name,'section order changed')
            signature=lambda value:{g['id']:(g['origin'],g.get('input_section'),g['sha256'])for g in value['groups']}
            assert signature(actual)==signature(state),(name,'section identity changed')
            with output.open('rb')as f:
                e=ELFFile(f);v={s.name:s['st_value']for s in e.get_section_by_name('.symtab').iter_symbols()}
            image=output.with_suffix('.OS3KApp')
            item=dict(mode=mode,image=name,rom=v['__os3k_rom_size'],ram=v['__os3k_ram_size'],got=v['__os3k_got_size'],sha256=experiment.sha(image),same_as_normal_off=experiment.sha(image)==experiment.sha(original.with_suffix('.OS3KApp')),order_identical=True)
            rows.append(item);experiment.save(report_file,dict(status='running',images=rows));print(mode,name,item['rom'],item['ram'],item['got'],item['same_as_normal_off'],flush=True)
    off={r['image']:r for r in rows if r['mode']=='off'};on={r['image']:r for r in rows if r['mode']=='on'};assert off.keys()==on.keys()
    deltas=[dict(image=k,off={n:off[k][n]for n in ['rom','ram','got']},on={n:on[k][n]for n in ['rom','ram','got']},delta={n:on[k][n]-off[k][n]for n in ['rom','ram','got']},off_matches_normal=off[k]['same_as_normal_off'])for k in off]
    experiment.save(report_file,dict(status='passed',policy='off section order pinned identically for both modes; normal checked rewrites/ranges/islands retained',images=rows,deltas=deltas,failed_subprocesses=failed))
if __name__=='__main__':main()
