-- AS3000 installed-app lifecycle test. Exact controller DDRAM predicates;
-- no screenshots, fixed-address RAM loader, or replacement firmware functions.
local machine = manager.machine
local cpu = machine.devices[':maincpu']
local memory = cpu.spaces.program
local frame, phase, since = 0, 'boot', 0
local previous, stable, base, saved = '', 0, nil, {}
local function Screen()
    local rows = {}
    for _, tag in ipairs({':ks0066_0', ':ks0066_1'}) do
        local ddram = emu.item(assert(machine.devices[tag].items['0/m_ddram']))
        for _, offset in ipairs({0, 0x40}) do
            local s = ddram:read_block(offset, 40)
            s = s:gsub('.', function(c)
                return ({[0]='g', [1]='y', [2]='p', [3]='q'})[c:byte()] or c
            end)
            rows[#rows+1] = s
        end
    end
    return table.concat(rows, '\n')
end
local function Exists(name)
    local f = io.open(out..'/'..name, 'r')
    if f then f:close(); return true end
    return false
end
local function Save(name, value)
    local f = assert(io.open(out..'/'..name, 'w')); f:write(value); f:close()
end
local function Address(name)
    return base + (assert(symbols[name], name) & 0x7fffffff)
end
local function Next(name)
    phase, since = name, frame
end
local escape
for _, input in pairs(machine.ioport.ports[':COL.4'].fields) do
    if input.mask == 0x80 then escape = input end
end
emu.register_frame_done(function()
    frame = frame + 1
    local ok, err = pcall(function()
        local screen = Screen()
        stable = screen == previous and stable+1 or 1
        previous = screen
        if phase ~= 'running' then
            assert(frame-since < 3600, phase..' deadline\n'..screen)
        end
        if phase == 'boot' and stable >= 3 and machine.natkeyboard.empty then
            if screen:find('MTP file transfer', 1, true) then
                base = cpu.state.A5.value
                assert(base > 0x400 and base < 0x40000)
                saved.count = memory:read_u8(0xF4E)
                if personality == 'p' then
                    machine.natkeyboard:post('p'); Next('personality')
                elseif access == 'r' then
                    machine.natkeyboard:post('r'); Next('access')
                else Next('starting') end
            elseif screen:lower():find('data', 1, true) or
                   screen:lower():find('battery', 1, true) then
                machine.natkeyboard:post('y'); Next('boot-accepted')
            elseif screen:find('File Manager', 1, true) or
                   screen:find('enter key to restart', 1, true) then
                machine.natkeyboard:post('\r'); Next('boot-accepted')
            end
        elseif phase == 'boot-accepted' and stable >= 3 and machine.natkeyboard.empty then
            if screen:find('MTP file transfer', 1, true) then Next('boot')
            elseif screen:find('File Manager', 1, true) or
                   screen:find('enter key to restart', 1, true) then
                machine.natkeyboard:post('\r'); Next('boot')
            end
        elseif phase == 'personality' and stable >= 3 and machine.natkeyboard.empty and
               screen:find('PTP file transfer', 1, true) then
            if access == 'r' then
                machine.natkeyboard:post('r'); Next('access')
            else Next('starting') end
        elseif phase == 'access' and stable >= 3 and machine.natkeyboard.empty then
            assert(screen:find('Mode changed: reconnect USB', 1, true))
            Next('starting')
        elseif phase == 'starting' and stable >= 3 and
               (screen:find('USB requires', 1, true) or
                screen:find('USB file table unavailable', 1, true) or
                screen:find('USB folder unavailable', 1, true) or
                screen:find('USB controller did not respond', 1, true)) then
            error('UsbStart stage='..memory:read_u32(Address('g_startError')))
        elseif phase == 'starting' and stable >= 3 and
               screen:find('Esc:files', 1, true) and
               memory:read_u8(Address('g_active')) == 1 and
               memory:read_u8(Address('g_ptp')) == (personality == 'p' and 1 or 0) and
               memory:read_u8(Address('g_writable')) == (access == 'w' and 1 or 0) then
            if raw and memory:read_u8(Address('g_raw')) == 0 then
                machine.natkeyboard:post('x'); Next('raw')
                return
            end
            saved.usb = memory:read_u32(Address('g_savedImr')) & 0x100000
            assert(memory:read_u32(0xfffff304) & 0x100000 ~= 0)
            assert(cpu.state.SR.value & 0x700 == 0)
            Save('ready', 'installed FileManager owns USB\n'); Next('running')
        elseif phase == 'raw' and stable >= 3 and machine.natkeyboard.empty and
               screen:find('raw export ON', 1, true) then
            Next('starting')
        elseif phase == 'running' then
            assert(frame-since < 60*300, 'host deadline')
            if Exists('codec-fixture-request') and not Exists('codec-fixture-ready') then
                -- Only the uploaded document in our disposable second folder.
                local record = memory:read_u32(0xF52)
                assert(memory:read_u8(0xF56) == 1)
                local address, capacity = memory:read_u32(record), memory:read_u32(record+12)
                assert(memory:read_u16(record+0x46) == 0xFF, 'named-document tag')
                local encoded = '## Native\rVisible '..string.rep(string.char(0xA7),512)..
                    string.char(0xB1,4,0xB1)..'bold'..string.char(0xB2,4,0xB2)..' caf'..
                    string.char(0xE9)..' '..string.char(0xB0,0xB0,0xB0)..
                    string.char(0xB1,1,0xB1)..'HIDDEN'..string.char(0xB2,1,0xB2)..
                    string.char(0xBF,8)..'UNDO'..string.char(8,0xBF)..'\r'
                assert(#encoded <= capacity and memory:read_u32(record+0x20)&4 ~= 0)
                for i=1,#encoded do memory:write_u8(address+i-1,encoded:byte(i)) end
                memory:write_u32(record+4,#encoded)
                memory:write_u32(record+8,#encoded)
                Save('codec-fixture-ready', 'disposable encoded source installed\n')
            end
            if Exists('reset-request') and not Exists('reset-armed') then
                saved.resets = memory:read_u32(Address('g_stats')+8)
                Save('reset-armed', 'armed\n')
            end
            if saved.resets and memory:read_u32(Address('g_stats')+8) > saved.resets then
                Save('reset-observed', 'guest processed reset\n')
            end
            if Exists('stop') then escape:set_value(1); Next('escape') end
        elseif phase == 'escape' then
            if memory:read_u8(Address('g_active')) == 0 then
                escape:clear_value(); Next('returned')
            end
        elseif phase == 'returned' and stable >= 3 and
               screen:find('File Manager: applets', 1, true) then
            assert(memory:read_u32(0xfffff304) & 0x100000 == saved.usb,
                   'USB IRQ mask restoration')
            assert(memory:read_u8(0xF4E) == saved.count, 'upload cleanup')
            assert(memory:read_u32(Address('g_stats')+4) == 0, 'I2C NACK')
            Save('passed', 'PASS installed FileManager USB lifecycle\n')
            print('PASS installed FileManager USB lifecycle'); machine:exit()
        end
    end)
    if not ok then
        Save('failure', tostring(err)..'\nPC='..string.format('%x',cpu.state.PC.value))
        print('FAIL '..tostring(err)); machine:exit()
    end
end)
