#!/usr/bin/env python3
"""Summarize measured deltas, exact controls, live proofs and native checks."""
import hashlib,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
r=json.loads((HERE/'results.json').read_text());sites=json.loads((HERE/'sites.json').read_text());pinned=json.loads((HERE/'pinned-results.json').read_text())
assert r['canonical_objects']==851 and not r['changed_canonical_objects']
assert all(x['off_matches_normal']for x in pinned['deltas'])
assert all(x['same_image']for x in r['images']if x['image'].startswith('fonts/'))
proofs=dict(additional_live_operand_folds=sum(len(x['rtl_only_folds'])for x in sites),additional_address_push_folds=sum(len(x['additional_address_push_folds'])for x in sites),rtl_proved_scratch_substitutions=sum(len(x['rtl_only_scratch'])for x in sites),new_rtl_scratch_substitutions=sum(len(x['new_rtl_scratch'])for x in sites),already_optimized_scratch_sites=sum(len(x['already_optimized_rtl_scratch'])for x in sites),net_more_stack_pairs_replaced=sum(x['additional']['stack_pairs']for x in r['images']),additional_fold_instruction_bytes=sum(x['additional']['fold_bytes_removed']for x in r['images']),additional_push_instruction_bytes=2*sum(len(x['additional_address_push_folds'])for x in sites),additional_a5_functions=sum(x['a5_delta']['accepted_functions']for x in sites))
checks=[]
for app,cases in [('micropython',['terminal','interrupts']),('logo',['logo','logo-graphics'])]:
 for case in cases:
  directories={mode:HERE/'build'/('accept-'+mode+'-'+app)/case for mode in ['off','on']}
  assert (directories['off']/'checks.json').read_bytes()==(directories['on']/'checks.json').read_bytes()
  manifests={mode:{x['path']:x['sha256']for x in json.loads((out/'manifest.json').read_text())}for mode,out in directories.items()}
  assert all(manifests['off'][path]==manifests['on'][path]for path in manifests['off'].keys()&manifests['on'].keys())
  for mode,out in directories.items():
   log=(out/'mame.log').read_text();assert 'PASS Neo scenario completed'in log and 'FAIL'not in log and 'LUA ERROR'not in log
   observations=json.loads((out/'results.json').read_text());checks.append(dict(mode=mode,case=case,assertions=len(observations),artifacts=str(out)))
assert sum(x['assertions']for x in checks)==108
summary=dict(status='passed-with-build-exclusions',controls=dict(canonical_objects_identical=r['canonical_objects'],source_sha256=r['source_sha256'],generated_headers_identical=r['generated_headers_identical'],only_changed_setting=r['settings_identical_except']),normal_layout_totals=r['totals'],proofs=proofs,native_checks=checks,native_assertions=sum(x['assertions']for x in checks),pinned_totals={k:sum(x['delta'][k]for x in pinned['deltas'])for k in ['rom','ram','got']},pinned_off_reproductions=sum(x['off_matches_normal']for x in pinned['deltas']))
trace=json.loads((HERE/'pinned-trace-results.json').read_text())
lookup={(x['mode'],x['image']):x['sha256']for x in pinned['images']}
assert all(lookup[x['mode'],x['image']]==x['sha256']for x in trace['images'])
summary['island_link_failure_example']=trace['failed_subprocesses']
(HERE/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
# Default published set: omit opt-in FileManager/BetaWriter and extra translations.
def default(x):
 n=x['image'];return '/BetaWriter/'not in n and '/FileManager/'not in n and '/NASB/'not in n and '/NKJV/'not in n
summary['default_published_totals']={k:sum(x['delta'][k]for x in r['images']if default(x))for k in ['rom','ram','got']}
summary['default_published_images']=sum(default(x)for x in r['images'])
(HERE/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary['proofs'],indent=2));print('native assertions',summary['native_assertions']);print('default',summary['default_published_images'],summary['default_published_totals'])

def name(path):
 p=Path(path)
 if path.startswith('fonts/'):return p.stem
 if '/MicroPython/'in path:return 'MicroPython '+p.parent.name
 if '/BetaWriter/'in path:return 'BetaWriter '+p.parent.name
 if '/BibleWise/'in path:return 'BibleWise '+p.parent.name
 return p.stem
