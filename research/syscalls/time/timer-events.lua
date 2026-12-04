-- Controlled A5/event baseline, not an actual foreground-switch test.
local machine=manager.machine;local cpu=machine.devices[':maincpu'];local m=cpu.spaces.program
local neo=@NEO@
local code,data,stack=neo and 0x70000 or 0x36000,neo and 0x74000 or 0x38000,neo and 0x7f000 or 0x3f000
local callback,flag,handle,log=data+0x400,data+0x100,data+0x104,data+0x200
local owner,foreign=0x13572468,0x24681356
local frame=0
local function wait(fn,label)
 local limit=frame+180
 repeat if fn()then return end;assert(frame<limit,'deadline '..label);coroutine.yield()until false
end
local function fill(a,n,v)for i=0,n-1 do m:write_u8(a+i,v or 0)end end
local function call(slot,args,context,address)
 local saved={}
 for i,r in ipairs({'D2','D3','D4','D5','D6','D7','A2','A3','A4','A6'})do saved[r]=0x34560000+i*256;cpu.state[r].value=saved[r]end
 cpu.state.A5.value=context or foreign
 m:write_u16(code,0x4eb9);m:write_u32(code+2,address or code+16);m:write_u16(code+6,0x60fe);m:write_u16(code+16,0xa000+4*slot)
 for i,v in ipairs(args or {})do m:write_u32(stack+(i-1)*4,v)end
 cpu.state.SP.value=stack;cpu.state.PC.value=code;cpu.state.SR.value=0x2000
 wait(function()local pc=cpu.state.PC.value;return pc==code+6 or pc==code+8 end,'call return')
 assert(cpu.state.SP.value==stack,'call SP')
 assert(cpu.state.A5.value==(context or foreign),'call A5')
 for r,v in pairs(saved)do assert(cpu.state[r].value==v,'callee preserved '..r)end
 return cpu.state.D0.value
end
local function setup()
 fill(flag-4,16,0xa5);fill(log-4,28,0xa5)
 for i=0,3 do m:write_u32(log+i*4,0)end
 local words={0x2f00,0x23cd,(log>>16)&65535,log&65535,
  0x202f,8,0x23c0,((log+4)>>16)&65535,(log+4)&65535,
  0x40c0,0x23c0,((log+8)>>16)&65535,(log+8)&65535,
  0x52b9,((log+12)>>16)&65535,(log+12)&65535,0x201f,0x4e75}
 for i,v in ipairs(words)do m:write_u16(callback+2*(i-1),v)end
end
local function guards()
 assert(m:read_u32(flag-4)==0xa5a5a5a5 and m:read_u16(flag+2)==0xa5a5 and m:read_u16(handle+2)==0xa5a5,'flag/handle guards')
 assert(m:read_u32(log-4)==0xa5a5a5a5 and m:read_u32(log+16)==0xa5a5a5a5,'trace guards')
end
local function notification(event,context,interrupt)
 assert(m:read_u8(flag)==event and (m:read_u32(log+4)&255)==event and m:read_u32(log+12)==1,'notification/count')
 assert(m:read_u32(log)==context,'callback A5')
 assert(((m:read_u32(log+8)&0x700)~=0)==interrupt,'callback execution context')
 guards()
end
local main=coroutine.create(function()
 setup();assert(call(58,{100,flag,callback,handle},owner)==0,'start')
 cpu.state.A5.value=foreign
 wait(function()return m:read_u32(log+12)==1 end,'expiry')
 wait(function()local pc=cpu.state.PC.value;return pc==code+6 or pc==code+8 end,'interrupt return')
 assert(cpu.state.A5.value==foreign and cpu.state.SP.value==stack,'interrupted A5/SP')
 notification(1,foreign,true)
 print('PASS controlled expiry: flag/event=01, one interrupt callback inherits foreign A5')
 setup();assert(call(58,{100,flag,callback,handle},owner)==0,'cancel start')
 local id=m:read_u16(handle);call(59,{id},foreign)
 local start=call(57,{})
 repeat call(57,{})until ((cpu.state.D0.value-start)&0xffffffff)>=200
 assert(m:read_u8(flag)==0xa5 and m:read_u32(log+12)==0,'cancel notified')
 guards();print('PASS controlled cross-context cancel: unchanged flag, no callback beyond deadline')
 setup();assert(call(58,{1000,flag,callback,handle},owner)==0,'stop start')
 call(0,{},foreign,service_stop);notification(255,foreign,false)
 m:write_u16(handle,0x1234)
 assert(call(58,{1000,0,0,handle},foreign)==0xfffffed3 and m:read_u16(handle)==0x1234,'stopped start output/status')
 call(59,{id},foreign)
 assert(m:read_u32(log+12)==1 and m:read_u8(flag)==255,'stopped cancel changed notification')
 guards();print('PASS private native service-stop: flag/event=FF, synchronous foreign-A5 callback; stopped start/cancel contracts')
 print('PASS controlled timer events complete');machine:exit()
end)
emu.register_frame_done(function()
 frame=frame+1
 if not neo then
  if frame==60 then machine.natkeyboard:post('y')end
  if frame==200 or frame==450 then machine.natkeyboard:post('\r')end
 end
 if coroutine.status(main)=='dead' or frame<(neo and 150 or 540)then return end
 local ok,err=coroutine.resume(main)
 if not ok then print('FAIL controlled timer events '..tostring(err));machine:exit()end
end)
