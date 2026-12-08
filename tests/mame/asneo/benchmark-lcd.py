#!/usr/bin/env python3
"""Native Neo 3.15 LCD/keyboard benchmark with exact local bitmap validation.

Uses a new disposable flash/RAM/config session, never a user's saved session.
Reports modeled guest time, not host performance or physical LCD response.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import subprocess

from PIL import Image
from screen_bitmap import compare

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
WORKSPACE = REPO.parent
MODES = ['marker-baseline', 'full-aligned', 'full-unaligned', 'full-compose',
         'word-1', 'word-4', 'word-8', 'scroll-only', 'scroll-strip', 'scroll-hud-rows',
         'scroll-hud-band']
# Independently specified 5x7 letter shapes, with a blank sixth column/eighth row.
GLYPHS = {
    'W': ['10001','10001','10001','10101','10101','11011','10001'],
    'A': ['01110','10001','10001','11111','10001','10001','10001'],
    'V': ['10001','10001','10001','10001','10001','01010','00100'],
    'E': ['11111','10000','10000','11110','10000','10000','11111'],
    'T': ['11111','00100','00100','00100','00100','00100','00100'],
    'Y': ['10001','10001','01010','00100','00100','00100','00100'],
    'P': ['11110','10001','10001','11110','10000','10000','10000'],
    'R': ['11110','10001','10001','11110','10100','10010','10001'],
    'F': ['11111','10000','10000','11110','10000','10000','10000'],
    'I': ['11111','00100','00100','00100','00100','00100','11111'],
    'S': ['01111','10000','10000','01110','00001','00001','11110'],
    'H': ['10001','10001','10001','11111','10001','10001','10001'],
}
WORDS = ['WAVE', 'TYPE', 'REEF', 'FISH']
ROM_HASHES = {
    'os3kneorom.os3kos': '32fe55bb50c1b58326bd303f14973b8402ddf8bf6662b210e4d5e9f931c7e6c0',
    'smallos3kneorom.os3kos': '6402c40878ba28747642ce474361b1596555b2a1f137db79c7ea8bb5b35a9523',
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def word_image(word):
    im = Image.new('1', (24, 8))
    for i, letter in enumerate(word):
        for y, row in enumerate(GLYPHS[letter]):
            for x, bit in enumerate(row):
                im.putpixel((i*6+x, y), int(bit))
    return im


def expected(row):
    """Independent pixel geometry; never derives expected images from a capture."""
    mode, n = row['mode'], row['iterations']
    im = Image.new('1', (264, 65))
    base = Image.new('1', (264, 64))
    count = 1 if mode == 4 else 4 if mode == 5 else 8
    if mode:
        for i in range(count):
            base.paste(word_image(WORDS[i % 4]), (16+(i % 4)*64, (12 if i < 4 else 40)+(n % 2 if 3 <= mode <= 6 else 0)))
    if mode == 2:
        im.paste(base.crop((0, 0, 264, 63)), (0, 1))
    elif mode < 7:
        im.paste(base, (0, 0))
    else:
        # A decrementing start-line moves ink down. Newly exposed rows either
        # wrap (bare register case) or are cleared; the HUD is screen-stationary.
        for y in range(64):
            for x in range(264):
                src = (y-n) % 64
                ink = base.getpixel((x, src)) if mode == 7 or y >= n else 0
                im.putpixel((x, y), ink)
        if mode in (9, 10):
            im.paste(0, (0, 0, 264, 8))
            im.paste(word_image('TYPE'), (0, 0))
            # Old HUD ink leaves through its blank eighth row as we scroll.
    if row['latency']:
        im.paste(word_image('WAVE'), (240, 56))
    return im


def distribution(values):
    values = sorted(values)
    assert values and min(values) >= 0
    return dict(count=len(values), min_ms=values[0]*1000,
                median_ms=statistics.median(values)*1000, max_ms=values[-1]*1000,
                p95_ms=values[math.ceil(.95*len(values))-1]*1000)


def modeled_clock(pllcr, pllfsr):
    """Same PLL equation as neo_vz_core.h; not a measured physical clock."""
    pll = 2*(14*((pllfsr & 255)+1)+((pllfsr >> 8) & 15)+1)*32768
    dma = pll//(2 if pllcr & 0x80 else 1)//(2 if pllcr & 0x20 else 1)
    n = (pllcr >> 8) & 7
    return dma//(1 if n >= 4 else 2 << n)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--trials', type=int, default=3)
    ap.add_argument('--repeats', type=int, default=17)
    ap.add_argument('--timing-only', action='store_true', help='Skip keyboard cases')
    a = ap.parse_args()
    if not 1 <= a.trials <= 10 or not 2 <= a.repeats <= 129:
        ap.error('trials must be 1–10; repeats must be 2–129')
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    romdir = out/'roms/asneo'
    romdir.mkdir(parents=True)
    for name, digest in ROM_HASHES.items():
        src = WORKSPACE/'Ghidra/Alphasmart Neo/SmartApplets'/name
        assert sha(src) == digest, name
        (romdir/name).symlink_to(src)
    assets = []
    for word in WORDS:
        im = word_image(word)
        assets.append([sum(im.getpixel((x,y)) << y for y in range(8)) for x in range(24)])
    (out/'LCDBenchmarkAssets.h').write_text('static const uint8_t words[4][24] = '+
        '{'+','.join('{'+','.join(map(str,w))+'}' for w in assets)+'};\n')
    flags = ['-m68000','-msoft-float','-fno-pic','-fno-pie','-fno-builtin',
             '-fomit-frame-pointer','-fshort-enums','-fno-store-merging','-Os',
             '-I'+str(REPO/'os3k'),'-I'+str(out)]
    def run(cmd):
        subprocess.run(list(map(str,cmd)),check=True)
    run(['m68k-linux-gnu-gcc',*flags,'-c',HERE/'LCDBenchmark.c','-o',out/'driver.o'])
    stubs = {'ClearScreen':0,'SetCursorMode':6,'DrawBitmap':18,
             'GetKey':37,'ScanKeyboard':41,'IsAutoRepeatEnabled':46,
             'IsStickyKeysEnabled':47,'IsSlowKeysEnabled':49,'GetSlowKeyDelay':50,
             'GetKeyReleaseEvents':51,'IsIdleSleepEnabled':93,'SetIdleSleepEnabled':94}
    (out/'syscalls.S').write_text('.text\n'+''.join(
        f'.globl {name}\n{name}: .word {0xa000+4*slot:#x}\n' for name,slot in stubs.items())+
        '.section .note.GNU-stack,"",@progbits\n')
    run(['m68k-linux-gnu-as','-m68000',out/'syscalls.S','-o',out/'syscalls.o'])
    (out/'link.ld').write_text('ENTRY(entry)\nSECTIONS { . = 0x60000; .text : { *(.text*) *(.rodata*) } .data : { *(.data*) } .bss : { *(.bss*) *(COMMON) } }\n')
    run(['m68k-linux-gnu-ld','-T',out/'link.ld',out/'driver.o',out/'syscalls.o','-o',out/'bench.elf'])
    run(['m68k-linux-gnu-objcopy','-O','binary',out/'bench.elf',out/'bench.bin'])
    symbols = {p[2]:int(p[0],16) for line in subprocess.check_output(
        ['m68k-linux-gnu-nm',str(out/'bench.elf')],text=True).splitlines() if len(p:=line.split())==3}
    assert symbols['framebuffer']+2112 < 0x74000
    (out/'disassembly.txt').write_text(subprocess.check_output(
        ['m68k-linux-gnu-objdump','-d',str(out/'bench.elf')],text=True))
    # Keep the exact executable and host-side source beside the measurements.
    for source in [Path(__file__),HERE/'LCDBenchmark.c',HERE/'LCDBenchmark.lua',HERE/'NeoLCD.lua']:
        (out/source.name).write_bytes(source.read_bytes())
    runs = [dict(mode=mode,latency=latency,inject=inject,trial=trial)
            for latency in ([0] if a.timing_only else [0,1])
            for mode in range(len(MODES))
            for inject in ([16,17,18] if latency else [0])
            for trial in range(a.trials)]
    lua_runs = '{'+','.join('{'+','.join(f'{k}={v}' for k,v in r.items())+'}' for r in runs)+'}'
    script = (HERE/'LCDBenchmark.lua').read_text()
    for key,value in dict(LCD=json.dumps(str(HERE/'NeoLCD.lua')), RUNS=lua_runs,
                          REPEATS=str(a.repeats), ENTRY=str(symbols['entry']),
                          BINARY=json.dumps(str(out/'bench.bin')), OUT=json.dumps(str(out))).items():
        script = script.replace('@'+key+'@',value)
    assert '@' not in script
    (out/'run.lua').write_text(script)
    mame = WORKSPACE/'mame/mame'
    manifest = dict(scope='Modeled Neo 3.15 guest time; real 68k instructions and ROM; not physical-device FPS or panel response',
                    firmware_sha256=ROM_HASHES,mame_sha256=sha(mame),flags=flags,
                    compiler=subprocess.check_output(['m68k-linux-gnu-gcc','--version'],text=True).splitlines()[0],
                    source_sha256={p.name:sha(p) for p in [Path(__file__),HERE/'LCDBenchmark.c',HERE/'LCDBenchmark.lua',HERE/'NeoLCD.lua']},
                    runs=runs,repeats=a.repeats)
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    with (out/'mame.log').open('w') as log:
        subprocess.run(list(map(str,[mame,'asneo','-rompath',out/'roms',
            '-nvram_directory',out/'nvram','-cfg_directory',out/'cfg','-video','none',
            '-sound','none','-nothrottle','-seconds_to_run','600','-autoboot_delay','0',
            '-autoboot_script',out/'run.lua', '-noreadconfig'])),cwd=out,env={**os.environ,'SDL_VIDEODRIVER':'dummy'},
            stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
    log = (out/'mame.log').read_text()
    assert 'PASS LCD benchmark' in log and 'FAIL' not in log, log[-2500:]
    rows = []
    for i, spec in enumerate(runs,1):
        stem = out/f'run-{i:03d}'
        row = json.loads(stem.with_suffix('.json').read_text())
        assert all(row[k] == v for k,v in spec.items() if k != 'inject')
        assert row['inject_marker'] == spec['inject']
        assert row['cursor_mode']==12
        settings = dict(zip(['slow_keys','slow_delay_80ms','sticky_keys','release_events',
                             'idle_sleep','auto_repeat'],row['keyboard_settings']))
        assert settings['slow_keys']==0 and settings['idle_sleep']==0
        row['keyboard_settings']=settings
        ref = stem.with_suffix('.reference.png')
        expected(row).convert('L').point(lambda v:0 if v else 255).save(ref)
        row['bitmap_assertion'] = compare([stem.with_suffix('.lcd.json')],ref,stem.with_suffix('.comparison'),screen_size=(264,65))
        capture = json.loads(stem.with_suffix('.lcd.json').read_text())
        roll = (-row['iterations']) % 64 if row['mode'] >= 7 else 0
        for sample in capture['samples']:
            for c in sample['controllers']:
                assert c['m_start_line']==roll and c['m_display_on']==1 and c['m_all_points']==0 and c['m_reset']==0
        row['lcd_sha256'] = sha(stem.with_suffix('.lcd.json'))
        row['modeled_cpu_hz'] = modeled_clock(row['pllcr'], row['pllfsr'])
        row['expected_words'] = WORDS
        if row['latency']:
            assert len(row['scan_seconds'])==row['iterations']
            events = {e['kind']:e['seconds'] for e in row['events']}
            row['accept_seconds'] = events['accepted']-events['matrix-down']
            row['ack_seconds'] = events['acknowledged']-events['matrix-down']
            assert 0 <= row['accept_seconds'] <= row['ack_seconds'] < 1
        else:
            assert row['iterations']==a.repeats
        rows.append(row)
    summary = []
    for mode,name in enumerate(MODES):
        timing = [r for r in rows if r['mode']==mode and not r['latency']]
        measured = distribution([v for r in timing for v in r['draw_seconds']])
        measured['name']=name
        measured['draws_per_second']=1000/measured['median_ms']
        clocks = {r['modeled_cpu_hz'] for r in timing}
        assert len(clocks)==1
        measured['modeled_cpu_hz']=clocks.pop()
        measured['median_clock_equivalent_cycles']=measured['median_ms']/1000*measured['modeled_cpu_hz']
        measured['batch_ms_per_frame']=statistics.median((r['end']-r['begin'])/r['iterations']*1000 for r in timing)
        latency = [r for r in rows if r['mode']==mode and r['latency']]
        if latency:
            measured['keyboard_scan_getkey']=distribution([v for r in latency for v in r['scan_seconds']])
            measured['render_plus_scan']=distribution([d+s for r in latency for d,s in zip(r['draw_seconds'],r['scan_seconds'])])
            measured['key_accept']=distribution([r['accept_seconds'] for r in latency])
            measured['key_ack']=distribution([r['ack_seconds'] for r in latency])
            measured['key_by_injection'] = {
                name:distribution([r['accept_seconds'] for r in latency if r['inject_marker']==marker])
                for name,marker in [('before-draw',16),('before-scan',17),('after-scan',18)]}
        summary.append(measured)
        print(f'{name:17s} median {measured["median_ms"]:9.4f} ms; batch {measured["batch_ms_per_frame"]:9.4f} ms/frame'+
              (f'; key {measured["key_accept"]["median_ms"]:.3f}–{measured["key_accept"]["max_ms"]:.3f} ms' if latency else ''))
    report = dict(status='passed',scope=manifest['scope'],summary=summary,runs=rows,
                  assertions=dict(exact_full_panel_bitmaps=len(rows),stable_samples_per_capture=3,
                                  controller_flags=True,cursor_geometry=True,cursor_hide_restore=True))
    (out/'results.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__ == '__main__':
    main()
