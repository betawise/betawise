local machine=manager.machine
local cpu=machine.devices[':maincpu'];local m=cpu.spaces.program
local neo=@NEO@
local code=neo and 0x70000 or 0x36000
local data=neo and 0x74000 or 0x38000
local stack=neo and 0x7f000 or 0x3f000
local frame=0
local preserved={'D2','D3','D4','D5','D6','D7','A2','A3','A4','A5','A6'}
local function fill(a,n,v)for j=0,n-1 do m:write_u8(a+j,v or 0)end end
local function wait(fn,label)
 local deadline=frame+120
 repeat if fn()then return end;assert(frame<deadline,'deadline '..label);coroutine.yield()until false
end
local function call(address,args,buffer,sr,rom)
 local before={}
 fill(stack+32,16,0xa5)
 for i,r in ipairs(preserved)do before[r]=r=='A5' and symbols._GLOBAL_OFFSET_TABLE_ or 0x12340000+i*0x100;cpu.state[r].value=before[r]end
 m:write_u16(code,0x60fe);m:write_u32(stack,code)
 for j,v in ipairs(args or {})do m:write_u32(stack+j*4,v)end
 cpu.state.A0.value=(not rom and buffer) or 0x77777770
 cpu.state.A1.value=(rom and buffer) or 0x77777770
 cpu.state.SR.value=sr or 0x2700;cpu.state.SP.value=stack;cpu.state.PC.value=address
 wait(function()local pc=cpu.state.PC.value;return pc==code or pc==code+2 end,'call return')
 assert(cpu.state.SP.value==stack+4,'callee stack cleanup')
 for j=0,15 do assert(m:read_u8(stack+32+j)==0xa5,'caller stack guard')end
 for _,r in ipairs(preserved)do assert(cpu.state[r].value==before[r],r..' not preserved')end
 return cpu.state.D0.value,cpu.state.D1.value,cpu.state.A0.value
