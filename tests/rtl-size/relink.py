#!/usr/bin/env python3
"""Repeat the complete normal-policy A/B using frozen GCC 12 canonical objects."""
import argparse,csv,gzip,json,os,shutil,sys,time
from pathlib import Path
import run as experiment
HERE=experiment.HERE;WORK=experiment.WORK;ART=experiment.ART
DEST=HERE/'build/fixed-order'

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--only',nargs='*');args=ap.parse_args()
    DEST.mkdir(parents=True,exist_ok=True)
    tools=DEST/'tools'
    if not tools.exists():
        shutil.copytree(experiment.ROOT/'tools',tools,ignore=shutil.ignore_patterns('__pycache__'))
        (DEST/'os3k').symlink_to(WORK/'os3k',target_is_directory=True)
        experiment.save(DEST/'tools-manifest.json',{p.name:experiment.sha(p)for p in tools.iterdir()if p.is_file()})
    manifest=json.loads((DEST/'tools-manifest.json').read_text())
    assert all(experiment.sha(tools/n)==v for n,v in manifest.items())
    source=experiment.verify()
    originals=json.loads((ART/'on/objects.json').read_text())
    assert originals==json.loads((ART/'off/objects.json').read_text())
    assert all(experiment.sha(WORK/n)==v for n,v in originals.items())
    baseline=json.loads((HERE/'results.json').read_text())
    environments={mode:experiment.environment(mode)for mode in ['off','on']}
    os.environ.clear();os.environ.update(environments['off'])
    sys.path.insert(0,str(tools))
    import relative_calls as adapter
    from elf_reader import Image
    adapter.ROOT=WORK
    rows=[];registry=DEST/'registry';registry.mkdir(exist_ok=True)
    for mode in ['off','on']:
        os.environ.clear();os.environ.update(environments[mode])
        for p in registry.glob('*.json'):p.unlink()
        with gzip.open(ART/mode/'records.json.gz','rt')as f:records=json.load(f)
        for key,record in records.items():(registry/(key+'.json')).write_text(json.dumps(record))
        adapter.REGISTRY=registry
        for row in baseline['images']:
            name=row['image']
            if args.only and not any(part in name for part in args.only):continue
            original=ART/mode/name
            prior=json.loads(Path(str(original)+'.calls.json').read_text())
            output=DEST/mode/name;output.parent.mkdir(parents=True,exist_ok=True)
            reportpath=Path(str(output)+'.calls.json')
            if not Path(str(output)+'.time.json').exists():
                invocation=prior['invocation'].copy();invocation[invocation.index('-o')+1]=str(output)
                before=Path.cwd();os.chdir(prior['cwd']);start=time.monotonic()
                old_stdout=os.dup(1);old_stderr=os.dup(2)
                try:
                    with Path(str(output)+'.log').open('w')as stream:
                        os.dup2(stream.fileno(),1);os.dup2(stream.fileno(),2)
                        code=adapter.package(invocation)
                finally:
                    os.dup2(old_stdout,1);os.dup2(old_stderr,2);os.close(old_stdout);os.close(old_stderr);os.chdir(before)
                if code:raise RuntimeError(str(output)+'.log')
                experiment.save(Path(str(output)+'.time.json'),dict(seconds=time.monotonic()-start))
            report=json.loads(reportpath.read_text());image=Image(output)
            sizes={k:image.values['__os3k_'+k+'_size']for k in ['rom','ram','got']}
            island=report.get('fast_layout',{}).get('pc_islands',{})
            item=dict(mode=mode,image=name,**sizes,sha256=experiment.sha(output.with_suffix('.OS3KApp')),
                links=report.get('total_link_passes'),islands_accepted=island.get('accepted'),pic_retry=island.get('PIC_retry'),
                data_repairs=island.get('data_repair_attempts'),old_sizes=row[mode],
                changed_from_previous={k:sizes[k]-row[mode][k]for k in sizes})
            rows.append(item);experiment.save(DEST/'progress.json',rows)
            print(mode,name,sizes,'PIC retry',item['pic_retry'],flush=True)
    assert experiment.verify()==source
    assert all(experiment.sha(WORK/n)==v for n,v in originals.items())
    off={r['image']:r for r in rows if r['mode']=='off'};on={r['image']:r for r in rows if r['mode']=='on'}
    assert off.keys()==on.keys()
    comparisons=[dict(image=n,off={k:off[n][k]for k in ['rom','ram','got']},on={k:on[n][k]for k in ['rom','ram','got']},
        delta={k:on[n][k]-off[n][k]for k in ['rom','ram','got']},same_image=off[n]['sha256']==on[n]['sha256'])for n in off]
    default=lambda n:all(s not in n for s in ['/BetaWriter/','/FileManager/','/NASB/','/NKJV/'])
    result=dict(status='passed',source_sha256=source,canonical_objects_identical=len(originals),compiler=baseline['compiler'],
        only_changed_setting='OS3K_RTL_HINTS',optimization_eligibility_changed=False,tools_manifest=manifest,
        build_exclusions=baseline['build_failures'],images=comparisons,profiles=rows,
        totals={k:sum(r['delta'][k]for r in comparisons)for k in ['rom','ram','got']},
        default_totals={k:sum(r['delta'][k]for r in comparisons if default(r['image']))for k in ['rom','ram','got']})
    experiment.save(HERE/'fixed-order-results.json',result)
    with (HERE/'fixed-order-sizes.csv').open('w')as f:
        writer=csv.writer(f);writer.writerow(['image',*[p+'_'+k for k in ['rom','ram','got']for p in ['off','on','delta']]])
        for r in comparisons:writer.writerow([r['image'],*[r[p][k]for k in ['rom','ram','got']for p in ['off','on','delta']]])
    print('TOTALS',result['totals'],'DEFAULT',result['default_totals'],flush=True)
if __name__=='__main__':main()
