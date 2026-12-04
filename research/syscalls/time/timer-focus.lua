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
local A,B=0xa1ed,0xa1ee
local function at(id,name)return base(id)+fields[name]end
local function set(id,name,v)m:write_u32(at(id,name),v)end
local function trace(id,off)return m:read_u32(at(id,'trace')+off)end
local function flag(id)return m:read_u8(at(id,'timer_record')+4)end
local function handle(id)return m:read_u16(at(id,'timer_record')+6)end
local function guards(id)
 local t=at(id,'timer_record');local r=at(id,'trace')
 assert(m:read_u32(t)==0x1122aabb and m:read_u32(t+8)==0x3344ccdd and m:read_u8(t+5)==0x5a,'timer storage guards')
 assert(m:read_u32(r)==0x5566eeff and m:read_u32(r+20)==0x778899aa,'callback trace guards')
end
local function report(label,id)
 print(string.format('TRACE %s owner=%04x event=%02x flag=%02x callback_A5=%08x owner_A5=%08x SR=%04x count=%d',label,id,trace(id,8)&255,flag(id),trace(id,4),base(id),trace(id,12)&65535,trace(id,16)))
end
local function toB()
 local next=value(B,'focus_count')+1;local lost=value(A,'lost_count')+1
 pulse('Applets');pulse('Down');pulse('Enter')
 wait(function()return value(B,'focus_count')==next and value(A,'lost_count')==lost and idle()end,'native A-to-B transfer')
end
local function toA()
 local next=value(A,'focus_count')+1;local lost=value(B,'lost_count')+1
 pulse('Applets');pulse('Up');pulse('Enter')
 wait(function()return value(A,'focus_count')==next and value(B,'lost_count')==lost and idle()end,'native B-to-A transfer')
end
local main=coroutine.create(function()
 wait(function()return base(A)~=0 and value(A,'init_count')==1 and idle()end,'native INIT')
 if value(A,'focus_count')==0 then pulse('Applets');pulse('Down');pulse('Enter')end
 wait(function()return value(A,'focus_count')==1 and idle()end,'A first focus')
 local ownerA,ownerB=base(A),base(B)
 guards(A);guards(B)
 -- Expiry after real focus loss, while B runs a bounded C wait with B's A5.
 pulse('E');assert(value(A,'start_status')==0 and flag(A)==0xa5 and handle(A)~=0xffff,'A start expiry case')
 toB();assert(trace(A,16)==0 and flag(A)==0xa5,'timer changed during transfer')
 set(B,'observed_flag',at(A,'timer_record')+4)
 pulse('W')
 wait(function()return value(B,'done')==3 and idle()end,'B bounded expiry wait')
 assert(trace(A,16)==1 and (trace(A,8)&255)==1 and flag(A)==1,'expiry notification/callback')
 assert(trace(A,4)==ownerB and trace(A,4)~=ownerA,'expiry owner A5 was installed')
 assert(value(B,'wait_base_before')==ownerB and value(B,'wait_base_after')==ownerB,'B A5 not restored')
 assert((trace(A,12)&0x700)~=0,'expiry not interrupt context')
 guards(A);guards(B);report('expiry-after-focus',A)
 print('PASS expiry continues across native focus loss; callback inherits interrupted B A5')
 -- Cancellation from B, then remain in B beyond the original 3-second deadline.
 toA();pulse('E');assert(value(A,'start_status')==0,'A start cancel case')
 toB();assert(trace(A,16)==0 and flag(A)==0xa5,'cancel case expired early')
 set(B,'cancel_target',handle(A));pulse('C')
 assert(value(B,'done')==2,'B cancel handler')
 pulse('V');wait(function()return value(B,'done')==3 and idle()end,'past cancelled deadline')
 assert(trace(A,16)==0 and flag(A)==0xa5,'cancel must not notify/callback')
 guards(A);guards(B);report('cancel-after-focus',A)
 print('PASS B cancels A timer; no flag write or callback beyond original deadline')
 -- Private native service-stop path, invoked synchronously by B. Last case:
 -- no reliance on normal timer-driven UI waits after the service is stopped.
 toA();pulse('L');assert(value(A,'start_status')==0,'A start stop case')
 toB();assert(trace(A,16)==0 and flag(A)==0xa5,'stop case expired early')
 set(B,'cancel_target',handle(A))
 wait(function()return not held end,'released input')
 held=key('S');held:set_value(1);releaseAt=frame+6
 wait(function()return value(B,'done')==4 end,'B native service-stop return')
 assert(trace(A,16)==1 and trace(B,16)==1 and (trace(A,8)&255)==255 and (trace(B,8)&255)==255,'stop callback events')
 assert(flag(A)==255 and flag(B)==255,'stop notification flags')
 assert(trace(A,4)==ownerB and trace(B,4)==ownerB,'stop callback A5 context')
 assert(value(B,'wait_base_before')==ownerB and value(B,'wait_base_after')==ownerB,'stop caller A5 restoration')
 assert(value(B,'stopped_status')==0xfffffed3 and value(B,'stopped_handle')==0x1234,'start while stopped')
 assert((trace(A,12)&0x700)==0 and (trace(B,12)&0x700)==0,'stop callback not ordinary operation context')
 guards(A);guards(B);report('service-stop-A',A);report('service-stop-B',B)
 assert(base(A)==ownerA and base(B)==ownerB and value(A,'init_count')==1 and value(B,'init_count')==1,'focus reset storage')
 print('PASS native service stop notifies active A/B timers with FF in B caller context; stopped start fails without changing output handle')
 print('PASS timer focus complete');machine:exit()
end)
emu.register_frame_done(function()
 frame=frame+1
 assert(bootTap)
 if held and frame>=releaseAt then held:clear_value();held=nil end
 if bootChoice and not bootSeen[bootChoice] and not held then
  local name=bootChoice==0xf and 'Y' or 'Enter';held=key(name);held:set_value(1);releaseAt=frame+6;bootSeen[bootChoice]=true
 end
 if coroutine.status(main)=='dead'then return end
 local ok,err=coroutine.resume(main)
 if not ok then print(string.format('FAIL timer focus %s PC=%x counts=%d/%d flags=%x/%x',tostring(err),cpu.state.PC.value,base(A)~=0 and trace(A,16)or 0,base(B)~=0 and trace(B,16)or 0,base(A)~=0 and flag(A)or 0,base(B)~=0 and flag(B)or 0));machine:exit()end
end)
