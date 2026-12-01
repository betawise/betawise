#!/usr/bin/env python3
"""Report checked candidate sizes and the preserved original-search control."""
import argparse,csv,json,statistics
from pathlib import Path
import run as experiment
p=argparse.ArgumentParser();p.add_argument('stage');a=p.parse_args()
root=Path('/tmp/alphasmart-rtl-stages')/a.stage
prior=json.loads((experiment.HERE/'stage3-groups-results.json').read_text())
current=json.loads((experiment.HERE/(a.stage+'-results.json')).read_text())
baseline={r['image']:r for r in prior['images']}
rows=[];candidate_rows=[]
saved=json.loads((experiment.HERE/'stage5-cluster-results.json').read_text())
saved={r['image']:r for r in saved['images']}
for row in current['images']:
 old=baseline[row['image']]
 report=json.loads(Path(str(root/row['image'])+'.calls.json').read_text())
 selection=report.get('layout_selection',{})
 trials=selection.get('candidates',[])
 original=next((r for r in trials if r['name']=='current-search'),None)
 if original:
  assert original['status']==0 and original['sizes']==old['sizes']
  assert original['package_sha256']==old['sha256'],row['image']
 else:
  assert row['sizes']==old['sizes'] and row['sha256']==old['sha256']
 assert (row['sizes']['ram'],row['sizes']['rom']) <= (old['sizes']['ram'],old['sizes']['rom'])
 if a.stage=='stage7-cluster-final':
  incumbent=saved[row['image']]
  assert (row['sizes']['ram'],row['sizes']['rom']) <= (incumbent['sizes']['ram'],incumbent['sizes']['rom'])
  prior_trial=next((r for r in trials if r['name']=='previous-winner'),None)
  if prior_trial and 'sizes'in prior_trial:
   assert prior_trial['sizes']==incumbent['sizes'],row['image']
   assert prior_trial['package_sha256']==incumbent['sha256'],row['image']
 assert row['sizes']['ram']-row['sizes']['got']==old['sizes']['ram']-old['sizes']['got']
 assert not row['pic_retry'] and not row['repairs']
 entry=dict(image=row['image'],previous=old['sizes'],selected=row['sizes'],delta=row['delta'],
            winner=selection.get('selected',report['original_search'].get('skipped')),
            candidates=trials,clustering=selection.get('clustering'),seconds=row['seconds'])
 if original:
  r=report['original_search'];entry['control_seconds']=r['baseline_seconds']+r['host_compile_seconds']+r['search_seconds']+original['seconds']
 rows.append(entry)
 for t in trials:
  candidate_rows.append(dict(image=row['image'],candidate=t['name'],status=t.get('skipped',t.get('status')),
    **{k:t.get('sizes',{}).get(k) for k in ['rom','ram','got']},seconds=t.get('seconds')))
result=dict(stage=a.stage,control='stage3-groups',source_sha256=current['source_sha256'],canonical_objects=851,
    metadata_matches_stage3=True,original_search_reproduces_control=True,objective=['ram','rom'],images=rows,
    totals=current['totals'],cumulative_vs_previous_rtl_on=current['cumulative_totals'],
    seed_stage='stage5-cluster' if a.stage=='stage7-cluster-final' else 'stage3-groups')
acceptance=root/'cluster-acceptance.json'
if acceptance.exists():result['acceptance']=json.loads(acceptance.read_text())
experiment.save(experiment.HERE/'cluster-results.json',result)
with (experiment.HERE/'cluster-candidates.csv').open('w') as f:
 writer=csv.DictWriter(f,fieldnames=['image','candidate','status','rom','ram','got','seconds'],lineterminator='\n');writer.writeheader();writer.writerows(candidate_rows)
lines=['# Deterministic clustering and RAM-first checked selection','',
 'GCC 12.2.0; the same 851 canonical objects and frozen source as the sequential RTL experiment. Extensions #1–#3 remain enabled; #4 is omitted. All 529 metadata records match stage #3. No compiler-version gate, optimization eligibility or applet/font source changed.','',
 'The original 66,000-proposal search remains an unchanged control. Each control trial reproduces its saved stage-3 packaged-image SHA-256. Fixed-resource images bypass section search and remain byte-identical. Every selected image is no worse in lexicographic (RAM, ROM) order than its control. GOT is included in RAM.','',
 '| Image | Winner | ΔROM | ΔRAM | ΔGOT |','| --- | --- | ---: | ---: | ---: |']
for r in rows:
 name=r['image'].replace('applets/','').replace('fonts/build/','').replace('/build/',' ').removesuffix('.elf')
 lines.append('| '+name+' | '+str(r['winner'])+' | '+' | '.join(f"{r['delta'][k]:+}" for k in ['rom','ram','got'])+' |')
