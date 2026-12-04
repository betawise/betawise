-- Original firmware calls, long-lived guarded output cells, disposable RAM only.
local machine=manager.machine
local cpu=machine.devices[':maincpu'];local m=cpu.spaces.program
local neo,old=@NEO@,@OLD@
local first=old and 0x109a or (neo and 0x10d2 or 0x1042)
local payload=old and 0x69c0 or (neo and 0x1509c or 0x4558)
local delta=old and 0x58 or (neo and 0x90 or 0)
local code=neo and 0x70000 or 0x36000
local stack=neo and 0x7f000 or 0x3f000
local data=neo and 0x74000 or 0x38000
local floor=neo and 0x5c000 or 0x1c000
local frame=0
local offsets={0,4,12,20}
local cells={data+16,data+48,data+80,data+112}
local target=first+72
local function put32(a,v)m:write_u32(a,v)end
local function fill(a,n,v)for j=0,n-1 do m:write_u8(a+j,v or 0)end end
local function bytes(a,n)local t={};for j=0,n-1 do t[#t+1]=string.char(m:read_u8(a+j))end;return table.concat(t)end
local function wait(fn,label)
 local deadline=frame+60
 repeat if fn()then return end;assert(frame<deadline,'deadline '..label);coroutine.yield()until false
end
local function call(slot,args)
 m:write_u16(code,0x4eb9);put32(code+2,code+16);m:write_u16(code+6,0x60fe)
 m:write_u16(code+16,0xa000+slot*4)
 for j,v in ipairs(args or {})do put32(stack+(j-1)*4,v)end
 cpu.state.SR.value=0x2700;cpu.state.SP.value=stack;cpu.state.PC.value=code
 wait(function()local pc=cpu.state.PC.value;return pc==code+6 or pc==code+8 end,'native return')
 assert(cpu.state.SP.value==stack,'SP')
 return cpu.state.D0.value
end
local function guards()
 for _,c in ipairs(cells)do
  assert(bytes(c-8,8)==string.rep(string.char(0xa5),8),'leading guard')
  assert(bytes(c+4,8)==string.rep(string.char(0xa5),8),'trailing guard')
 end
end
local function verify(bound,frozen)
 guards()
 for j,c in ipairs(cells)do
  assert(m:read_u32(target+0x24+4*(j-1))==(bound and c or 0),'retained address')
  assert(m:read_u32(c)==(bound and m:read_u32(target+offsets[j]) or frozen),'output value')
 end
 local nextptr=payload
 for i=0,2 do
  local e=first+i*72;local ptr=m:read_u32(e);local cap=m:read_u32(e+12)
  assert(ptr==nextptr and ptr+cap<=floor,'allocation bounds/contiguity')
  assert(m:read_u32(e+4)<=m:read_u32(e+8) and m:read_u32(e+8)<=cap,'live/saved/capacity')
  assert(m:read_u32(e+20)<=m:read_u32(e+4),'position')
  for j=0,({256,1300,1600})[i+1]-1 do assert(m:read_u8(ptr+j)==((i+1)*53+j*17)&255,'retained payload')end
  nextptr=ptr+cap
 end
end
local main=coroutine.create(function()
 wait(function()return frame>=(neo and 150 or 540)end,'bootstrap')
 -- Clipboard first, two ordinary records; native allocator arena is contiguous.
 for i=0,2 do
  local e=first+i*72;fill(e,72)
  local ptr=payload+i*8192
  put32(e,ptr);put32(e+4,({200,1000,1600})[i+1]);put32(e+8,({256,1300,1600})[i+1])
  put32(e+12,i==2 and floor-ptr or 8192);put32(e+16,({0,800,2000})[i+1]);put32(e+20,123)
  m:write_u16(e+0x44,i==0 and 0xcb or i)
  for j=0,({256,1300,1600})[i+1]-1 do m:write_u8(ptr+j,((i+1)*53+j*17)&255)end
 end
 put32(0x3442+delta,target);put32(0x3446+delta,first+144);put32(0x344a+delta,first)
 put32(0x354e+delta,floor);put32(0x355c+delta,0)
 m:write_u16(0xe02+delta,0);put32(0xf42+delta,target);m:write_u8(0xf46+delta,2)
 m:write_u8(old and 0x3e4a or (neo and 0x3e82 or 0x3df2),0)
 m:write_u8(old and 0x3e4b or (neo and 0x3e83 or 0x3df3),0x80)
 for _,c in ipairs(cells)do fill(c-8,20,0xa5)end
 local ptr=m:read_u32(target)
 assert(call(113,{1,table.unpack(cells)})==ptr,'ROM D0 pointer return')
 verify(true);print('PASS bind stores all four addresses and initializes guarded outputs; D0=backing buffer')
 assert(call(113,{0xffff,0,0,0,0})==0,'lookup failure D0 NULL')
 verify(true);print('PASS failed lookup preserves live bindings and outputs; D0=NULL')
 assert(call(114,{1,0})==1,'open bound file');verify(true)
 assert(call(100,{1,321,0})==321,'seek');verify(true)
 assert(call(110,{600})==600,'length shrink');verify(true)
 assert(call(100,{1,999,0})==600,'seek clamp');verify(true)
 assert(call(114,{2,0})==2,'open second file');verify(true)
 assert(m:read_u32(target)~=ptr,'pointer did not relocate')
 assert(m:read_u32(target+12)==1536,'packed capacity')
 print('PASS retained variables follow native seek, shrink, clamp, relocation and capacity changes; payload/guards intact')
 call(115,{}) -- FileClose has no return-value contract.
 verify(true)
 assert(call(100,{1,111,0})==111,'seek after close');verify(true)
 print('PASS FileClose preserves bindings; subsequent explicit-ID seek still refreshes outputs')
 ptr=m:read_u32(target)
 assert(call(113,{1,0,0,0,0})==ptr,'unbind D0 pointer')
 -- Reuse released storage only after explicit unbinding has returned.
 for _,c in ipairs(cells)do put32(c,0x5a5a5a5a)end
 verify(false,0x5a5a5a5a)
 assert(call(114,{1,0})==1,'reopen first');verify(false,0x5a5a5a5a)
 local grown=m:read_u32(target+12);assert(grown>1536,'capacity did not grow')
 assert(call(100,{1,222,0})==222,'unbound seek');verify(false,0x5a5a5a5a)
 assert(call(110,{400})==400,'unbound shrink');verify(false,0x5a5a5a5a)
 assert(call(114,{2,0})==2,'unbound compact');verify(false,0x5a5a5a5a)
 assert(m:read_u32(target+12)==1536,'unbound capacity shrink')
 print('PASS explicit NULL unbind clears retained addresses; repeated native mutations leave reused cells/guards untouched')
 assert(call(113,{1,table.unpack(cells)})==m:read_u32(target),'rebind pointer')
 verify(true)
 assert(call(114,{1,0})==1,'rebound open');verify(true)
 assert(call(110,{0xfffffffe})==1300,'restore saved extent');verify(true)
 assert(call(113,{1,0,0,0,0})==m:read_u32(target),'final unbind')
 print('PASS rebind and saved-length restore refresh outputs; payload and invariants intact')
 print('PASS bind state complete');machine:exit()
end)
emu.register_frame_done(function()
 frame=frame+1
 if not neo then
  if frame==60 then machine.natkeyboard:post('y')end
  if frame==200 or frame==450 then machine.natkeyboard:post('\r')end
 end
 if coroutine.status(main)=='dead'then return end
 -- Bootstrap is bounded separately from each native call.
 if frame<(neo and 150 or 540)then return end
 local ok,err=coroutine.resume(main)
 if not ok then print('FAIL bind state '..tostring(err));machine:exit()end
end)
