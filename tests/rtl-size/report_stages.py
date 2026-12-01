#!/usr/bin/env python3
"""Summarize sequential GCC12 extension results, including regressions."""
import csv,gzip,json,sys,tarfile
from pathlib import Path
import run as experiment
HERE=experiment.HERE;ROOT=Path('/tmp/alphasmart-rtl-stages')
STAGES=[('stage1-calls','Direct-call/tail-call flow'),('stage2-switches','Verified switch/jump-table CFGs'),('stage3-groups','Verified multi-instruction groups'),('stage4-addresses','Bounded symbolic addresses')]

EVIDENCE=HERE/'build/stages-evidence'

def read_json(stage,relative):
 path=ROOT/stage/relative
 if path.exists():return json.loads(path.read_text())
 with tarfile.open(EVIDENCE/(stage+'.tar.gz'),'r:gz')as archive:
  return json.load(archive.extractfile(stage+'/'+relative))

def registry_records(stage):
 folder=ROOT/stage/'registry'
 if folder.exists():return {p.stem:json.loads(p.read_text())for p in folder.glob('*.json')}
 with tarfile.open(EVIDENCE/(stage+'.tar.gz'),'r:gz')as archive:
  return {Path(m.name).stem:json.load(archive.extractfile(m))for m in archive.getmembers()
          if m.isfile()and m.name.startswith(stage+'/registry/')and m.name.endswith('.json')}

def restore(record):
 text=record['assembly']
 for site in record['sites']:text=text.replace(site['token'],site['original'])
 return text

