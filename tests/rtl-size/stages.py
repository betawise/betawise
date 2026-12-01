#!/usr/bin/env python3
"""Measure one cumulative RTL extension on the same canonical GCC12 objects."""
import argparse,gzip,json,os,shutil,sys,time
from pathlib import Path
import run as experiment
HERE=experiment.HERE;WORK=experiment.WORK;ART=experiment.ART

def main():
 p=argparse.ArgumentParser();p.add_argument('stage');p.add_argument('--previous');p.add_argument('--audit',action='store_true');p.add_argument('--metadata-only',action='store_true');p.add_argument('--compare-metadata');p.add_argument('--baseline-tools',action='store_true');p.add_argument('--retain-previous-order',action='store_true');p.add_argument('--reuse-metadata');p.add_argument('--seed-stage');a=p.parse_args()
 destination=Path('/tmp/alphasmart-rtl-stages')/a.stage;destination.mkdir(parents=True,exist_ok=True)
 tools=destination/'tools'
 if not tools.exists():
  shutil.copytree(HERE/'build/fixed-order/tools' if a.baseline_tools else experiment.ROOT/'tools',tools,ignore=shutil.ignore_patterns('__pycache__'))
  (destination/'os3k').symlink_to(WORK/'os3k',target_is_directory=True)
  experiment.save(destination/'tools-manifest.json',{p.name:experiment.sha(p)for p in tools.iterdir()if p.is_file()})
 assert all(experiment.sha(tools/n)==v for n,v in json.loads((destination/'tools-manifest.json').read_text()).items())
 env=experiment.environment('on');env['TMPDIR']=str(destination/'tmp');Path(env['TMPDIR']).mkdir(exist_ok=True)
 os.environ.clear();os.environ.update(env);sys.path.insert(0,str(tools))
 import rtl_hints,compiler_records,relative_calls as adapter
 from elf_reader import Image
 adapter.ROOT=WORK
 with gzip.open(ART/'on/records.json.gz','rt')as f:old=json.load(f)
 registry=destination/'registry';registry.mkdir(exist_ok=True);adapter.REGISTRY=registry
 changes=[];metadata=[]
 if a.reuse_metadata:
  other=Path('/tmp/alphasmart-rtl-stages')/a.reuse_metadata
  # The metadata generator must be identical; only layout sources may differ.
  names=['rtl_hints.py','rtl_tables.py','rtl_groups.py','compiler_records.py','call_flow.py',
         'operand_folding.py','push_math.py','asm_liveness.py','assembly_analysis.py','instruction_facts.py']
  assert all(experiment.sha(tools/n)==experiment.sha(other/'tools'/n) for n in names)
  changes=json.loads((other/'metadata-changes.json').read_text())
  for key in old:
   shutil.copy2(other/'registry'/(key+'.json'),registry/(key+'.json'))
   metadata.append(json.loads((registry/(key+'.json')).read_text()))
 else:
  for key,record in old.items():
   source,mapping=rtl_hints.strip_debug(Path(record['object']+'.original.s').read_text())
   hints,stats=rtl_hints.analyze(Path(record['object']+'.original.s.rtl').read_text(),source,mapping)
   source+='\n.ident "OS3K scratch registers: '+','.join(record['asm_allowed'])+'"\n'
   new=compiler_records.make_record(source,Path(record['object']),hints)
   new.update(asm_allowed=record['asm_allowed'],rtl_stats=stats)
   if new['assembly']!=record['assembly']or new['sites']!=record['sites']:
    changes.append(dict(object=record['object'],before=len(record['sites']),after=len(new['sites']),
     extended_calls=sum(bool(s.get('call_proof'))for s in new['sites'])))
   metadata.append(new)
   (registry/(key+'.json')).write_text(json.dumps(new))
 experiment.save(destination/'metadata-changes.json',changes)
 print('Metadata:',len(changes),'changed records',sum(x['extended_calls']for x in changes),'extended calls',flush=True)
 if a.compare_metadata:
  reference=Path('/tmp/alphasmart-rtl-stages')/a.compare_metadata/'registry'
  assert all(json.loads((reference/p.name).read_text())==json.loads(p.read_text())for p in registry.glob('*.json'))
  print('Metadata identical to',a.compare_metadata,flush=True)
 if a.metadata_only:return
 if a.audit:
  assert not changes,changes[:5];return
 baseline=json.loads((HERE/'fixed-order-results.json').read_text())
 prior=json.loads((HERE/(a.previous+'-results.json')).read_text())if a.previous else baseline
 previous={r['image']:(r['sizes']if 'sizes'in r else r['on'])for r in prior['images']}
 originals=json.loads((ART/'on/objects.json').read_text());assert all(experiment.sha(WORK/n)==v for n,v in originals.items())
 sourcehash=experiment.verify();rows=[]
 for row in baseline['images']:
  name=row['image'];original=ART/'on'/name;oldreport=json.loads(Path(str(original)+'.calls.json').read_text())
  output=destination/name;output.parent.mkdir(parents=True,exist_ok=True)
  completed=Path(str(output)+'.complete.json')
  if not completed.exists():
   if a.retain_previous_order:
    assert a.previous
    previous_root=Path('/tmp/alphasmart-rtl-stages')/(a.seed_stage or a.previous)
    for suffix in ['.calls.json','.order.json']:
     source=Path(str(previous_root/name)+suffix)
     if source.exists():shutil.copy2(source,Path(str(output)+suffix))
   invocation=oldreport['invocation'].copy();invocation[invocation.index('-o')+1]=str(output)
   cwd=Path.cwd();os.chdir(oldreport['cwd']);start=time.monotonic();saveout=os.dup(1);saveerr=os.dup(2)
   try:
    with Path(str(output)+'.log').open('w')as stream:
     os.dup2(stream.fileno(),1);os.dup2(stream.fileno(),2);code=adapter.package(invocation)
   finally:
    os.dup2(saveout,1);os.dup2(saveerr,2);os.close(saveout);os.close(saveerr);os.chdir(cwd)
   if code:raise RuntimeError(str(output)+'.log')
   image=Image(output);report=json.loads(Path(str(output)+'.calls.json').read_text());islands=report.get('fast_layout',{}).get('pc_islands',{})
   item=dict(image=name,sizes={k:image.values['__os3k_'+k+'_size']for k in ['rom','ram','got']},sha256=experiment.sha(output.with_suffix('.OS3KApp')),seconds=time.monotonic()-start,
    links=report.get('total_link_passes'),islands=islands.get('accepted'),pic_retry=islands.get('PIC_retry'),repairs=islands.get('data_repair_attempts'),
    extended_calls=sum(bool(s.get('call_proof')) and s['label']in image.values for rec in metadata for s in rec['sites']))
   experiment.save(completed,item)
  item=json.loads(completed.read_text());item['delta']={k:item['sizes'][k]-previous[name][k]for k in ['rom','ram','got']};item['cumulative_delta']={k:item['sizes'][k]-row['on'][k]for k in ['rom','ram','got']}
  rows.append(item);print(name,item['delta'],flush=True)
  experiment.save(destination/'progress.json',rows)
 assert experiment.verify()==sourcehash and all(experiment.sha(WORK/n)==v for n,v in originals.items())
 result=dict(stage=a.stage,previous=a.previous or 'fixed-order RTL-on',status='passed-links',source_sha256=sourcehash,canonical_objects=len(originals),metadata_changes=changes,images=rows,
  totals={k:sum(r['delta'][k]for r in rows)for k in ['rom','ram','got']},cumulative_totals={k:sum(r['cumulative_delta'][k]for r in rows)for k in ['rom','ram','got']},artifacts=str(destination))
 experiment.save(HERE/(a.stage+'-results.json'),result);print('TOTALS',result['totals'],'CUMULATIVE',result['cumulative_totals'],flush=True)
if __name__=='__main__':main()
