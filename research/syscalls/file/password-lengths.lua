-- Original A1DC handler, disposable seeded table; no screen oracle.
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
local lengths={0,4,5,6,7,64}
local index,phase,frame,deadline=0,'start',0,0
local before,source,expected,n
local function call(read)
    m:write_u16(code,0xa1dc);m:write_u16(code+2,0x60fe);m:write_u32(stack,code+2)
    m:write_u32(stack+4,1);m:write_u32(stack+8,data);m:write_u32(stack+12,read)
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
    fill(entry,0x90); fill(buffer,0x20000); put(buffer,'')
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
    fill(data-16,112,0xa5);put(data,string.sub(string.rep('Ab3x',16),1,n))
    source=bytes(data-16,112);before=bytes(entry,0x90)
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
        if phase=='start' then
            index=index+1
            if index>#lengths then print('PASS password lengths complete');machine:exit();return end
            n=lengths[index];seed();call(0);phase='write'
        elseif phase=='write' and returned() then
            assert(cpu.state.D0.value==(n<=6 and 1 or 0xfffffff8),'write status')
            assert(bytes(data-16,112)==source,'source/guards changed')
            local after=bytes(entry,0x90)
            if n>6 then assert(after==before,'rejection changed file/clipboard records')
            else
                assert(after:sub(1,0x18)==before:sub(1,0x18),'record prefix')
                assert(after:sub(0x20)==before:sub(0x20),'record suffix/clipboard')
                assert(bytes(entry+0x18,n+1)==string.sub(string.rep('Ab3x',16),1,n)..'\0','stored password')
            end
            expected=n<=6 and string.sub(string.rep('Ab3x',16),1,n) or 'prior!'
            before=after;fill(data-16,112,0xa5);call(1);phase='read'
        elseif phase=='read' and returned() then
            assert(cpu.state.D0.value==1,'read status')
            assert(bytes(data,#expected+1)==expected..'\0','readback')
            assert(bytes(data-16,16)==string.rep(string.char(0xa5),16),'read prefix guard')
            assert(bytes(data+7,89)==string.rep(string.char(0xa5),89),'read suffix guard')
            assert(bytes(entry,0x90)==before,'read changed records')
            print(string.format('PASS length=%d write=%d readback=%q source/guards/records intact',n,n<=6 and 1 or -8,expected))
            phase='start'
        end
    end)
    if not ok then print('FAIL password lengths '..tostring(err));machine:exit() end
end)