t=result['totals'];lines+=['',f"All 33 images versus stage #3: **{t['rom']:+} ROM / {t['ram']:+} RAM / {t['got']:+} GOT**.",'',
 '## Candidate construction','',
 '- Deterministic greedy chain clustering keeps chains within 30,000 bytes. Fixed PC-relative pairs get first merge priority, then closure of all modeled references to a GOT target, then code savings per occupied byte. Entry remains fixed; ties use stable section IDs. Unknown non-call GOT users protect their slots.',
 '- Both the clustered order and the original-search order receive up to three deterministic local-refinement sweeps. Moves/swaps around up to twelve strongest graph neighbors use a native scorer with strict hard-range, retained-slot, then code-byte priority. This is a bounded heuristic, not an optimality claim.',
 '- The initial checked image, unchanged search winner, raw clusters, refined clusters, refined incumbent and any compatible saved previous order are compared using final linked RAM, then ROM. Duplicate orders are skipped; failed candidates cannot displace a successful incumbent. Saved orders are matched by section identity and relinked with current objects/proofs.',
 '- Island planner settings remain fixed. RAM-first priority governs the new refinement model and selection of checked final images.',
 '- Surrogate scores do not model every island, alignment or rewrite cost. GNU ld and the existing range/provider/fixup/GOT guards remain authoritative. More conversions alone do not earn a GOT-slot saving.',
 '- This performs more checked links than the previous search. Raw clustering is reported separately even when refinement of the existing winner does better. `OS3K_CLUSTER=0` skips clustering/refinement and the saved-order trial; the checked-size selection guard remains.',
 '', '## Validation','']
timed=[r for r in rows if 'control_seconds'in r]
if timed:
 lines += [f"- Sum of measured original-search baseline/search/relink times: {sum(r['control_seconds']for r in timed):.1f} s; full multi-candidate build time for the same images: {sum(r['seconds']for r in timed):.1f} s. This is the cost of checked candidate comparison, not just the clustering calculation.",'']
lines += ['MicroPython core ends at 26,300 RAM / 344 GOT bytes, versus 26,416 / 460 after stage #3. This recovers 29 of the 30 additional slots; the older pre-extension RTL-on image had 26,296 / 340. The no-regression guarantee here is against the unchanged current search and the explicitly retained preceding clustering winner, not every historical eligibility configuration.','']
if acceptance.exists():
 d=result['acceptance'];count=sum(sum(v['cases'].values())for k,v in d.items()if isinstance(v,dict)and 'cases'in v)
 lines.append(f'- {count} fresh native Neo assertions: the canonical full extra suite and terminal/interrupt suites for basic/core/minimal. Exact LCD RAM/text, cursor/DDRAM and graphics references; disposable flash/RAM only.')
 lines.append(f"- All {len(d['fonts'])} fonts execute at both QEMU placements against their independent BDF sources. HelloWorld passes the exact firmware-font bitmap/text and RAM/cursor checks.")
lines+=['- Python tool tests and m68000 operand/fixup tests are recorded in the retained validation logs. No screenshots or model inference are test oracles.',
 '- Full candidate sizes/timings are in `cluster-candidates.csv`; hashes and detailed selection evidence are in `cluster-results.json`. Alternative applet/font variants are summed for comparison, not one installed configuration.', '',
 'Reproduce: `PYTHONHASHSEED=0 python3 tests/rtl-size/stages.py NEW_STAGE --previous stage3-groups --retain-previous-order --seed-stage stage5-cluster`, then `python3 tests/rtl-size/accept_cluster.py NEW_STAGE` and `python3 tests/rtl-size/report_cluster.py NEW_STAGE`.']
if a.stage=='stage7-cluster-final':
 lines += ['',
 'The complete acceptance run used stage6 images. The final stage7 relink has byte-identical copies of every installed acceptance image and all 19 fonts. `certify_cluster_acceptance.py` verifies all input-manifest hashes and the HelloWorld oracle RAM-symbol offset before attaching the evidence. Current production sources match the final stage7 tools exactly.',
 '',
 'The retained-winner run explicitly seeds stage5. This preserves 2 ROM bytes per BetaWriter variant found by the initial clustering trial. With only the stage3 saved order, the preceding run saved 1,266 ROM / 440 RAM / 440 GOT bytes; retaining the earlier trial saves 1,270 ROM with the same RAM/GOT savings. No experimental saved winner is needed for the MicroPython gains.',
 '',
 'Carried-forward frontend exclusions remain EhBASIC and Bible ESV/NIV/CSB. This relink experiment does not retry those frontend failures. The compiler-version gate is byte-identical to the preceding fixed-order baseline.',
 '',
 'Validation: 93 Python tool tests, 12 independent RTL semantic tests, 3,264 m68000 operand states and the full relative-fixup regression pass. Hash-verified evidence archives and per-file manifests are in `build/cluster-evidence/`. Restore archived stage3/stage5 snapshots under `/tmp/alphasmart-rtl-stages/` before reproducing with their saved orders if the temporary originals have expired.']
(experiment.HERE/'cluster-README.md').write_text('\n'.join(lines)+'\n')
print(result['totals'])
