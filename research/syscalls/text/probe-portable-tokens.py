#!/usr/bin/env python3
"""Check writer token prerequisites on original AS3000/Neo ROMs in disposable RAM."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
WORKSPACE = REPO.parent


def lua_bytes(data):
    return 'string.char(' + ','.join(str(byte) for byte in data) + ')'


def make_script(neo, output):
    template = (HERE / 'probe.lua.in').read_text()
    prefix = template[:template.index('local cases=')].replace('@NEO@', str(neo).lower())
    setup = '''
local cases,results,failures={},{},{}
local function add(slot,args,prepare,check) cases[#cases+1]={slot,args,prepare,check} end
local function hex(text) return(text:gsub('.',function(c)return string.format('%02X',c:byte())end))end
local function record(name,expected,actual)
 if expected~=actual then failures[#failures+1]=name;print('MISMATCH '..name..': '..tostring(actual)..' ~= '..tostring(expected))end
 results[#results+1]=string.format('{"name":%q,"expected":%q,"actual":%q}',name,tostring(expected),tostring(actual))
end
local function scanstate(text)
 file(text);state();fill(cursor,44);m:write_u32(cursor,editor)
 if neo then
  local font=m:read_u32(0x5c68)
  assert(font>=0x1000 and font<0x800000,'initialized native font')
  for i=0,3 do m:write_u32(editor+0x4e+4*i,font)end
  m:write_u32(cursor+0x10,font)
 end
 fill(data+0x800,256,0xa5)
end
'''
    rows = []
    for mask in (1, 2, 4, 8, 12):
        encoded = b'a' + bytes((0xb1, mask, 0xb1)) + b'h' + bytes((0xb2, mask, 0xb2)) + b'b'
        rows.append((f'region {mask:02X}', encoded, b'ab' if mask & 1 else b'ahb'))
    rows.append(('quoted literal', b'a\xb0\xb1\xb0b', b'a\xb1b'))
    for length in (7, 61, 64):
        # Exact framing used by CoWriter's selected BWJ5 journal. Payload is
        # uninterpreted by the ROM; it includes NULs and reserved token bytes.
        payload = (b'RBWJ5\0\xb1\xbf' * length)[:length - 4]
        packet = bytes((0xbf, length)) + payload + bytes((length, 0xbf))
        assert len(packet) == length
        rows.append((f'journal BF {length}', b'a' + packet + b'b', b'ab'))
    rows.append(('hidden deletion', b'a\xb1\x01\xb1deleted\xb2\x01\xb2b', b'ab'))

    for name, encoded, plain in rows:
        for mode, reverse in ((0, 0), (1, 0), (1, 1)):
            expected = encoded if mode == 0 else plain[::-1] if reverse else plain
            if name == 'quoted literal' and reverse:
                # AS 4D5608 and Neo 42931E read token-start - 1, not the
                # escaped payload at token-start + 1. Characterize the known
                # shared ROM defect; this is not correct quote conversion.
                expected = b'baa'
            setup += f'''
add(179,{{cursor,200,data+0x800,{reverse},{mode},{mode},0,0,1,0}},function()
 scanstate({lua_bytes(encoded)})
 m:write_u32(cursor+4,{len(encoded) if reverse else 0})
end,function()
 local length=cpu.state.D0.value
 record('{name} mode {mode} reverse {reverse} count',{len(expected)},length)
 record('{name} mode {mode} reverse {reverse} bytes','{expected.hex().upper()}',hex(bytes(data+0x800,length)))
 record('{name} mode {mode} reverse {reverse} offset',{0 if reverse else len(encoded)},m:read_u32(cursor+4))
 record('{name} output boundary',0xa5,m:read_u8(data+0x800+length))
end)
'''
    for mask in (1, 2, 4, 8, 12):
        for marker, reverse, initial, expected in ((0xb1, 0, 0, mask), (0xb2, 0, mask, 0),
                                                  (0xb1, 1, mask, 0), (0xb2, 1, 0, mask)):
            setup += f'''
add(179,{{cursor,3,data+0x800,{reverse},0,0,0,0,1,0}},function()
 scanstate({lua_bytes(bytes((marker, mask, marker)))})
 m:write_u32(cursor+4,{3 if reverse else 0});m:write_u16(cursor+12,{initial})
end,function()
 record('flags {mask:02X} token {marker:02X} reverse {reverse} count',3,cpu.state.D0.value)
 record('flags {mask:02X} token {marker:02X} reverse {reverse} state',{expected},m:read_u16(cursor+12))
end)
'''
    for selector, expected in ((0, 2 if neo else 1), (0x400, 65 if neo else 4),
                               (0x500, 264 if neo else 40)):
        setup += f'''
add(174,{{0,{selector},data+0x900}},function()m:write_u32(data+0x900,0xa5a5a5a5)end,function()
 record('system selector {selector:04X} supported',1,cpu.state.D0.value&255)
 record('system selector {selector:04X} value',{expected},m:read_u32(data+0x900))
end)
'''
    setup += f'''
add(174,{{0,0x4000,data+0x900}},function()m:write_u32(data+0x900,0xa5a5a5a5)end,function()
 record('small font supported',{1 if neo else 0},cpu.state.D0.value&255)
 local pointer=m:read_u32(data+0x900)
 {'record("small font height",9,m:read_u8(pointer))' if neo else 'record("small font unavailable leaves output",0xa5a5a5a5,pointer)'}
end)
add(183,{{editor,0,0,0,0,0}},function()scanstate('ab');m:write_u16(editor+0x4a,1)end,function()
 record('font setter capability',{0x2000005 if neo else 0x2000003},cpu.state.D0.value)
end)
'''
    engine = template[template.index('local frame,index,phase,failed='):]
    # Original fresh-battery prompts poll the keyboard before reaching STOP.
    # Await either initialized idle state; never substitute a fixed boot sleep.
    stop_pc = 0x426756 if neo else 0x4d12c2
    poll_start, poll_end = (0x423a80, 0x423b40) if neo else (0x4ce9c8, 0x4cea54)
    vector = 0x426768 if neo else 0x4d12d4
    font_ready = 'and m:read_u32(0x5c68)~=0' if neo else ''
    readiness = f"""local firmware_ready=false
