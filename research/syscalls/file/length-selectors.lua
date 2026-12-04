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
local profiles={
 {live=0,saved=0,reserved=0,cap=512},
 {live=6,saved=20,reserved=0,cap=512},
 {live=6,saved=46,reserved=512,cap=512},
 {live=6,saved=100,reserved=512,cap=512},
 {live=512,saved=512,reserved=512,cap=512},
 {live=600,saved=1300,reserved=2000,cap=4096},
 {live=1000,saved=1000,reserved=512,cap=1536},
 {live=600,saved=1536,reserved=1536,cap=1536},
 {live=600,saved=1300,reserved=800,cap=4096},
 {live=512,saved=513,reserved=0,cap=1024},
}
local states
local function cells(i,j)return data+0x200+i*0x80+j*16 end
local function pattern(i,j)return (i*53+j*17)&255 end
local function seed(p)
 states={
  {live=200,saved=256,reserved=0,cap=512,pos=123},
  {live=p.live,saved=p.saved,reserved=p.reserved,cap=p.cap,pos=p.live},
  {live=200,saved=300,reserved=512,cap=floor-payload-512-p.cap,pos=123},
 }
 local ptr=payload
 for i,v in ipairs(states)do
  local e=first+(i-1)*72;fill(e,72)
  v.ptr=ptr;put32(e,ptr);put32(e+4,v.live);put32(e+8,v.saved);put32(e+12,v.cap)
  put32(e+16,v.reserved);put32(e+20,v.pos);put32(e+0x20,i==2 and 2 or 4)
  m:write_u16(e+0x44,i==1 and 0xcb or i-1)
  -- Capture every target allocation byte, including slack, before selector calls.
  local n=i==2 and v.cap or math.max(v.live,v.saved,v.reserved)
  for j=0,n-1 do m:write_u8(ptr+j,pattern(i,j))end
  v.original=bytes(ptr,n)
  for j=0,3 do
   local c=cells(i,j);fill(c-4,12,0xa5);put32(e+0x24+4*j,c)
   put32(c,m:read_u32(e+offsets[j+1]))
  end
  ptr=ptr+v.cap
 end
 put32(0x3442+delta,target);put32(0x3446+delta,first+144);put32(0x344a+delta,first)
 put32(0x354e+delta,floor);put32(0x355c+delta,0)
 m:write_u16(0xe02+delta,0);put32(0xf42+delta,target);m:write_u8(0xf46+delta,2)
 m:write_u8(0xf47+delta,0xff);m:write_u16(0xf48+delta,2)
 m:write_u8(old and 0x3e4a or (neo and 0x3e82 or 0x3df2),0)
 m:write_u8(old and 0x3e4b or (neo and 0x3e83 or 0x3df3),0x80)