end
local main=coroutine.create(function()
 for i,b in ipairs(blob)do m:write_u8(imagebase+i-1,b)end
 fill(data,0x500,0xa5)
 for i,b in ipairs({49,50,55,102,0})do m:write_u8(data+0x300+i-1,b)end
 m:write_u32(symbols.owner_cookie,0xcafebabe)
 local a,b,c=call(symbols.compiler_s4);assert(a==0x11223344,'S4 D0')
 a,b=call(symbols.compiler_s8);assert(a==0x11223344 and b==0x55667788,'S8 D0:D1')
 fill(data+0x17e,12,0xa5)
 a,b,c=call(symbols.compiler_s6,{},data+0x180)
 assert(m:read_u8(data+0x180)==0x12 and m:read_u32(data+0x182)==0x3456789a,'compiler S6 A0 storage')
 assert(a==data+0x180,'compiler S6 D0 buffer result')
 assert(m:read_u16(data+0x17e)==0xa5a5 and m:read_u32(data+0x186)==0xa5a5a5a5,'compiler S6 guards')
 call(symbols.compiler_scalar_pointer)
 for i,v in ipairs({data+0x300,0xab,0xcdef,0x11223344,0x55667788,data})do assert(m:read_u32(data+0x100+(i-1)*4)==v,'compiled argument slots')end
 assert(m:read_u32(data)==127 and m:read_u32(data+4)==4 and m:read_u32(data+8)==0,'ROM scalar results')
 assert(m:read_u32(data+12)==data+0x303,'raw integer D0 pointer')
 assert(m:read_u32(data+16)==data+0x303 and m:read_u32(data+20)==0,'production pointer bridge')
 assert(m:read_u32(data+24)==data+0x303,'direct ELF pointer must consume D0')
 print('PASS scalar/pointer: promoted byte/word, 64-bit high/low words, pointer arguments; native scalar and direct D0 pointer results; saved registers/SP')
 print('PASS compiler aggregate: S4 D0, S8 D0:D1, S6 hidden A0 and original-buffer D0; guarded storage')
 -- Only Neo 3.21 has these six-byte aggregate services.
 if neo and not @OLD@ then
  fill(data+0x400,0x30)
  call(symbols.compiled_aggregate)
  assert(m:read_u32(data+32)==12 and m:read_u32(data+36)==0,'raw aggregate compiled caller')
  assert(m:read_u32(data+40)==12 and m:read_u32(data+44)==0,'production aggregate wrapper')
  fill(data+0x17e,12,0xa5)
  a,b,c=call(symbols._OS3K_MarkupGetText,{data+0x400,data+0x300,10,data+0x380},data+0x180,nil,true)
  assert(m:read_u8(data+0x180)==12 and m:read_u32(data+0x182)==0,'ROM hidden A1')
  assert(c==data+0x184,'ROM aggregate A0=buffer+4')
  assert(m:read_u16(data+0x17e)==0xa5a5 and m:read_u32(data+0x186)==0xa5a5a5a5,'ROM aggregate guards')
  fill(data+0x17e,12,0xa5)
  a,b,c=call(symbols.MarkupGetText,{data+0x400,data+0x300,10,data+0x380},data+0x180)
  assert(a==data+0x180,'production aggregate D0 result buffer')
  assert(m:read_u8(data+0x180)==12 and m:read_u8(data+0x181)==0 and m:read_u32(data+0x182)==0,'production aggregate fields/padding')
  assert(m:read_u16(data+0x17e)==0xa5a5 and m:read_u32(data+0x186)==0xa5a5a5a5,'production aggregate guards')
  print('PASS Neo 3.21 aggregate: transparent ELF A0 to ROM A1 adaptation; compiled public calls, raw ROM convention and saved registers/SP')
 else print('PASS ROM aggregate availability: newer slots excluded on this ROM') end
 for _,owned in ipairs({false,true})do
  fill(data+0x200,4,0xa5);fill(data+64,48)
  call(owned and symbols.start_owned or symbols.start_plain,{},nil,0x2000)
  assert(m:read_u32(data+96)==0,'TimerStart status')
  assert(m:read_u8(data+0x200)==0xa5,'callback fired before foreign-A5 staging')
  local before={}
  for i,r in ipairs({'D0','D1','D2','D3','D4','D5','D6','D7','A0','A1','A2','A3','A4','A5','A6'})do
   before[r]=r=='A5' and 0x13572468 or 0x34560000+i*0x100;cpu.state[r].value=before[r]
  end
  cpu.state.SR.value=0x2000
  wait(function()return m:read_u32(data+(owned and 88 or 72))==(owned and 0xcafebabe or 0x70617373)end,'timer callback')
  -- Wait until the interrupt has returned to the interrupted spin loop.
  wait(function()local pc=cpu.state.PC.value;return pc==code or pc==code+2 end,'interrupt return')
  assert(m:read_u8(data+0x200)==1,'timer notification')
  assert(cpu.state.SP.value==stack+4,'interrupt SP')
  for r,v in pairs(before)do assert(cpu.state[r].value==v,'interrupt register '..r)end
  if owned then
   assert(m:read_u32(data+104)==0x13572468,'trampoline inherited A5')
   assert((m:read_u32(data+108)&255)==1,'callback stack event')
   assert(m:read_u32(data+80)==symbols._GLOBAL_OFFSET_TABLE_ and m:read_u32(data+84)==1,'callback owner base/event')
  else assert(m:read_u32(data+64)==0x13572468 and m:read_u32(data+68)==1,'plain callback inherited A5/event') end
  print('PASS timer callback '..(owned and 'owner-A5 trampoline/global read' or 'plain compiled foreign-A5/event')..'; interrupted registers/A5/SP restored')
 end
 print('PASS ABI boundaries complete');machine:exit()
end)
emu.register_frame_done(function()
 frame=frame+1
 if not neo then
  if frame==60 then machine.natkeyboard:post('y')end
  if frame==200 or frame==450 then machine.natkeyboard:post('\r')end
 end
 if coroutine.status(main)=='dead' or frame<(neo and 150 or 540)then return end
 local ok,err=coroutine.resume(main)
 if not ok then print(string.format('FAIL ABI boundaries %s PC=%x SR=%x flag=%x handle=%x plain=%x/%x/%x',tostring(err),cpu.state.PC.value,cpu.state.SR.value,m:read_u8(data+0x200),m:read_u16(data+0x202),m:read_u32(data+64),m:read_u32(data+68),m:read_u32(data+72)));machine:exit()end
end)
