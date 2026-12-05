-- Masked-interrupt, disposable original-ROM helper/ABI test; no screen oracle.
local machine=manager.machine
local cpu=machine.devices[':maincpu'];local m=cpu.spaces.program
local neo,old=@NEO@,@OLD@
local image=neo and 0x60000 or 0x20000
local context=neo and 0x6c000 or 0x32000
local code=neo and 0x70000 or 0x36000
local stack=neo and 0x7f000 or 0x3f000
local data=neo and 0x74000 or 0x38000
local desc=old and 0xdda or (neo and 0xe0a or 0xd82)
local frame,started,finished=0,false,false
local function bytes(a,n)local t={};for j=0,n-1 do t[#t+1]=string.char(m:read_u8(a+j))end;return table.concat(t)end
local function call(entry,msg)
 m:write_u16(code,0x4eb9);m:write_u32(code+2,entry);m:write_u16(code+6,0x60fe)
 m:write_u32(stack,msg);m:write_u32(stack+4,0);m:write_u32(stack+8,data)
 cpu.state.A5.value=context;cpu.state.SR.value=0x2700;cpu.state.SP.value=stack;cpu.state.PC.value=code
 local deadline=frame+120
 repeat coroutine.yield();assert(frame<deadline,'helper return deadline')until cpu.state.PC.value==code+6 or cpu.state.PC.value==code+8
 assert(cpu.state.SP.value==stack,'SP changed')
end
local main=coroutine.create(function()
 for i,b in ipairs(applet)do m:write_u8(image+i-1,b)end
 local entry=image+m:read_u32(image+0x84)
 for i=0,ram_usage-1 do m:write_u8(context+i,0xa5)end
 call(entry,0x18)
 local expected=neo and (old and 0x3ed6 or 0x3f10) or 0x3e7e
 local boundary=expected+896
 local guard
 for attempt=1,2 do
  call(entry,0x20)
  local p=m:read_u32(context+fields.probe_pointer)
  local n=m:read_u32(context+fields.probe_capacity)
  assert(p==expected and n==896,string.format('wrong storage pointer/capacity %x/%d',p,n))
  do
   assert(m:read_u8(old and 0x3e7e or (neo and 0x3eb8 or 0x3e26))==0,'dialog not left empty')
   guard=bytes(boundary,16)
   for i=0,n-1 do m:write_u8(p+i,(i*17+attempt)&255)end
   assert(bytes(boundary,16)==guard,'storage crossed table boundary')
  end
 end
 print('PASS dialog borrowing helper: pointer, capacity, empty count, reacquisition, boundary and SP')
 finished=true;machine:exit()
end)
emu.register_frame_done(function()
 if finished then return end
 frame=frame+1
 local ok,err=pcall(function()
  assert(frame<1800,'boot deadline')
  if not started then
   local p=m:read_u32(0x28)
   if p>=0x400000 and p<0x800000 and (not neo or old or cpu.state.PC.value==0x426758 or (cpu.state.PC.value>=0x423000 and cpu.state.PC.value<0x424000)) then started=true end
  end
  if started then local success,message=coroutine.resume(main);assert(success,message)end
 end)
 if not ok then print('FAIL dialog borrowing helper '..tostring(err));finished=true;machine:exit()end
end)