def main():
 baseline=json.loads((HERE/'fixed-order-results.json').read_text())
 with gzip.open(experiment.ART/'on/records.json.gz','rt')as f:original=json.load(f)
 originals={key:restore(record)for key,record in original.items()}
 default=lambda n:all(s not in n for s in ['/BetaWriter/','/FileManager/','/NASB/','/NKJV/'])
 result=dict(baseline='fixed-order-results.json',source_sha256=experiment.verify(),canonical_objects=851,stages=[],images=[],production_compiler_gate_changed=False)
 assert experiment.sha(experiment.ROOT/'tools/compiler_driver.py')==experiment.sha(HERE/'build/fixed-order/tools/compiler_driver.py')
 previous={r['image']:r['on']for r in baseline['images']}
 states=[]
 for name,title in STAGES:
  measurement=json.loads((HERE/(name+'-results.json')).read_text());states.append(measurement)
  acceptance=read_json(name,'acceptance.json')
  assert sum(sum(x['cases'].values())for x in acceptance)==54
  assert measurement['canonical_objects']==851 and measurement['source_sha256']==result['source_sha256']
  records=registry_records(name)
  assert records.keys()==originals.keys()
  assert all(restore(records[key])==text for key,text in originals.items()),name+' changed canonical instructions'
  for row in measurement['images']:
   assert row['delta']=={k:row['sizes'][k]-previous[row['image']][k]for k in ['rom','ram','got']}
   if row['image'].startswith('fonts/'):
    assert row['sha256']==next(x['sha256']for x in baseline['profiles']if x['mode']=='on'and x['image']==row['image'])
  default_delta={k:sum(row['delta'][k]for row in measurement['images']if default(row['image']))for k in ['rom','ram','got']}
  result['stages'].append(dict(stage=name,title=title,delta=measurement['totals'],cumulative=measurement['cumulative_totals'],default_delta=default_delta,
   native_assertions=54,canonical_instruction_records_unchanged=len(originals),
   extended_call_candidates=sum(bool(s.get('call_proof'))for r in records.values()for s in r['sites']),
   instruction_groups=sum(r.get('rtl_stats',{}).get('multi_instruction_groups',0)for r in records.values()),
   symbolic_candidates=sum(bool(s.get('symbolic')or s.get('push_math_gap'))for r in records.values()for s in r['sites']),
   artifacts=str(ROOT/name),durable_archive=str(EVIDENCE/(name+'.tar.gz'))))
  previous={row['image']:row['sizes']for row in measurement['images']}
 final=states[-1];byname=[{r['image']:r for r in state['images']}for state in states]
 for row in baseline['images']:
  name=row['image'];current=byname[-1][name]
  result['images'].append(dict(image=name,baseline=row['on'],final=current['sizes'],
   increments=[stage[name]['delta']for stage in byname],delta=current['cumulative_delta'],
   versus_previous_rtl_off={k:current['sizes'][k]-row['off'][k]for k in ['rom','ram','got']}))
 result['totals']=final['cumulative_totals']
 result['default_totals']={k:sum(r['delta'][k]for r in result['images']if default(r['image']))for k in ['rom','ram','got']}
 result['versus_previous_rtl_off']={k:sum(r['versus_previous_rtl_off'][k]for r in result['images'])for k in ['rom','ram','got']}
 result['default_versus_previous_rtl_off']={k:sum(r['versus_previous_rtl_off'][k]for r in result['images']if default(r['image']))for k in ['rom','ram','got']}
 matrix=read_json('final-safety-audit','qemu-corpus/results.json');assert matrix['status']=='passed'
 result['qemu']=dict(images=matrix['images'],differential_rows=matrix['differential_rows'],states_per_image=matrix['states_per_image'],profiles=matrix['profiles'],versions=matrix['versions'],artifacts=matrix['artifacts'])
 result['native_assertions']=216
 experiment.save(HERE/'stages-results.json',result)
 old_stage1=json.loads((HERE/'stage1-calls-original-results.json').read_text())
 assert {r['image']:(r['sizes'],r['sha256'])for r in old_stage1['images']}=={r['image']:(r['sizes'],r['sha256'])for r in states[0]['images']}
 result['stage1_exact_reproduction']=True
 experiment.save(HERE/'stages-results.json',result)
 with (HERE/'stages-sizes.csv').open('w')as stream:
  writer=csv.writer(stream);writer.writerow(['image',*[stage+'_'+metric for stage in ['baseline','stage1_delta','stage2_delta','stage3_delta','stage4_delta','final','cumulative_delta','vs_previous_rtl_off']for metric in ['rom','ram','got']]])
  for row in result['images']:
   writer.writerow([row['image'],*[value[k]for value in [row['baseline'],*row['increments'],row['final'],row['delta'],row['versus_previous_rtl_off']]for k in ['rom','ram','got']]])
 lines=['# Four sequential GCC12 RTL extensions','',
 'Each row is measured on top of the preceding stage, starting from the fixed-archive-order RTL-on baseline. All stages relink the same 851 canonical GCC 12.2.0 objects, at the same original paths, with identical full-search controls. Negative deltas are savings. GOT is included in RAM. Totals combine alternative variants/translations, not one installation.','',
 '| Stage | Incremental ΔROM | ΔRAM | ΔGOT | Cumulative ΔROM | ΔRAM | ΔGOT |',
 '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
 for stage in result['stages']:
  lines.append('| '+stage['title']+' | '+' | '.join(str(stage[group][k])for group in ['delta','cumulative']for k in ['rom','ram','got'])+' |')
 lines+=['',f"All 33 images: **{result['totals']['rom']:+} ROM / {result['totals']['ram']:+} RAM / {result['totals']['got']:+} GOT** versus the previous RTL-on baseline. The 28 default builds: **{result['default_totals']['rom']:+} ROM / {result['default_totals']['ram']:+} RAM / {result['default_totals']['got']:+} GOT**.",'',
 f"Against the frozen previous RTL-off results, the final profiles total **{result['versus_previous_rtl_off']['rom']:+} ROM / {result['versus_previous_rtl_off']['ram']:+} RAM / {result['versus_previous_rtl_off']['got']:+} GOT**. This is a derived comparison; the RTL-off suite was not rerun for these extensions.",'',
 '## Per-image increments','',
 '| Image | Stage 1 ROM / RAM | Stage 2 ROM / RAM | Stage 3 ROM / RAM | Stage 4 ROM / RAM | Total ROM / RAM |',
 '| --- | ---: | ---: | ---: | ---: | ---: |']
 for row in result['images']:
  name=row['image'];parts=Path(name)
  title=parts.stem if name.startswith('fonts/')else(parts.stem+' '+parts.parent.name if any(s in name for s in ['/MicroPython/','/BetaWriter/'])else parts.stem)
  if '/BibleWise/build/KJV/'in name:title='BibleWise KJV'
  lines.append('| '+title+' | '+' | '.join(f"{x['rom']:+} / {x['ram']:+}"for x in [*row['increments'],row['delta']])+' |')
 lines+=['','## Implementation and limits','',
 '- Stage 1 tracks a GOT target through up to 16 straight-line instructions and address-register copies. It can use A0–A4/A6 when final RTL proves every removed target alias dead and absent from call arguments. Gaps remain in their original order. Actual call-field markers and per-site byte savings feed layout/island checks. All original sequences remain available for GOT fallback.',
 '- Stage 2 accepts only reviewed `addr_diff_vec:HI`/`addr_vec:SI` table dispatches. Every RTL entry, including duplicates, must match the emitted `.word`/`.long` table in order and remain in the same function. Unknown computed gotos and abnormal/asm functions stay rejected. It recovers 67 previously rejected function instances in this corpus.',
 '- Stage 3 validates the physical GP effects and flag boundaries of an instruction group. Liveness runs backward through the actual group; no inner instruction inherits the final RTL node’s dead-after state. Unknown groups remain unqualified. New group facts are additive to all old facts in the cached cross-version probes.',
 '- Stage 4 supports full-width address/data copies, bounded constant arithmetic in address registers, memory folds, address transfers/pushes, and GOT address sums separated from pushes by X-preserving argument setup. Data-register NZVC writes may disappear only when unobserved and overwritten equivalently. General X-changing arithmetic, spills, control-flow merges and unbounded def-use chains remain unsupported. Correct ordinary/GOT fallback is retained when folding or an addressing mode is unavailable.',
 '- Stage 4 produced no additional qualifying sites in this GCC12 applet/font corpus. Both the initial An-only trial and the full-copy trial are retained as `stage4-symbolic-results.json` and `stage4-symbolic-full-results.json`. Hand-authored positive cases exercise the implemented forms under QEMU, including carry/overflow and folding-disabled fallback.',
 '- Image sizes are not monotonic even though each local rewrite has a non-growing cost check. The fixed-budget layout search makes different choices as opportunities change; GOT usage can increase. All regressions above are retained. Further layout scoring/selection work is separate from these measurements.','',
 '## Validation and reproduction','',
 '- All 95 Python tool tests and 12 independent RTL semantic tests pass. New QEMU cases cover target copies/argument setup, partial writes, symbolic offsets, address pushes, X/carry/overflow, all 32 input CCR states, PC/A5 placement and disabled-fold fallback.',
 '- Each of the four reported stages passed 54 fresh local Neo assertions: MicroPython-extra terminal 11 and interrupts 9; Logo text 14 and graphics 20. Raw LCD RAM, decoded text, cursor/firmware observations and independent bitmap assertions are retained. No model/vision oracle was used.',
 '- The final cached GCC13–16 replay passed 208 original/assembly/RTL/full executable images and 648,960 differential rows across both optimization profiles and both placements, with independent result/argument/stack/register/flag assertions. This tests reader/rewriter compatibility; production GCC eligibility remains 12.x. The compiler-driver gate is byte-identical to the baseline.',
 '- A final safety review rejects mismatched conditional/unconditional branch groups, malformed label/table patterns, and aliases still read by other operands. Reanalysis reproduced all 529 measured records exactly, and all 156 capture hint dictionaries exactly match the executable replay’s qualified expectations.',
 '- Reconstructing all 529 records’ original instructions matches the baseline exactly for every stage. Original canonical-object and frozen source hashes are checked before/after each run. Tables use fresh final linked sizes; no frontend compiler, applet, font, API, optimization search budget or Neo oracle was changed.',
 '- Durable, hash-verified copies of each complete stage are in `build/stages-evidence/<stage>.tar.gz` with per-file manifests. Original working artifacts are under `/tmp/alphasmart-rtl-stages/<stage>/`. Stage 1’s temporary directory disappeared; it was reconstructed from the next frozen tools snapshot plus the original RTL reader. All 33 packaged image hashes reproduce the saved original stage-1 run exactly, and all 54 native assertions were rerun. Earlier QEMU configuration trees may be losslessly archived in `qemu-corpus/configurations.tar.gz`, with every file SHA-256 verified against `archive-manifest.json`; summary/expectation files remain unpacked. These are disposable artifacts, not saved device sessions.',
 '- Reproduce stage measurements with `PYTHONHASHSEED=0 python3 tests/rtl-size/stages.py STAGE --previous PREVIOUS_STAGE` (omit `--previous` for stage 1), then `python3 tests/rtl-size/accept_stage.py STAGE`. Frozen tool snapshots prevent later edits from changing an in-flight stage. Use a fresh stage name to measure new code.',
 '- Original frontend exclusions remain unchanged: EhBASIC, ESV, NIV and CSB. This relink experiment does not retry those frontend failures.',
 '- Machine-readable evidence: [stages-results.json](stages-results.json), [stages-sizes.csv](stages-sizes.csv), and the individual `stage*-results.json` files. The original [fixed-order baseline](README.md) remains intact.']
 (HERE/'stages-README.md').write_text('\n'.join(lines)+'\n')
 print(json.dumps({k:result[k]for k in ['totals','default_totals','versus_previous_rtl_off','default_versus_previous_rtl_off','native_assertions']},indent=2))
if __name__=='__main__':main()
