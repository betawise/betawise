#!/usr/bin/env python3
"""Compare cached/expression/LCD-readback Neo builds using modeled guest render time.

Six scenarios (four arithmetic, three fraction or three power sprites, moving
one/two pixels), 25 updates each. Runs actual packaged code and ROM drawing/capture calls
with interrupts enabled. Preparation/spawning and initial full repaint are
outside timing. Every final full-panel capture has independent exact pixel
assertions. All detailed evidence is temporary unless --output is supplied.
"""
import argparse
import json
import math
from pathlib import Path
import statistics
import subprocess
import tempfile
from native import APP, run


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output',type=Path)
    ap.add_argument('--summary',type=Path)
    ap.add_argument('--repeats',type=int,default=25)
    a=ap.parse_args()
    if not 5<=a.repeats<=40:ap.error('repeats must be 5..40 so sprites stay in the playfield')
    temp=None
    if a.output:
        out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    else:
        temp=tempfile.TemporaryDirectory(prefix='brainwise-benchmark-');out=Path(temp.name)
    try:
        rows=[];footprints={}
        for mode in ['cached','expression','screen']:
            # Read footprints from normal images, not test-only benchmark images.
            subprocess.run(['make','-C',str(APP),'SPRITES='+mode],check=True,stdout=subprocess.DEVNULL)
            image=APP/('build/'+mode+'/BrainWise.OS3KApp')
            data=image.read_bytes();footprints[mode]=dict(rom_bytes=len(data),static_ram_bytes=int.from_bytes(data[8:12],'big'))
            caseout=out/mode;caseout.mkdir()
            run(caseout,sprites=mode,benchmark=True,repeats=a.repeats)
            for i in range(1,7):
                r=json.loads((caseout/f'timing-{i:02}.json').read_text())
                times=sorted(t*1000 for t in r['seconds'])
                assert len(times)==a.repeats and min(times)>0
                # MC68VZ328 modeled PLL equation, same as the workspace LCD benchmark.
                pll=2*(14*((r['pllfsr']&255)+1)+((r['pllfsr']>>8)&15)+1)*32768
                dma=pll//(2 if r['pllcr']&0x80 else 1)//(2 if r['pllcr']&0x20 else 1)
                n=(r['pllcr']>>8)&7
                hz=dma//(1 if n>=4 else 2<<n)
                rows.append(dict(renderer=mode,scenario=['arithmetic-4','fractions-3','powers-3'][r['case']//2],step_pixels=r['case']%2+1,
                    count=len(times),median_ms=statistics.median(times),p95_ms=times[math.ceil(.95*len(times))-1],max_ms=max(times),modeled_cpu_hz=hz,pllcr=r['pllcr'],pllfsr=r['pllfsr']))
        report=dict(scope='Modeled Neo 3.15 guest time, real packaged OS3K code and ROM drawing/capture calls; IRQs enabled; not host wall time or physical LCD response. Expression redraw parses/layouts/rasterizes but does not recalculate answers.',footprints=footprints,repeats=a.repeats,rows=rows,
                    assertions='18 independent full-panel comparisons; three stable LCD RAM samples each; cursor geometry/hide/restore and controller flags')
        if a.summary:a.summary.resolve().write_text(json.dumps(report,indent=2)+'\n')
        print('RENDERER    CASE           STEP    MEDIAN MS    P95 MS    MAX MS')
        for r in rows:print(f'{r["renderer"]:11s} {r["scenario"]:14s} {r["step_pixels"]:4d} {r["median_ms"]:12.4f} {r["p95_ms"]:9.4f} {r["max_ms"]:9.4f}')
        print('FOOTPRINTS',json.dumps(footprints,sort_keys=True))
        print('PASS sprite benchmark: 18 verified scenarios,',18*a.repeats,'timed redraws')
    finally:
        if temp:temp.cleanup()
if __name__=='__main__':main()
