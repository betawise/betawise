-- Original A1D0/A1D4 handlers, disposable seeded table; no screen oracle.
local machine=manager.machine
local cpu=machine.devices[':maincpu']
local m=cpu.spaces.program
local neo,old=@NEO@,@OLD@
local code,data,stack=neo and 0x70000 or 0x36000,neo and 0x74000 or 0x38000,neo and 0x7f000 or 0x3f000
local entry=old and 0x109a or (neo and 0x10d2 or 0x1042)
local delta=old and 0x58 or (neo and 0x90 or 0)
local function fill(a,n,v) for i=0,n-1 do m:write_u8(a+i,v or 0) end end
local function put(a,s) for i=1,#s do m:write_u8(a+i-1,s:byte(i)) end;m:write_u8(a+#s,0) end
local function bytes(a,n) local t={};for i=0,n-1 do t[#t+1]=string.char(m:read_u8(a+i)) end;return table.concat(t) end
local allowed=neo and not old and 0x1d or 0xd
local masks={0,1,2,4,8,0x10,0x20,0x40,0x80,3,6,0xa,0xf,0x80000000,0x80000002,0x80000001}
local baselines={6,0x80000002,0xffffffff}
local cases={}
for _,mask in ipairs(masks) do
    for _,initial in ipairs(baselines) do
        for _,set in ipairs({0,1,2}) do cases[#cases+1]={mask=mask,initial=initial,set=set} end
    end
end
local index,phase,frame,deadline=0,'start',0,0
local before,guards,p,expected
local function call(slot)
    m:write_u16(code,0xa000+4*slot);m:write_u16(code+2,0x60fe);m:write_u32(stack,code+2)
    m:write_u32(stack+4,1);m:write_u32(stack+8,p.mask);m:write_u32(stack+12,p.set)
    cpu.state.SR.value=0x2000;cpu.state.SP.value=stack;cpu.state.PC.value=code
    deadline=frame+30
end
local function returned()
    local pc=cpu.state.PC.value
    if pc~=code+2 and pc~=code+4 then assert(frame<deadline,string.format('return deadline PC=%x D0=%x',pc,cpu.state.D0.value));return false end
    assert(cpu.state.SP.value==stack+4,'SP');return true
end
local function seed()
    -- One active file plus a clipboard neighbor. No saved session is loaded.
    local buffer=old and 0x69c0 or (neo and 0x1509c or 0x4558)
    fill(entry,0x90)
    if index==1 then fill(buffer,0x20000) end
    put(buffer,'')
    m:write_u32(entry,buffer); m:write_u32(entry+4,0); m:write_u32(entry+8,0)
    m:write_u32(entry+12,0x10000); m:write_u32(entry+0x20,6); m:write_u16(entry+0x44,1); put(entry+0x34,'Probe')
    local clip=entry+0x48
    m:write_u32(clip,buffer+0x10000); m:write_u32(clip+12,0x10000)
    m:write_u32(clip+0x20,4); m:write_u16(clip+0x44,0xcb); put(clip+0x34,'Clipboard')
    m:write_u32(0x3446+delta,clip); m:write_u32(0x344a+delta,clip)
    m:write_u32(0x3442+delta,entry); m:write_u32(0x354e+delta,buffer+0x20000)
    m:write_u32(0x355c+delta,0); m:write_u16(0xe02+delta,0)
    m:write_u32(0xf42+delta,entry); m:write_u8(0xf46+delta,1)
    m:write_u8(old and 0x3e4a or (neo and 0x3e82 or 0x3df2),0)
    m:write_u8(old and 0x3e4b or (neo and 0x3e83 or 0x3df3),0)
    put(entry+0x18,'prior!');put(entry+0x48+0x18,'clip!!')
    m:write_u32(entry+0x20,p.initial)
    fill(data-16,112,0xa5)
    guards=bytes(data-16,112);before=bytes(entry,0x90)

end
emu.register_frame_done(function()
    frame=frame+1
    if not neo then
        if frame==60 then machine.natkeyboard:post('y') end
        if frame==200 or frame==450 then machine.natkeyboard:post('\r') end
    end
    local ok,err=pcall(function()
        -- Wait for firmware to install its normal A-line dispatcher.
        if frame<(neo and 150 or 540) then return end
        assert(m:read_u32(0x28)>=0x400000,'A-line dispatcher missing')
        local function intact()
            assert(bytes(data-16,112)==guards,'scratch guards changed')
            local after=bytes(entry,0x90)
            assert(after:sub(1,0x20)==before:sub(1,0x20),'record prefix')
            assert(after:sub(0x25)==before:sub(0x25),'record suffix/clipboard')
        end
        local function query(wantFlags)
            local want=(p.mask&allowed)==0 and 0xfffffff2 or ((wantFlags&p.mask)~=0 and 1 or 0)
            assert(cpu.state.D0.value==want,string.format('query mask=%08x flags=%08x got=%08x expected=%08x',p.mask,wantFlags,cpu.state.D0.value,want))
            assert(m:read_u32(entry+0x20)==wantFlags,'query changed flags');intact()
        end
        if phase=='start' then
            index=index+1
            if index>#cases then print('PASS flag masks complete '..#cases..' updates / '..(2*#cases)..' queries');machine:exit();return end
            p=cases[index];seed();call(117);phase='query-before'
        elseif phase=='query-before' and returned() then
            query(p.initial);call(116);phase='update'
        elseif phase=='update' and returned() then
            local accepted=(p.mask&allowed)~=0
            local status=accepted and 1 or 0xfffffff2
            assert(cpu.state.D0.value==status,'update status')
            expected=p.initial
            if accepted then
                expected=p.set==1 and (p.initial|p.mask) or (p.initial&(~p.mask&0xffffffff))
            end
            assert(m:read_u32(entry+0x20)==expected,string.format('update mask=%08x set=%d before=%08x got=%08x expected=%08x',p.mask,p.set,p.initial,m:read_u32(entry+0x20),expected))
            intact()
            if not accepted then assert(bytes(entry,0x90)==before,'rejection changed records') end
            call(117);phase='query-after'
        elseif phase=='query-after' and returned() then
            query(expected)
            print(string.format('PASS mask=%08x set=%d before=%08x after=%08x status=%d guards/records',p.mask,p.set,p.initial,expected,(p.mask&allowed)~=0 and 1 or -14))
            phase='start'
        end
    end)
    if not ok then print('FAIL flag masks '..tostring(err));machine:exit() end
end)
