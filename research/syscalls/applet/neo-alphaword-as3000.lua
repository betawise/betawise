-- Unmodified Neo AlphaWord on disposable AS3000 flash/RAM. No screenshots.
local machine=manager.machine
local cpu=machine.devices[':maincpu']
local frame,stage,start,stable,previous=0,1,0,0,nil
local function screen()
 local rows={}
 local alphabet={[0]='g',[1]='y',[2]='p',[3]='q'}
 for _,tag in ipairs({':ks0066_0',':ks0066_1'})do
  local d=emu.item(assert(machine.devices[tag].items['0/m_ddram']))
  for _,offset in ipairs({0,64})do
   rows[#rows+1]=(d:read_block(offset,40):gsub('.',function(c)return alphabet[c:byte()]or c end))
  end
 end
 return table.concat(rows,'\n')
end
local blank=string.rep(' ',40)
local empty=table.concat({blank,blank,blank,blank},'\n')
local typed=table.concat({'abc'..string.rep(' ',37),blank,blank,blank},'\n')
local function advance(text)
 machine.natkeyboard:post(text);stage=stage+1;start=frame;stable=0
end
emu.register_frame_done(function()
 local ok,err=pcall(function()
  frame=frame+1
  local actual=screen()
  stable=actual==previous and stable+1 or 1;previous=actual
  assert(frame-start<1800,'stage '..stage..' deadline; PC='..string.format('%x',cpu.state.PC.value)..'\n'..actual)
  if stable<3 or not machine.natkeyboard.empty then return end
  if stage==1 and actual:find('(Y for yes, N for no)',1,true)then advance('y')
  elseif stage==2 and actual:find('Press the enter key to restart...',1,true)then advance('\r')
  elseif stage==3 and actual:find('AlphaWord Plus 3.4',1,true)and actual:find('System 3.01',1,true)then stage=4;start=frame;stable=0
  elseif stage==4 and actual==empty and(cpu.state.PC.value==0x4d12c4 or cpu.state.PC.value==0x4d12c2)then advance('abc')
  elseif stage==5 and actual==typed and(cpu.state.PC.value==0x4d12c4 or cpu.state.PC.value==0x4d12c2)then
   print('PASS Neo AlphaWord 3.4 on AS3000: native launch and exact four-row typing result');machine:exit()
  end
 end)
 if not ok then print('FAIL '..tostring(err));machine:exit()end
end)
