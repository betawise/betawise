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
 repeat if fn()then return end;assert(frame<deadline,string.format('deadline %s PC=%x',label,cpu.state.PC.value));coroutine.yield()until false
end
local function call(slot,args,context,address)
 m:write_u16(code,0x4eb9);put32(code+2,address or code+16);m:write_u16(code+6,0x60fe)
 m:write_u16(code+16,0xa000+slot*4)
 for j,v in ipairs(args or {})do put32(stack+(j-1)*4,v)end
 cpu.state.A5.value=context or 0x12345678;cpu.state.SR.value=0x2700;cpu.state.SP.value=stack;cpu.state.PC.value=code
 wait(function()local pc=cpu.state.PC.value;return pc==code+6 or pc==code+8 end,'native return')
 assert(cpu.state.SP.value==stack,'SP')
 return cpu.state.D0.value
end
local image=neo and 0x60000 or 0x20000
local contexts={code-0x4000,code-0x2000}
local desc=old and 0xdda or (neo and 0xe0a or 0xd82)
local bases=0x34ce+delta
local entry
local function field(i,name)return contexts[i]+fields[name]end
local function message(i,msg,param)
 fill(data+0x600,12,0xa5)
 assert((call(145,{i,msg,param or 0,data+0x604})&255)==1,'message transport')
 assert(m:read_u32(data+0x604)==0 and m:read_u32(data+0x600)==0xa5a5a5a5 and m:read_u32(data+0x608)==0xa5a5a5a5,'reply/guards')
 assert(cpu.state.A5.value==0x12345678,'caller A5 restored')