lines=['# Controlled GCC 12 RTL on/off size comparison','',
'All measurements use the same frozen working-tree sources, GCC **12.2.0 (Debian 12.2.0-13)**, canonical objects, CPU/ABI flags, and optimizer settings. Only `OS3K_RTL_HINTS=0/1` changes. This measures the current pipeline; it is not a v0.3 release comparison.','',
'Across **33 built images**, RTL-on changes ROM by **−698 bytes**, RAM by **+204 bytes**, and GOT by **+204 bytes**. Across the **28 default published builds**, the changes are **−390 ROM / +204 RAM / +204 GOT**. Totals combine alternative MicroPython levels, translations, fonts and development fixtures; they are not a single-device installation footprint. GOT is already included in RAM, so do not add those two deltas.','',
'RTL enables actual instruction-size improvements, but the current full layout/call-island policy can lose more than it gains in individual images. The results below preserve those regressions. No production optimizer implementation or version eligibility gate was changed.','',
'## Exact controls','',
'- The snapshot contains the current uncommitted source changes as well as committed inputs. `source-manifest.json` records every frozen input and the captured version header.',
'- Both clean builds use the **same absolute source/build path**. The version generator output, MicroPython version/date environment, locale, toolchain prefix, Python hash seed and all optimizer settings are fixed.',
'- The complete set of **851 original object files is byte-identical**, including compiler-runtime, generated-resource and font objects. Every generated header also matches. Thus the GCC dump options used when RTL is on do not change the compiled program input to the adapter.',
'- Normal policy is `OS3K_OPTIMIZE=full`, with the same fixed PCG64 stream and 66,000-proposal section search. Original GOT objects remain canonical; final per-link transformations use the corresponding saved metadata.',
'- Both snapshots are hash-verified before/after building. Accepted links retain normal displacement, relocation, provider and packaging checks.',
'- The staged Logo git metadata and SDK version output are frozen for reproducibility. These substitutions are identical in both runs; no applet implementation is patched.','',
'## Final image sizes','',
'Deltas are **RTL-on minus RTL-off**; negative numbers are savings. ROM is `__os3k_rom_size`, RAM is `__os3k_ram_size` including unchanged heap reservations, and GOT is `__os3k_got_size`. Full machine-readable rows are in [sizes.csv](sizes.csv) and [results.json](results.json).','',
'| Image | ROM off | ROM on | ΔROM | RAM off | RAM on | ΔRAM | GOT off | GOT on | ΔGOT |',
'| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
for x in r['images']:lines.append('| '+name(x['image'])+' | '+' | '.join(str(v)for k in ['rom','ram','got']for v in [x['off'][k],x['on'][k],x['delta'][k]])+' |')
lines += ['', '**All 19 font binaries are byte-identical**, not merely equal-sized. The font C entries use `-mpcrel` without `-msep-data`, so they bypass PIC RTL capture. HelloWorld and FileManager have equal sizes, but their bytes change through additional equal-size scratch substitutions.','',
'## Optimizations attributable to RTL','',
'Final linked labels and per-site proofs establish:',
'',
'- **449 additional live operand folds**, eliminating address materialization before a supported direct PC-relative/A5-relative operation. The reported instruction-size reduction attributable to additional live folds is **1,034 bytes** before global layout effects.',
'- **16 additional address-arithmetic/push folds**, removing another **32 instruction bytes** before global layout effects.',
'- **471 newly optimized scratch-transfer sites** that were not scratch-optimized in the off image. These replace `PEA`/stack-pop traffic with `LEA`/register traffic at equal code size.',
'- The on images contain **668 RTL-proved scratch substitutions** in total. **197 were already optimized in the off images** through another assembly proof/register choice, so 668 must not be described as 668 newly optimized sites. The total stack-pair replacement count rises by **486**, including changes in assembly-proved opportunities after rewriting.',
'- **Zero additional A5-cleaned functions**. No new RTL condition-code or call-conversion rule is enabled.',
'',
'Counts are totals across the alternative build suite, not execution frequencies. They do not establish a whole-app speedup. `sites.json` retains object/function/target/label/proof provenance; `examples.json` decodes raw before/after bytes without confusing internal relocation labels with instruction boundaries.','',
'A concrete 2-byte saving in DebugTool `UninstallBusErrorHandler` is:',
'',
'```asm',
'; RTL off: 8 bytes',
'lea    26(a5),a0',
'move.l (a0),8.w',
'; RTL on: 6 bytes',
'move.l 26(a5),8.w',
'```',
'',
'RTL proves A0 dead after the use; the opcode/operand and relocation checks still come from the normal assembly/link path. Register substitutions preserve physical flags; the experiment does not replace physical flag proofs with RTL cc0 semantics.','',
'## Why some complete images grow','',
'MicroPython-core grows **204 ROM / 268 GOT/RAM bytes** under the normal policy even though it gains 15 live RTL operand folds. Its off build accepts **117 islands covering 206 calls**. Its on build plans islands, but the checked island link fails; the adapter safely retries without islands, retaining GOT references. Both final links are accepted and preserve symbol providers. The current report records `PIC_retry=true`, rather than silently accepting an out-of-range image.','',
'The fixed policy/seed does not mean the same heuristic result: smaller instruction sequences change section positions, scores, pool choices and eligibility. GOT data also occupies ROM, so retaining more GOT entries can outweigh local code savings. The raw reports retain direct/fallback counts, island histories and final sizes.','',
'### Section-order control','',
'`pinned.py` relinks the same canonical objects and saved metadata with the **off build\'s complete section order held identically for both modes**. All **14 pinned off images reproduce the normal off binaries byte for byte**, and actual section-order lists are asserted equal. This controls section search without changing the optimizer implementation.','',
'| Applet/variant | Pinned ΔROM | Pinned ΔRAM | Pinned ΔGOT |',
'| --- | ---: | ---: | ---: |']
for x in pinned['deltas']:lines.append('| '+name(x['image'])+' | '+' | '.join(str(x['delta'][k])for k in ['rom','ram','got'])+' |')
lines += ['',
'Fixing section order removes the ordinary core regression (**−64 ROM / −12 GOT/RAM**) but does not freeze call-island decisions. Pinned basic instead loses its accepted off island plan and grows **256 ROM / 296 GOT/RAM**. Thus section order alone is not a sufficient control for the island discontinuity. Across pinned applets, the deltas are **−662 ROM / +276 RAM/GOT**; unchanged fonts contribute zero.','',
'A passive subprocess trace of pinned basic captures the actual rejection:',
'',
'```text',
'objnamedtuple.c:(.text.namedtuple_print+0x18): relocation truncated to fit:',
"R_68K_PC16 against `.rodata.singleton_print.str1.1'",
'```',
'',
'The on plan adds islands and the checked final link rejects this existing data reference. The adapter then discards the island plan and uses the checked PIC fallback. This is a layout/island quality issue exposed by different instruction sizes, not evidence that the accepted RTL register facts are invalid. This experiment does not fix that separate planner issue. `pinned-results.json` and `pinned-trace-results.json` preserve both the controlled sizes and the captured linker diagnostic.','',
'## Build exclusions','',
'All regular applets and fonts build in both modes. Additional build coverage includes opt-in FileManager, both private/A000 BetaWriter fixtures, and all BibleWise translations that the current data pipeline can generate. Four attempted targets fail identically in both modes:',
'',
'- **EhBASIC:** disabled assembly applet; existing `R_68K_16` relocation overflows against `.bss`.',
'- **BibleWise ESV, NIV and CSB:** existing source-format validation failure, `Inline controls changed the searchable source`, before GCC runs.',
'',
'No size numbers are fabricated for these targets and their sources were not changed to make this measurement pass. Complete per-target commands/status/logs are in the off/on `run.json` files under `build/artifacts/`. Opt-in builds do not imply deployment or hardware qualification.','',
'## Validation','',
'In addition to exact source/header/object controls and checked packaging, both ordinary profiles passed the same representative native Neo cases:',
'',
'| Case | Off assertions | On assertions |',
'| --- | ---: | ---: |',
'| MicroPython-extra terminal | 11 | 11 |',
'| MicroPython-extra Ctrl-C/tracebacks | 9 | 9 |',
'| Logo text | 14 | 14 |',
'| Logo graphics | 20 | 20 |',
'',
'**108 total assertions.** Each run uses disposable flash/RAM, the canonical offline reader, exact text/bitmap expectations, normal firmware cursor hide/restore with observed returns, and three identical LCD RAM samples. No model/vision oracle is involved. Raw RAM, logs, manifests and assertion results remain under `build/accept-{off,on}-*`. Common oracle-input hashes and expected checks match across modes.','',
'These are representative runtime checks, not exhaustive acceptance of every applet, font or input. The secondary pinned links have normal checked packaging and exact off-image reproduction, but their changed on images were not separately claimed as native acceptance passes.','',
'## Reproduction and artifacts','',
'```sh',
'# Fresh experiment only: freezes current inputs; refuses to overwrite a snapshot.',
'python3 tests/rtl-size/run.py stage',
'python3 tests/rtl-size/run.py off',
'python3 tests/rtl-size/run.py on',
'python3 tests/rtl-size/run.py compare',
'python3 tests/rtl-size/sites.py',
'python3 tests/rtl-size/examples.py',
'# Optional ordering diagnostic, using the exact same original objects:',
'PYTHONHASHSEED=0 python3 tests/rtl-size/pinned.py',
'PYTHONHASHSEED=0 python3 tests/rtl-size/pinned.py --only /basic/ --trace',
'```',
'',
'The retained `build/` directory contains frozen sources, canonical objects, complete final ELF/images and call/order/package reports for both modes, compressed compiler records, all commands/logs and native artifacts. `summary.json`, `results.json`, `sizes.csv`, `sites.json`, `examples.json`, and the pinned reports are compact retained results. No production code was changed by this comparison.','']
(HERE/'README.md').write_text('\n'.join(lines))
