local cpu=manager.machine.devices[":maincpu"]
local m=cpu.spaces.program
local frame,phase,deadline=0,0,0
local selected=0
local guard_before,guard_after
local saved_errno
local guard={}
local function fail(message)
 print('FAIL errno '..model..': '..message)
 manager.machine:exit()
 phase=-1
end
local function load(path,address)
 local f=assert(io.open(path,'rb'));local s=f:read('*a');f:close()
 for i=1,#s do m:write_u8(address+i-1,s:byte(i)) end
end
local function start()
 selected=selected+1
 local probe=probes[selected]
 if not probe then
  assert(m:read_u32(cell)==saved_errno,'errno was not restored')
  print('PASS errno '..model..' both compilers; original errno restored')
  manager.machine:exit();phase=-1;return
 end
 load(probe.path,image)
 for i=0,31 do m:write_u8(report+i,0)end
 m:write_u32(report-4,0x13579bdf);m:write_u32(report+32,0x2468ace0)
 m:write_u16(park,0x60fe);m:write_u32(stack,park)
 -- A5 is the image's GOT/base. The other nonvolatile registers are canaries.
 for i=2,7 do local k='D'..i;guard[k]=0x12340000+i;cpu.state[k].value=guard[k]end
 for i=2,6 do local k='A'..i;guard[k]=i==5 and probe.a5 or 0x56780000+i;cpu.state[k].value=guard[k]end
 cpu.state.SR.value=0x2700;cpu.state.SP.value=stack;cpu.state.PC.value=probe.entry
 deadline=frame+120;phase=2
end
emu.register_frame_done(function()
 if phase<0 then return end
 frame=frame+1
 if phase==0 then
  -- Ordered readiness predicate: the live line-A vector has the qualified
  -- dispatcher, whose table and getter must match the original ROM.
  local h=m:read_u32(0x28)
  if h==handler and m:read_u16(h+12)==0x41f9 and m:read_u32(h+14)==table and
     m:read_u32(table+203*4)==getter then
   assert(m:read_u16(getter)==0x2039 and m:read_u32(getter+2)==cell and m:read_u16(getter+6)==0x4e75)
   saved_errno=m:read_u32(cell)
   -- Guard adjacent bytes independently of the C readback assertions.
   guard_before=m:read_u16(cell-2);guard_after=m:read_u16(cell+4)
   phase=1;start()
  elseif frame>1500 then fail('firmware readiness timeout')end
 elseif phase==2 then
  local pc=cpu.state.PC.value
  if pc==park or pc==park+2 then
   local name=probes[selected].name
   assert(m:read_u32(report)==0,name..' C status '..m:read_u32(report))
   assert(m:read_u32(report+4)==cell,name..' wrong pointer')
   assert(m:read_u32(report+12)==6,name..' incomplete assignment checks')
   assert(m:read_u32(report+16)==78,name..' compound assignment failed')
   assert(m:read_u32(cell)==saved_errno,name..' firmware errno not restored')
   assert(m:read_u16(cell-2)==guard_before and m:read_u16(cell+4)==guard_after,name..' adjacent RAM changed')
   assert(m:read_u32(report-4)==0x13579bdf and m:read_u32(report+32)==0x2468ace0,name..' report overrun')
   assert(cpu.state.SP.value==stack+4,name..' stack unbalanced')
   for k,v in pairs(guard) do assert(cpu.state[k].value==v,name..' clobbered '..k)end
   print('PASS errno '..model..' '..name..': lvalue, address, alias, 6 values, compound assignment, ABI and RAM guards')
   start()
  elseif frame>deadline then fail('probe timeout at PC '..string.format('%x',pc))end
 end
end)