end
local main=coroutine.create(function()
 -- Seed a valid clipboard + two-file arena, outside all test code and A5 blocks.
 for i=0,2 do
  local e=first+i*72;fill(e,72)
  local ptr=payload+i*8192
  put32(e,ptr);put32(e+4,200);put32(e+8,256)
  put32(e+12,i==2 and floor-ptr or 8192);put32(e+16,512);put32(e+20,i==0 and 0 or 123)
  m:write_u16(e+0x44,i==0 and 0xcb or i)
  for j=0,255 do m:write_u8(ptr+j,(i*53+j*17)&255)end
  for j,off in ipairs(offsets)do put32(e+0x24+(j-1)*4,data+0x800+i*32+(j-1)*4);put32(data+0x800+i*32+(j-1)*4,m:read_u32(e+off))end
 end
 put32(0x3442+delta,target);put32(0x3446+delta,first+144);put32(0x344a+delta,first)
 put32(0x354e+delta,floor);put32(0x355c+delta,0)
 m:write_u16(0xe02+delta,0);put32(0xf42+delta,target);m:write_u8(0xf46+delta,2)
 m:write_u8(old and 0x3e4b or (neo and 0x3e83 or 0x3df3),0x80)
 local original=call(136,{})
 assert(original==payload,'clipboard borrowed pointer')
 assert(call(138,{9000})==9000,'clipboard resize')
 local shared=call(136,{},contexts[2])
 assert(shared==m:read_u32(first),'global clipboard pointer across contexts')
 assert(call(137,{})>=9000,'clipboard capacity')
 for j=0,255 do assert(m:read_u8(shared+j)==(j*17)&255,'clipboard prefix')end
 assert(m:read_u32(target)~=payload+8192,'neighbor did not relocate')
 for i=1,2 do local ptr=m:read_u32(first+i*72)
  for j=0,255 do assert(m:read_u8(ptr+j)==((i*53+j*17)&255),'neighbor retained payload')end
 end
 for i=0,2 do for j,off in ipairs(offsets)do
  local want=m:read_u32(first+i*72+off)
  if i==0 and off==4 then want=200 end -- Resize sets live after allocator mirror refresh.
  assert(m:read_u32(data+0x800+i*32+(j-1)*4)==want,'relocated mirror / clipboard stale length')
 end end
 assert(call(138,{32})==32 and m:read_u32(first+4)==32 and m:read_u32(first+8)==32,'clipboard shrink saved/live')
 assert(m:read_u32(data+0x804)==200,'shrink clipboard length mirror observation')
 call(113,{0xcb,data+0x800,data+0x804,data+0x808,data+0x80c})
 assert(m:read_u32(data+0x804)==32,'explicit clipboard rebind refresh')
 call(133,{})
 assert(m:read_u32(first+4)==0 and m:read_u32(first+8)==0 and m:read_u32(first+20)==0,'clipboard reset')
 print('PASS public clipboard resize/shrink/clear; shared across A5 contexts; neighbor relocation mirrors refresh; clipboard length mirror lags resize until rebind')
 -- One current SDK image, two independent declared-RAM contexts.
 for i,b in ipairs(applet)do m:write_u8(image+i-1,b)end
 entry=image+m:read_u32(image+0x84)
 for i,base in ipairs(contexts)do
  fill(base,ram_usage,0xa5)
  put32(desc+4*i,image);put32(bases+4*i,base)
  call(0,{0x18,0,data+0x604},base,entry)
  assert(m:read_u32(field(i,'marker'))==0x11223344 and m:read_u32(field(i,'init_count'))==1,'SDK plain INIT')
  for j=0,31 do assert(m:read_u8(field(i,'owned')+j)==0,'SDK BSS clear')end
 end
 message(1,0x19);message(1,0x20,0xaaaaaaaa)
 message(1,0x1a);message(2,0x19);message(2,0x20,0xbbbbbbbb)
 message(2,0x1a);message(1,0x19)
 assert(m:read_u32(field(1,'marker'))==0xaaaaaaaa and m:read_u32(field(2,'marker'))==0xbbbbbbbb,'A5 ownership/focus preservation')
 for i=0,31 do assert(m:read_u8(field(1,'owned')+i)==0xaa and m:read_u8(field(2,'owned')+i)==0xbb,'independent owned bytes')end
 assert(m:read_u32(field(1,'focus_count'))==2 and m:read_u32(field(2,'focus_count'))==1,'focus counts')
 local scratch1,scratch2=m:read_u32(field(1,'scratch_address')),m:read_u32(field(2,'scratch_address'))
 if neo and not old then
  assert(scratch1==0x5dbe and scratch2==scratch1 and m:read_u32(field(1,'scratch_size'))==8192,'shared scratch queries')
  for j=0,15 do assert(m:read_u8(scratch1+j)==0xbb,'second applet did not overwrite shared scratch')end
  print('PASS Neo 3.21 scratch is borrowed/shared: B overwrites A while private A5 survives focus messages')
 else assert(scratch1==0 and scratch2==0,'unsupported scratch query');print('PASS older ROM scratch selectors unavailable')end
 message(1,0x18)
 assert(m:read_u32(field(1,'marker'))==0xaaaaaaaa and m:read_u32(field(1,'init_count'))==2,'synthetic INIT must not rerun crt0')
 call(0,{0x18,0,data+0x604},contexts[1],entry)
 assert(m:read_u32(field(1,'marker'))==0x11223344 and m:read_u32(field(1,'init_count'))==1,'plain INIT resets SDK data/BSS')
 for j=0,31 do assert(m:read_u8(field(1,'owned')+j)==0,'reset owned bytes')end
 assert(m:read_u32(field(2,'marker'))==0xbbbbbbbb,'reset crossed A5 owner')
 print('PASS current SDK focus-message lifetime, synthetic/plain INIT distinction, owner-local data/BSS reset')
 -- Timer slots are shared, not blocks of caller-owned RAM. Keep IRQs masked
 -- while testing pool accounting; callback expiry is a separate ABI test.
 local handles={}
 for i=0,4 do
  fill(data+0x100+i*8,8,0xa5)
  assert(call(58,{10000,data+0x100+i*8,0,data+0x104+i*8},contexts[1])==0,'timer allocation')
  handles[#handles+1]=m:read_u16(data+0x104+i*8)
 end
 assert(call(58,{10000,0,0,data+0x140},contexts[2])==0xfffffed3 and m:read_u16(data+0x140)==0xffff,'shared timer exhaustion')
 message(1,0x1a);message(2,0x19)
 assert(call(58,{10000,0,0,data+0x140},contexts[2])==0xfffffed3,'focus message unexpectedly released timer slots')
 call(59,{handles[1]},contexts[2])
 assert(call(58,{10000,0,0,data+0x140},contexts[2])==0,'cross-context cancel/reuse')
 call(59,{m:read_u16(data+0x140)})
 for i=2,#handles do call(59,{handles[i]})end
 for i=0,4 do assert(m:read_u8(data+0x100+i*8)==0xa5 and m:read_u16(data+0x106+i*8)==0xa5a5,'cancel flag/guards')end
 print('PASS five shared timer slots, exhaustion, cross-context cancellation/reuse; delivered focus messages do not auto-release')
 if neo and not old then
  local objects={}
  for i=1,20 do
   local p=call(263,{7},contexts[(i%2)+1]);assert(p~=0,'dialog pool allocation')
   for _,q in ipairs(objects)do assert(p~=q,'duplicate dialog object')end
   objects[#objects+1]=p
  end
  assert(call(263,{7})==0,'dialog pool exhaustion')
  call(262,{objects[1]},contexts[2])
  assert(call(263,{7},contexts[1])==objects[1],'dialog freed slot reuse')
  for _,p in ipairs(objects)do call(262,{p})end
  print('PASS twenty shared typed dialog objects, exhaustion, cross-context destroy/reuse; no arbitrary-byte ownership')
 end
 print('PASS modern lifetime complete');machine:exit()
end)
emu.register_frame_done(function()
 frame=frame+1
 if not neo then
  if frame==60 then machine.natkeyboard:post('y')end
  if frame==200 or frame==450 then machine.natkeyboard:post('\r')end
 end
 if coroutine.status(main)=='dead' or frame<(neo and 150 or 540)then return end
 local ok,err=coroutine.resume(main)
 if not ok then print('FAIL modern lifetime '..tostring(err)..string.format(' SP=%x A5=%x entry=%x marker=%x init=%x',cpu.state.SP.value,cpu.state.A5.value,entry or 0,m:read_u32(contexts[1]+fields.marker),m:read_u32(contexts[1]+fields.init_count)));machine:exit()end
end)
