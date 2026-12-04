-- Actual native foreground changes. RAM/message counters, never screen inference.
local machine=manager.machine;local cpu=machine.devices[':maincpu'];local m=cpu.spaces.program
local frame=0
local bootChoice,held,releaseAt
local bootSeen={}
local function key(name)
 for row=0,15 do for _,f in pairs(machine.ioport.ports[':ROW'..row].fields)do
  if f.name:sub(1,#name+2)==name..' ['then return f end
 end end
 error('missing key '..name)
end
local bootTap=m:install_read_tap(0x426466,0x426467,'memory-focus-bootstrap',function()
 local a=cpu.state.A4.value
 if a>0x400 and a<0x80000 then local q=m:read_u8(a);if q==0xf or q==0x69 then bootChoice=q end end
end)
local function base(id)
 for i=1,31 do local p=m:read_u32(0xe0a+4*i)
  if p>=0x400000 and p<0x800000 and m:read_u16(p+0x14)==id then return m:read_u32(0x355e+4*i)end
 end
 return 0
end
local function value(id,name)local b=base(id);return b~=0 and m:read_u32(b+fields[name]) or 0 end
local function wait(fn,label)
 local limit=frame+1200
 repeat if fn()then return end;assert(frame<limit,'deadline '..label);coroutine.yield()until false
end
local function idle()return cpu.state.PC.value==0x426758 and not held end
local function pulse(name)
 wait(function()return not held end,'released input')
 held=key(name);held:set_value(1);releaseAt=frame+6 -- specified native key pulse
 wait(function()return not held end,'key release')
 wait(idle,'native key wait')
end
local main=coroutine.create(function()
 wait(function()return base(0xa1ed)~=0 and value(0xa1ed,'init_count')==1 and idle()end,'native init')
 if value(0xa1ed,'focus_count')==0 then pulse('Applets');pulse('Down');pulse('Enter')end
 wait(function()return value(0xa1ed,'focus_count')==1 and idle()end,'first focus')
 local a,b=base(0xa1ed),base(0xa1ee)
 assert(a~=0 and b~=0 and a~=b,'independent native A5 allocations')
 pulse('A')
 wait(function()return value(0xa1ed,'marker')==0x61 and idle()end,'first applet input')
 pulse('Applets');pulse('Down');pulse('Enter')
 wait(function()return value(0xa1ee,'focus_count')==1 and idle()end,'second native focus')
 pulse('B')
 wait(function()return value(0xa1ee,'marker')==0x62 and idle()end,'second applet input')
 pulse('Applets');pulse('Up');pulse('Enter')
 wait(function()return value(0xa1ed,'focus_count')==2 and idle()end,'return native focus')
 assert(base(0xa1ed)==a and base(0xa1ee)==b,'focus moved A5')
 assert(value(0xa1ed,'marker')==0x61 and value(0xa1ee,'marker')==0x62,'private A5 markers')
 assert(value(0xa1ed,'init_count')==1 and value(0xa1ee,'init_count')==1,'focus reran INIT')
 for i=0,31 do assert(m:read_u8(a+fields.owned+i)==0x61 and m:read_u8(b+fields.owned+i)==0x62,'private A5 payload')end
 for i=0,15 do assert(m:read_u8(0x5dbe+i)==0x62,'shared scratch overwritten by B')end
 print('PASS native memory focus');machine:exit()
end)
emu.register_frame_done(function()
 frame=frame+1
 assert(bootTap) -- retain the native read observer for the complete run
 if held and frame>=releaseAt then held:clear_value();held=nil end
 if bootChoice and not bootSeen[bootChoice] and not held then
  local name=bootChoice==0xf and 'Y' or 'Enter';held=key(name);held:set_value(1);releaseAt=frame+6;bootSeen[bootChoice]=true
 end
 if coroutine.status(main)=='dead'then return end
 local ok,err=coroutine.resume(main)
 if not ok then print(string.format('FAIL native memory focus %s A=%x/%x B=%x/%x PC=%x',tostring(err),value(0xa1ed,'init_count'),value(0xa1ed,'focus_count'),value(0xa1ee,'init_count'),value(0xa1ee,'focus_count'),cpu.state.PC.value)..string.format(' bases=%x/%x init=%x choice=%s',base(0xa1ed),base(0xa1ee),m:read_u16(0x35f8),tostring(bootChoice)));machine:exit()end
end)
