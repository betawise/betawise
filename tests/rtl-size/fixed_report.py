#!/usr/bin/env python3
"""Report the current fixed-order GCC12 A/B without replacing old evidence."""
import gzip,json
from pathlib import Path
import sites
HERE=Path(__file__).resolve().parent;BUILD=HERE/'build/fixed-order';ART=HERE/'build/artifacts'

def label(n):
 p=Path(n)
 if '/MicroPython/' in n:return 'MicroPython '+p.parent.name
 if '/BetaWriter/' in n:return 'BetaWriter '+p.parent.name
 if '/BibleWise/' in n:return 'BibleWise '+p.parent.name
 return p.stem

def main():
 r=json.loads((HERE/'fixed-order-results.json').read_text());assert len(r['images'])==33
 sites.ART=BUILD
 records={}
 for mode in ['off','on']:
  with gzip.open(ART/mode/'records.json.gz','rt')as f:records[mode]=json.load(f)
 proofs=dict(additional_live_operand_folds=0,additional_operand_bytes=0,additional_push_folds=0,rtl_scratch_substitutions=0,new_rtl_scratch_substitutions=0)
 details=[]
 for row in r['images']:
  if row['image'].startswith('fonts/'):
   assert row['same_image'] and all(v==0 for v in row['delta'].values());continue
  x=sites.selected('off',row,records['off']);y=sites.selected('on',row,records['on'])
  folds=[s for s in y['folds'].values()if s['proof']=='rtl-dead-after']
  assert all(s['label']not in x['folds']for s in folds)
  pushes=[s for k,s in y['pushes'].items()if k not in x['pushes']]
  new=[s for k,s in y['scratch'].items()if k not in x['all_scratch']]
  proofs['additional_live_operand_folds']+=len(folds)
  proofs['additional_operand_bytes']+=y['cleanup'].get('operand_folding',{}).get('instruction_bytes_removed',0)-x['cleanup'].get('operand_folding',{}).get('instruction_bytes_removed',0)
  proofs['additional_push_folds']+=len(pushes);proofs['rtl_scratch_substitutions']+=len(y['scratch']);proofs['new_rtl_scratch_substitutions']+=len(new)
  details.append(dict(image=row['image'],rtl_only_folds=folds,additional_pushes=pushes,new_rtl_scratch=new))
 (HERE/'fixed-order-sites.json').write_text(json.dumps(details,indent=2)+'\n')
 r['proofs']=proofs
 acceptance=[]
 for mode in ['off','on']:
  fresh=json.loads((BUILD/('accept-'+mode+'.json')).read_text())
  image=BUILD/mode/'applets/MicroPython/build/extra/MicroPython.OS3KApp'
  import run as experiment
  assert fresh['image_sha256']==experiment.sha(image)
  acceptance.append(dict(image='MicroPython extra',fresh=True,**fresh))
  logo='applets/UCBLogo/build/UCBLogo.OS3KApp'
  assert experiment.sha(BUILD/mode/logo)==experiment.sha(ART/mode/logo)
  for case in ['logo','logo-graphics']:
   previous=HERE/'build'/('accept-'+mode+'-logo')/case
   log=(previous/'mame.log').read_text();assert 'PASS Neo scenario completed'in log and 'FAIL'not in log
   acceptance.append(dict(mode=mode,image='UCBLogo',fresh=False,case=case,assertions=len(json.loads((previous/'results.json').read_text())),artifacts=str(previous)))
  for n in ['applets/HelloWorld/build/HelloWorld.OS3KApp','fonts/build/BetaWiseTerminal-Medium/BetaWiseTerminal-Medium.OS3KApp']:
   assert experiment.sha(BUILD/mode/n)==experiment.sha(ART/mode/n)
 r['acceptance']=acceptance
 (HERE/'fixed-order-results.json').write_text(json.dumps(r,indent=2)+'\n')
 lines=['# GCC 12 RTL savings with fixed archive ordering','',
 'Current comparison: GCC **12.2.0 (Debian 12.2.0-13)**, all **33 previously buildable images**, normal full-search policy, and the fixed archive-order linker. Negative deltas are savings; GOT is included in RAM.','',
 f"Across all 33 images: **{r['totals']['rom']:+} ROM / {r['totals']['ram']:+} RAM / {r['totals']['got']:+} GOT bytes**. Across the 28 default published builds: **{r['default_totals']['rom']:+} ROM / {r['default_totals']['ram']:+} RAM / {r['default_totals']['got']:+} GOT bytes**. These totals combine alternative applet variants/translations and are not one installed-device footprint.",'',
 '| Image | ROM off | ROM on | ΔROM | RAM off | RAM on | ΔRAM | GOT off | GOT on | ΔGOT |',
 '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
 for row in r['images']:
  lines.append('| '+label(row['image'])+' | '+' | '.join(str(row[p][k])for k in ['rom','ram','got']for p in ['off','on','delta'])+' |')
 lines.extend(['','## Controls and evidence','',
 '- This relinks the exact original 851 canonical GCC12 objects and saved per-mode metadata. Object hashes and the frozen source manifest are verified before and after; no applet is recompiled or changed.',
 '- Both modes use an identical frozen tools snapshot, source/build paths, CPU/ABI flags, locale, hash seed, SDK version, and fixed full-search settings. Only `OS3K_RTL_HINTS` differs. Each mode performs its own normal section search; orders are not pinned across modes.',
 '- Archive member selection/order is frozen from each discovery link for island links. Ordinary linker, displacement, hop, provider, fixup-count and RAM checks remain mandatory. RTL optimization eligibility is unchanged.',
 '- All 19 fonts are byte-identical between modes.',
 '- MicroPython-extra: 40 fresh local native terminal/interrupt assertions across both modes. Logo: 68 previous text/graphics assertions remain applicable because both new packaged images are byte-identical to their accepted predecessors. All screen validation uses the deterministic local oracle with preserved raw RAM/text/cursor evidence.',
 '- The previous frontend exclusions remain excluded: EhBASIC (16-bit BSS relocation overflow), ESV/NIV/CSB (searchable-source validation). This relink does not retry those frontend builds.',
 '- Machine-readable results: [fixed-order-results.json](fixed-order-results.json), [fixed-order-sizes.csv](fixed-order-sizes.csv), and [fixed-order-sites.json](fixed-order-sites.json). Frozen tools/manifest, images, ELF/map files, call/order reports and logs are in `build/fixed-order/`.',
 '- Reproduce with `PYTHONHASHSEED=0 python3 tests/rtl-size/relink.py`, then `python3 tests/rtl-size/fixed_report.py`. Existing completed images are resumed from their completion records; use a fresh private output directory for a new tools snapshot.','',
 '## Additional transformations','',
 f"RTL enables {proofs['additional_live_operand_folds']} live operand folds ({proofs['additional_operand_bytes']} instruction bytes), {proofs['additional_push_folds']} additional address-push folds, and {proofs['new_rtl_scratch_substitutions']} newly optimized scratch-register substitutions. There are {proofs['rtl_scratch_substitutions']} total substitutions with RTL scratch proofs, including sites already optimized by another proof/register in the off build. These local counts do not directly predict final image deltas because section layout, alignment, GOT slots and islands also change.",'',
 '## Historical comparison','',
 'The original pre-fix table and evidence remain in [pre-fixed-order-README.md](pre-fixed-order-README.md), `results.json`, `sizes.csv`, `sites.json` and `build/artifacts/`. Its aggregate RAM regression is superseded by this fixed-order comparison. [The island investigation](island-repair/README.md) explains the root cause and intermediate repair results.'])
 old=HERE/'pre-fixed-order-README.md'
 if not old.exists():old.write_bytes((HERE/'README.md').read_bytes())
 (HERE/'README.md').write_text('\n'.join(lines)+'\n')
 print(r['totals'],r['default_totals'],proofs)
if __name__=='__main__':main()