"""
    engine = engine.replace("if failed then return end;frame=frame+1;if frame<first then return end", f"""
 if failed then return end
 frame=frame+1
 if not firmware_ready then
  local pc=cpu.state.PC.value
  if (pc=={stop_pc} or pc=={stop_pc + 2} or (pc>={poll_start} and pc<={poll_end}))
      and m:read_u32(0x28)=={vector} {font_ready} then firmware_ready=true
  elseif frame<1800 then return
  else failed=true;print('FAIL text firmware readiness deadline PC='..string.format('%x',pc));machine:exit();return end
 end
""")
    engine = readiness + engine
    engine = engine.replace('phase=phase+1;if phase==4 then', '''phase=phase+1;
 local return_pc=code+(cases[index][1]>10000 and 6 or 2)
 if cpu.state.PC.value==return_pc or cpu.state.PC.value==return_pc+2 then''')
    engine = engine.replace("print('PASS slot '..p[1]..' case '..index);phase=-1 end", "print('CHECK slot '..p[1]..' case '..index);phase=-1 else assert(phase<180,'call return deadline')end")
    finish = (f"local log=assert(io.open({json.dumps(str(output / 'results.json'))},'w'));"
              "log:write('['..table.concat(results,',')..']');log:close();"
              "print('DONE portable tokens '..#cases..' cases '..#failures..' mismatches');machine:exit();return")
    engine = engine.replace("print('PASS text probe '..#cases..' cases');machine:exit();return", finish)
    assert '@' not in prefix + setup + engine
    return prefix + setup + engine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    inventory = json.loads((REPO / 'research/abi-audit/rom-inventory.json').read_text())
    roms = output / 'roms/asneo'
    roms.mkdir(parents=True)
    for name in ('os3kneorom.os3kos', 'smallos3kneorom.os3kos'):
        (roms / name).symlink_to(WORKSPACE / 'Ghidra/Alphasmart Neo/SmartApplets' / name)
    mismatches = []
    for rom in inventory:
        if rom['name'] not in ('as3000', 'neo_3_15'):
            continue
        source = WORKSPACE / rom['path']
        assert hashlib.sha256(source.read_bytes()).hexdigest() == rom['sha256']
        neo = rom['name'] == 'neo_3_15'
        case = output / rom['name']
        case.mkdir()
        script = case / 'probe.lua'
        script.write_text(make_script(neo, case))
        command = [WORKSPACE / 'mame' / ('neodiag' if neo else 'mame'),
                   'asneo' if neo else 'asma3k', '-rompath',
                   output / 'roms' if neo else WORKSPACE / 'mame/roms',
                   '-nvram_directory', case / 'nvram', '-cfg_directory', case / 'cfg',
                   '-video', 'none', '-sound', 'none', '-nothrottle', '-seconds_to_run', '40',
                   '-autoboot_delay', '0', '-autoboot_script', script]
        with (case / 'mame.log').open('w') as log:
            subprocess.run([str(value) for value in command], cwd=output,
                           env={**os.environ, 'SDL_VIDEODRIVER': 'dummy'},
                           stdout=log, stderr=subprocess.STDOUT, timeout=90, check=True)
        log = (case / 'mame.log').read_text()
        assert 'DONE portable tokens' in log and 'FAIL ' not in log, log[-2000:]
        results = json.loads((case / 'results.json').read_text())
        differences = [result for result in results if result['expected'] != result['actual']]
        mismatches.extend((rom['name'], result) for result in differences)
        print(rom['name'], len(results), 'native API assertions;', len(differences),
              'semantic mismatches', flush=True)
    assert not mismatches, mismatches


if __name__ == '__main__':
    main()
