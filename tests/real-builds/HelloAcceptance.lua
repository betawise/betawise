-- Direct packaged entry dispatch in a disposable Neo 3.15 session.
-- No screenshots or framebuffer writes; all output assertions use NeoLCD RAM.
io.stdout:setvbuf('no')
local machine=manager.machine
local cpu=machine.devices[':maincpu'];local mem=cpu.spaces.program
local lcd=dofile(lcd_module)
local regs={'D0','D1','D2','D3','D4','D5','D6','D7','A0','A1','A2','A3','A4','A5','A6','SP','PC','SR'}
local preserved={'D2','D3','D4','D5','D6','D7','A2','A3','A4','A5','A6'}
local scratch,code,stack,status=0x3f000,0x3ff00,0x3fe00,0x3fd00
local app_ram=0x30000
local frame,phase,start=0,'boot',0
local boot_step,boot_signature,boot_stable,previous_signature=0,nil,0,nil
local function key(name)
 for row=0,15 do for _,field in pairs(machine.ioport.ports[':ROW'..row].fields)do
  if field.name:sub(1,#name+2)==name..' ['then return field end
 end end
 error('missing key '..name)
end
local saved,ram,app_memory,expected,mode,samples,last={},{},{},{},nil,{},nil
local function eq(a,b,name)assert(a==b,name..string.format(': %x != %x',a,b))end
local function app(id)
 for i=1,31 do local p=mem:read_u32(0xe0a+4*i)
  if p>=0x400000 and p<0x800000 and mem:read_u16(p+20)==id then return i,p,mem:read_u32(0x355e+4*i)end
 end
end
local function call(target,args,next_phase)
 mem:write_u16(code,0x4ef9);mem:write_u32(code+2,target);mem:write_u16(code+6,0x60fe)
 mem:write_u32(stack,code+6)
 for i,value in ipairs(args)do mem:write_u32(stack+4*i,value)end
 cpu.state.SR.value=0x2700;cpu.state.SP.value=stack;cpu.state.A5.value=app_ram;cpu.state.PC.value=code
 expected={};for _,r in ipairs(preserved)do expected[r]=cpu.state[r].value end
 phase=next_phase;start=frame
end
local function returned()
 local pc=cpu.state.PC.value
 return pc==code+6 or pc==code+8
end
local function check_return()
 eq(cpu.state.SP.value,stack+4,'dispatch stack')
 for _,r in ipairs(preserved)do eq(cpu.state[r].value,expected[r],'preserved '..r)end
 eq(mem:read_u32(status),0,'message status')
 eq(mem:read_u32(app_ram-4),0x31415926,'RAM low guard')
 eq(mem:read_u32(app_ram+app_ram_size),0x27182818,'RAM high guard')
end
local function dump(path,address,size)
 local f=assert(io.open(path,'wb'));for i=0,size-1 do f:write(string.char(mem:read_u8(address+i)))end;f:close()
end
local function restore()
 for i=0,4095 do mem:write_u8(scratch+i,ram[i])end
 for i=0,app_ram_size+7 do mem:write_u8(app_ram-4+i,app_memory[i])end
 for _,r in ipairs(regs)do cpu.state[r].value=saved[r]end
end
local failed=false
emu.register_frame_done(function()
 if failed then return end
 frame=frame+1
 local ok,err=pcall(function()
  assert(frame<3600,'overall acceptance deadline')
  local signature=lcd.refresh()
  boot_stable=signature==previous_signature and boot_stable+1 or 1;previous_signature=signature
  if phase=='boot' then
   if frame%120==0 then local i,p,a=app(0xa1a0);print('BOOT',frame,string.format('%x',cpu.state.PC.value),i,p,a)end
   local _,hello=app(0xa1a0);local _,font=app(0xa1f0)
   -- Pinned firmware's backup-battery/restart keyboard poll. Advance only
   -- on the poll PC and a stable (then changed) controller state. No menu
   -- text is decoded with the Terminal profile.
   if not hello and cpu.state.PC.value==0x423ada and boot_stable>=3 then
    if boot_step==0 then
     boot_signature=signature;key('Y'):set_value(1);phase='release_y';start=frame
    elseif boot_step==1 and signature~=boot_signature then
     key('Enter'):set_value(1);phase='release_enter';start=frame
    end
   end
   if hello==hello_flash and font==font_flash and cpu.state.PC.value==0x426758 then
    for _,r in ipairs(regs)do saved[r]=cpu.state[r].value end
    for i=0,4095 do ram[i]=mem:read_u8(scratch+i)end
    for i=0,app_ram_size+7 do app_memory[i]=mem:read_u8(app_ram-4+i)end
    mem:write_u32(app_ram-4,0x31415926);mem:write_u32(app_ram+app_ram_size,0x27182818)
    for i=0,app_ram_size-1 do mem:write_u8(app_ram+i,0xa5)end
    mem:write_u32(status,0xdeadbeef)
    call(hello_flash+entry_offset,{0x18,0,status},'init')
   end
  elseif phase=='release_y' and frame-start>=6 then
   key('Y'):clear_value();boot_step=1;phase='boot'
  elseif phase=='release_enter' and frame-start>=6 then
   key('Enter'):clear_value();boot_step=2;phase='boot'
  elseif phase=='init' and returned() then
   check_return();dump(output..'/ram-after-init.bin',app_ram,app_ram_size)
   mem:write_u32(status,0xdeadbeef)
   call(hello_flash+entry_offset,{0x19,0,status},'focus')
  elseif phase=='focus' and returned() then
   check_return();dump(output..'/ram-after-focus.bin',app_ram,app_ram_size)
   local _,_,provider_ram=app(0xa1f0)
   local selected=mem:read_u32(app_ram+display_offset)
   eq(selected,provider_ram,'SDK selected built font descriptor')
   eq(mem:read_u8(selected),8,'provider font height');eq(mem:read_u8(selected+1),6,'provider font width')
   local provider_bitmap=mem:read_u32(selected+12)
   assert(provider_bitmap>=font_flash and provider_bitmap<font_flash+font_size,'provider glyphs outside image')
   local font=mem:read_u32(0x5c68)
   eq(font,font_profile_address,'verified firmware font descriptor')
   eq(mem:read_u8(font),16,'verified ROM font height')
   eq(mem:read_u8(font+1),6,'verified ROM font width')
   local bitmap=mem:read_u32(font+12)
   eq(bitmap,0x44a38e,'verified ROM glyph table')
   local x,y=mem:read_u16(0x5c72),mem:read_u16(0x5c74)
   assert(x<264 and y<64,'cursor geometry before hiding')
   eq(x,(264+12*6)//2,'centered text cursor x');eq(y,0,'first-row cursor y')
   mode=mem:read_u8(0x48be);assert(mode==12 or mode==15,'unsupported native cursor mode')
   local f=assert(io.open(output..'/geometry.json','w'))
   f:write(string.format('{"x":%d,"y":%d,"font":%d,"bitmap":%d,"mode":%d}\n',x,y,font,bitmap,mode));f:close()
   -- Use the normal firmware API even though the applet already hid it.
   mem:write_u16(code,0xa018);mem:write_u16(code+2,0x60fe)
   mem:write_u32(stack,code+2);mem:write_u32(stack+4,12)
   cpu.state.SP.value=stack;cpu.state.PC.value=code;phase='hide';start=frame
  elseif phase=='hide' and (cpu.state.PC.value==code+2 or cpu.state.PC.value==code+4) then
   eq(mem:read_u8(0x48be),12,'firmware hide returned');phase='observe';start=frame;samples={};last=nil
  elseif phase=='observe' then
   if signature~=last then samples={}end;last=signature;samples[#samples+1]=lcd.frame()
   if #samples>=3 then
    lcd.save(output..'/hello.lcd.json',samples)
    for y=0,63 do for x=0,263 do
     assert(lcd.black(x,y)==(expected_pixels:sub(y*264+x+1,y*264+x+1)=='1'),string.format('unexpected pixel %d,%d',x,y))
    end end
    mem:write_u32(stack,code+2);mem:write_u32(stack+4,mode)
    cpu.state.SP.value=stack;cpu.state.PC.value=code;phase='restore';start=frame
   end
  elseif phase=='restore' and (cpu.state.PC.value==code+2 or cpu.state.PC.value==code+4) then
   eq(mem:read_u8(0x48be),mode,'cursor mode restored');restore()
   print('PASS HelloWorld real image, initialization, focus, status, ABI, RAM guards, exact LCD, cursor API return/restore')
   machine:exit();phase='done'
  end
  assert(phase=='boot' or phase=='done' or frame-start<180,'native call/capture deadline: '..phase)
 end)
 if not ok then failed=true;print('FAIL Hello acceptance '..phase..': '..tostring(err));lcd.save(output..'/failure.lcd.json',{lcd.frame()});machine:exit()end
end)
