#!/usr/bin/env python3
"""Execute the RAM blob on AS3000/Neo CPUs in disposable MAME sessions."""
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WS = ROOT.parent
BLOB = HERE / 'build/PowerWorker.bin'


def Check():
    subprocess.run(['make', '-C', str(HERE)], check=True, stdout=subprocess.DEVNULL)
    blob = BLOB.read_bytes()
    assert len(blob) == 34
    assert blob.hex() == '40e7007c07003038fb0a08000000660e203c01000000538066fc46df4e7570ff60f8'
    with tempfile.TemporaryDirectory(prefix='power-key-') as temp:
        out = Path(temp)
        for model, binary in [('asma3k', 'mame'), ('asneo', 'neodiag')]:
            run = out / model
            run.mkdir()
            rompath = WS / 'mame/roms'
            if model == 'asneo':
                # Original ROMs only; no existing saved RAM/flash is opened.
                rompath = run / 'roms'
                dest = rompath / 'asneo'
                dest.mkdir(parents=True)
                source = WS / 'Ghidra/Alphasmart Neo/SmartApplets'
                for name in ['smallos3kneorom.os3kos', 'os3kneorom.os3kos']:
                    (dest / name).write_bytes((source / name).read_bytes())
            script = run / 'check.lua'
            script.write_text('local bytes={' + ','.join(map(str, blob)) + '}\n' + r'''
local cpu=manager.machine.devices[":maincpu"]
local mem=cpu.spaces.program
print('Power-key CPU script loaded')
local code,stack,done=0x30000,0x34000,0x30100
local stage,started,sawMasked=0,0,false
local function Begin(watchdog)
    print('Starting CPU case '..watchdog)
    for i,b in ipairs(bytes) do mem:write_u8(code+i-1,b) end
    -- Exercise the same loop with a shorter count; don't test wall-clock delay.
    mem:write_u32(code+0x12,0x00040000)
    mem:write_u16(done,0x60fe)
    mem:write_u32(stack,done)
    mem:write_u32(0xfffff304,0x00ffffff)
    mem:write_u16(0xfffffb0a,watchdog)
    cpu.state.SR.value=0x2505
    cpu.state.SP.value=stack
    cpu.state.PC.value=code
    started=manager.machine.time:as_double()
end
local function Step()
    local now=manager.machine.time:as_double()
    if stage==0 then
        Begin(0);stage=1
    elseif stage<=2 then
        local pc=cpu.state.PC.value
        if pc>=code+0x10 and pc<=code+0x1a then
            assert((cpu.state.SR.value&0x700)==0x700,'interrupt mask')
            sawMasked=true
        end
        if pc==done or pc==done+2 or pc==done+4 then
            assert(cpu.state.SP.value==stack+4,'stack restoration')
            assert(cpu.state.SR.value==0x2505,'SR restoration')
            local expected=stage==1 and 0 or 0xffffffff
            assert((cpu.state.D0.value&0xffffffff)==expected,'result')
            assert(mem:read_u16(0xfffffb0a)==stage-1,'watchdog modified')
            if stage==1 then
                assert(sawMasked,'RAM loop not observed')
                print('PASS RAM loop (count accelerated), SR/SP restored')
                Begin(1);stage=2
            else
                print('PASS enabled watchdog refused, state unchanged')
                print('PASS power-key CPU checks; physical switch not modeled')
                stage=3;manager.machine:exit()
            end
        end
        assert(now-started<6,string.format('RAM worker deadline PC=%08X SR=%04X D0=%08X',pc,cpu.state.SR.value,cpu.state.D0.value))
    end
end
PowerKeySubscription=emu.add_machine_frame_notifier(function()
    local ok,err=pcall(Step)
    if not ok then print('LUA ERROR: '..tostring(err));manager.machine:exit() end
end)
''')
            applet = (['-applet', str(HERE / 'build/PowerKey.OS3KApp')]
                      if model == 'asma3k' else [])
            result = subprocess.run([
                str(WS / 'mame' / binary), model, '-rompath', str(rompath),
                '-nvram_directory', str(run / 'nvram'), '-cfg_directory', str(run / 'cfg'),
                '-video', 'none', '-sound', 'none', '-nothrottle',
                '-frameskip', '0', '-noautoframeskip', '-skip_gameinfo',
                '-pluginspath', str(WS / 'mame/plugins'),
                '-seconds_to_run', '8', '-autoboot_delay', '0',
                '-autoboot_script', str(script)] + applet, cwd=run,
                env={**os.environ, 'SDL_VIDEODRIVER': 'dummy'},
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
            passed = 'PASS power-key CPU checks' in result.stdout
            if result.returncode or not passed or 'LUA ERROR' in result.stdout:
                raise RuntimeError(model + '\n' + result.stdout)
            print(model + ': ' + '\n'.join(line for line in result.stdout.splitlines()
                                           if line.startswith('PASS ')))


if __name__ == '__main__':
    Check()
