#!/usr/bin/env python3
"""Estimate shared-code overlap in existing OS3K ELF builds.

Run from any directory after building the applets listed in `apps`:
    python3 betawise/research/memory-allocation/measure-shared-code.py

This is a static size estimate, not a shared-library build or equivalence test.
Selects one Neo build per app; alternative Python/Brain/Bible profiles are not
counted as separately installed consumers. Cohort one preserves the original
six apps; cohort two adds the original opt-in/prototype apps; cohort three
adds Fizmo. Does not rebuild or modify any applet.

Attribution uses SDK object/libgcc archive/bundled-math symbol names. Counts
one text symbol per address, preferring global names, and deduplicates same-name
functions across apps using the largest observed size as the one-copy cost.
Unsized assembly extents are estimated to the next nonlocal symbol boundary.
These estimates include some padding and can miss unnamed helpers or constants.
Weak defaults, compiler specialization and different toolchains mean same names
do not prove interchangeable code. Excludes shared call gates, context handling,
ABI negotiation, support image overhead, RAM, and image-size alignment changes.
Gross duplicates are opportunity estimates, not a guaranteed net flash saving.
"""
from pathlib import Path
import subprocess,collections,json
root=Path(__file__).resolve().parents[2]
nm=str(root/'toolchain/build/install/bin/m68k-elf-nm')
cc=str(root/'toolchain/build/install/bin/m68k-elf-gcc')
def records(p):
 out=[]; raw=[]
 for line in subprocess.check_output([nm,'-S','--defined-only',str(p)],text=True,stderr=subprocess.DEVNULL).splitlines():
  v=line.split()
  try:
   if len(v)==4:raw.append((v[3],int(v[0],16),int(v[1],16),v[2]))
   elif len(v)==3:raw.append((v[2],int(v[0],16),0,v[1]))
  except ValueError:pass
 boundaries=sorted({a for n,a,s,t in raw if t not in ('A','a') and not (t == 't' and not s)})
 import bisect
 for n,a,s,t in raw:
  if t not in ('T','t','W','w'):continue
  if not s:
   i=bisect.bisect_right(boundaries,a)
   if i<len(boundaries):s=boundaries[i]-a
  out.append((n,a,s,t))
 return out

sdk={}
for p in (root/'os3k/build').glob('*.o'):
 if p.stem.startswith('crt0'):continue
 for n,a,s,t in records(p): sdk[n]=p.stem
libgcc=Path(subprocess.check_output([cc,'-print-libgcc-file-name'],text=True).strip())
gccnames={n for n,a,s,t in records(libgcc) if n.startswith('__')}
mathnames=set()
for p in (root/'applets/MicroPython/build/core/lib/libm').glob('*.o'):
 mathnames.update(n for n,a,s,t in records(p))
for p in [root/'applets/UCBLogo/build/softmath.o']:
 mathnames.update(n for n,a,s,t in records(p))
apps={'HelloWorld':'HelloWorld/build/HelloWorld.elf','DebugTool':'DebugTool/build/DebugTool.elf','MicroPython-core':'MicroPython/build/core/MicroPython.elf','UCBLogo':'UCBLogo/build/UCBLogo.elf','BibleWise':'BibleWise/build/KJV/BibleWise.elf','BrainWise':'BrainWise/build/BrainWise.elf','BetaWriter':'BetaWriter/build/a000/BetaWriter.elf','FileManager':'FileManager/build/FileManager.elf','CoWriter':'CoWriterBetaWise/build/journal/CoWriterBetaWise.elf','Fizmo':'Fizmo/build/Fizmo.elf'}
allapps={}
for app,p in apps.items():
 funcs={}; seen=set()
 for n,a,s,t in sorted(records(root/'applets'/p),key=lambda x:(x[3].islower(),x[0])):
  if not s or a in seen:continue
  seen.add(a)
  if n in sdk:cat=sdk[n]
  elif n in gccnames:cat='libgcc'
  elif n in mathnames:cat='math'
  else:continue
  funcs[n]={'bytes':s,'category':cat}
 allapps[app]=funcs
for cohort in [['HelloWorld','DebugTool','MicroPython-core','UCBLogo','BibleWise','BrainWise'],[a for a in apps if a != 'Fizmo'],list(apps)]:
 print('\nCOHORT',','.join(cohort))
 cats=sorted({v['category'] for a in cohort for v in allapps[a].values()})
 totals=[0,0,0]
 for c in cats:
  vals=collections.defaultdict(list)
  row=[]
  for a in cohort:
   f={n:v['bytes'] for n,v in allapps[a].items() if v['category']==c}
   row.append(sum(f.values()))
   for n,s in f.items():vals[n].append(s)
  total=sum(row); union=sum(max(v) for v in vals.values()); duplicate=total-union
  print(c,'total',total,'one-copy',union,'duplicate',duplicate,'per-app',row)
  totals=[x+y for x,y in zip(totals,[total,union,duplicate])]
 print('TOTAL',totals)
print(f'\nLargest duplicated functions ({len(apps)} apps):')
vals=collections.defaultdict(list)
for a,fs in allapps.items():
 for n,v in fs.items():vals[(v['category'],n)].append((a,v['bytes']))
for (c,n),vs in sorted(vals.items(),key=lambda x:sum(s for a,s in x[1])-max(s for a,s in x[1]),reverse=True)[:25]:
 print(c,n,sum(s for a,s in vs)-max(s for a,s in vs),vs)