end
local function verify(compacted,whole)
 local ptr=payload
 for i,v in ipairs(states)do
  local e=first+(i-1)*72
  assert(m:read_u32(e)==ptr,'pointer/contiguity')
  assert(m:read_u32(e+4)==v.live and m:read_u32(e+8)==v.saved,'live/saved')
  assert(m:read_u32(e+16)==v.reserved and m:read_u32(e+20)==v.pos,'reserve/position')
  local cap=m:read_u32(e+12)
  if compacted==true then assert(cap==math.max(512,((math.max(v.saved,v.reserved)+511)//512)*512),string.format('packed capacity record=%d live=%d saved=%d reserve=%d got=%d expected=%d',i,v.live,v.saved,v.reserved,cap,math.max(512,((math.max(v.saved,v.reserved)+511)//512)*512)))
  elseif compacted==false then assert(cap==v.cap,'unexpected capacity change') end
  assert(v.live<=v.saved and v.saved<=cap and v.reserved<=cap and v.pos<=v.live,'invariants')
  local n=whole and #v.original or math.max(v.live,v.saved,v.reserved)
  assert(bytes(ptr,n)==v.original:sub(1,n),'retained payload')
  for j,off in ipairs(offsets)do
   local c=cells(i,j-1)
   assert(m:read_u32(e+0x24+4*(j-1))==c,'binding address')
   assert(m:read_u32(c)==m:read_u32(e+off),'mirror')
   assert(bytes(c-4,4)==string.rep(string.char(0xa5),4) and bytes(c+4,4)==string.rep(string.char(0xa5),4),'mirror guards')
  end
  assert(ptr+cap<=floor,'arena bounds');ptr=ptr+cap
 end
 return ptr
end
local main=coroutine.create(function()
 local count=0
 for pi,p in ipairs(profiles)do
  for _,op in ipairs({-2,-3,-4,-5,-6,0,p.live+1,p.cap+1,-1,-7})do
   seed(p);verify(false,true)
   local v=states[2]
   local want
   if op==-4 then want=0
   else
    want=op
    if op==-2 then want=v.saved
    elseif op==-3 then v.saved=v.live;want=v.live
    elseif op==-5 then v.reserved=math.max(v.live,512);want=v.live
    elseif op==-6 then want=math.min(v.saved,v.live+40) end
    if want<0 or want>v.cap then want=v.cap end
    v.live=want;v.saved=math.max(v.saved,want);v.pos=math.min(v.pos,want)
   end
   local got=call(110,{op&0xffffffff})
   assert(got==want,string.format('profile=%d selector=%d result=%x expected=%x',pi,op,got,want))
   verify(false,true)
   assert(call(109,{0xfc})==v.saved,'saved query')
   assert(call(110,{0xfffffffe})==v.saved,'subsequent restore')
   v.live=v.saved;verify(false,true)
   count=count+1
  end
  -- Enough free space: temporary create/delete compacts without snapshotting.
  seed(p);verify(false,true)
  call(115,{})
  assert(call(107,{})>512,'create preflight')
  for j,c in ipairs({84,69,77,80,0})do m:write_u8(data+0x100+j-1,c)end
  local id=call(122,{0,data+0x100,0,512})
  assert(id>0 and id<0x8000,'temporary create')
  call(115,{})
  assert(call(123,{id})==0,'temporary delete')
  local packed=verify(true,false)
  local preserveCap=m:read_u32(target+12)
  assert(call(107,{})==floor-packed,'public free space after preserving compaction')
  assert(call(114,{1,0})==1,'open for preserved restore')
  assert(call(110,{0xfffffffe})==p.saved,'preserving restore extent')
  states[2].live=p.saved;verify(nil,false)
  assert(bytes(m:read_u32(target),p.saved)==states[2].original:sub(1,p.saved),'preserving restore bytes')
  print(string.format('PASS profile=%d preserving compaction saved=%d retained=%d cap=%d',pi,p.saved,math.max(p.saved,p.reserved),preserveCap))
  -- Independent initial fixture: uncached -4 snapshots every record, clipboard included.
  seed(p);call(115,{})
  assert(call(110,{0xfffffffc})==0,'uncached snapshot')
  for _,v in ipairs(states)do v.saved=v.live end
  packed=verify(true,false)
  local snapshotCap=m:read_u32(target+12)
  assert(call(107,{})==floor-packed,'public free space after snapshot')
  assert(call(114,{1,0})==1,'open snapshot restore')
  assert(call(110,{0xfffffffe})==p.live,'snapshot restore extent');verify(nil,false)
  assert(bytes(m:read_u32(target),p.live)==states[2].original:sub(1,p.live),'snapshot restore bytes')
  print(string.format('PASS profile=%d snapshot saved=live=%d reserve=%d cap=%d clipboard saved=200; mirrors/payload/guards',pi,p.live,p.reserved,snapshotCap))
 end
 -- Saved length is an extent, not a backup copy of bytes.
 seed(profiles[9])
 local v=states[2]
 assert(call(110,{100})==100,'edit test shrink');v.live=100;v.pos=100;verify(false,true)
 assert(call(100,{1,0,0})==0,'edit test seek');v.pos=0;verify(false,true)
 m:write_u8(data+0x100,88);m:write_u8(data+0x101,89)
 assert(call(102,{1,data+0x100,2,3})==2,'edit test overwrite')
 v.pos=2;v.original='XY'..v.original:sub(3);verify(false,true)
 assert(call(110,{0xfffffffe})==1300,'edit test restore');v.live=1300;verify(false,true)
 print('PASS restore re-exposes saved extent but preserves intervening XY overwrite; no content rollback')
 print('PASS length selectors complete '..count..' selector cases with restore; '..(2*#profiles)..' independent compactions')
 machine:exit()
end)
emu.register_frame_done(function()
 frame=frame+1
 if not neo then
  if frame==60 then machine.natkeyboard:post('y')end
  if frame==200 or frame==450 then machine.natkeyboard:post('\r')end
 end
 if coroutine.status(main)=='dead' or frame<(neo and 150 or 540)then return end
 local ok,err=coroutine.resume(main)
 if not ok then print('FAIL length selectors '..tostring(err));machine:exit()end
end)
