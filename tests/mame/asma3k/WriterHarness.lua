-- Owned BetaWriter on disposable AS3000 3.01 RAM. DDRAM is the oracle.
local machine=manager.machine
local cpu=machine.devices[':maincpu']
local memory=cpu.spaces.program
local frame,index,start,previous,stable=0,1,0,nil,0
local held,release_at,failed
local text_queue,text_index
local ram_base
local function key(name)
 for _,port in pairs(machine.ioport.ports)do for _,field in pairs(port.fields)do
  if field.name==name then return field end
 end end
 error('missing key '..name)
end
local function screen()
 local rows={}
 local ascii={[0]='g',[1]='y',[2]='p',[3]='q',[0xda]='\\',[0xd5]='~'}
 for _,tag in ipairs({':ks0066_0',':ks0066_1'})do
  local d=emu.item(assert(machine.devices[tag].items['0/m_ddram']))
  for _,offset in ipairs({0,64})do
   rows[#rows+1]=(d:read_block(offset,40):gsub('.',function(c)return ascii[c:byte()]or c end))
  end
 end
 return table.concat(rows,'\n')
end
local function exact(lines)
 local rows={}
 for n=1,4 do local line=lines[n]or '';assert(#line<=40);rows[n]=line..string.rep(' ',40-#line)end
 return table.concat(rows,'\n')
end
local function press(names)
 held={};for _,name in ipairs(names)do local field=key(name);field:set_value(1);held[#held+1]=field end
 release_at=frame+4
end
local stages={
 {contains='lithium',text='y'},
 {contains='Press the enter',text='\r'},
 {lines={},ready=true},
 {lines={},text='- first\rsecond'},
 {lines={'- first','- second'},source='- first\r- second',keys={'Left Ctrl','f  F'}},
 {lines={'Find  Case:off Word:off','Find:[                                 ]','Ctrl-T:case  Ctrl-W:whole word','Enter:find Tab:field Esc:cancel'},text='second\r'},
 {lines={'- first','- '..string.rep(string.char(255),6)..string.char(235)},source='- first\r- second',keys={'Left Ctrl','Shift','f  F'}},
 {lines={'Find  Case:off Word:off','Find:[second                           ]','With:[                                 ]','Enter:find Tab:field Esc:cancel'},text='\tlast\r'},
 {contains='Find / Replace',keys={'Cursor Down'}},
 {contains='Replace and find next',keys={'Cursor Down'}},
 {contains='Replace all',text='\r'},
 {source='- first\r- last',lines={'Find / Replace','1 replacements','','Escape:back  Enter:back'},keys={'Esc'}},
 {lines={'- first','- last'},source='- first\r- last',keys={'Left Ctrl','s  S'}},
 {lines={'Name document (15 characters)','Name:[                                 ]','','Enter:save  Escape:cancel'},text='Story\r'},
 {lines={'- first','- last'},keys={'Clear File'}},
 {lines={},keys={'Left Ctrl','o  O'}},
 {contains='Story',text='\r'},
 {lines={'- first','- last'},source='- first\r- last',keys={'Left Ctrl','z  Z'}},
 {lines={'- first','- '..string.rep(string.char(255),6)..string.char(235)},source='- first\r- second',keys={'Left Ctrl','y  Y'}},
 {lines={'- first','- last'},source='- first\r- last',keys={'F2 (File 2)'}},
 {lines={},text='other'},
 {lines={'other'},source='other',keys={'Left Ctrl','z  Z'}},
 {lines={},source='',keys={'F1 (File 1)'}},
 {lines={'- first','- last'},source='- first\r- last',keys={'Left Ctrl','z  Z'}},
 {lines={'- first','- '..string.rep(string.char(255),6)..string.char(235)},source='- first\r- second'}
}
if case_name=='catalog' then
 stages={stages[1],stages[2],stages[3],
  {lines={},text='one'},
  {lines={'one'},keys={'Left Ctrl','s  S'}},
  {contains='Name document',text='First\r'},
  {lines={'one'},keys={'Clear File'}},
  {lines={},text='two'},
  {lines={'two'},keys={'Left Ctrl','s  S'}},
  {contains='Name document',text='Second\r'},
  {lines={'two'},keys={'Clear File'}},
  {lines={},text='three'},
  {lines={'three'},keys={'Left Ctrl','s  S'}},
  {contains='Name document',text='Third\r'},
  {lines={'three'},keys={'Clear File'}},
  {lines={},keys={'Left Ctrl','o  O'}},
  {lines={'Open document','> First','  Second','  Third'},keys={'Cursor Down'}},
  {lines={'Open document','  First','> Second','  Third'},text='\r'},
  {lines={'two'},source='two'}}
elseif case_name=='fonts' then
 stages={stages[1],stages[2],stages[3],
  {lines={},text='font body'},
  {lines={'font body'},source='font body',keys={'Left Ctrl','Left Alt/Option','Command','f  F'}},
  {lines={'Display font','AS3000 uses its fixed display font','','Enter:back  Escape:back'},text='\r'},
  {lines={'font body'},source='font body',keys={'Left Ctrl','Left Alt/Option','Command','f  F'}},
  {lines={'Display font','AS3000 uses its fixed display font','','Enter:back  Escape:back'},keys={'Esc'}},
  {lines={'font body'},source='font body',keys={'Left Ctrl','z  Z'}},
  {lines={},source='',keys={'Left Ctrl','y  Y'}},
  {lines={'font body'},source='font body',keys={'Left Ctrl','Left Alt/Option','Command','f  F'}},
  {lines={'Display font','AS3000 uses its fixed display font','','Enter:back  Escape:back'},keys={'Esc'}},
  {lines={'font body'},source='font body'}}
elseif case_name=='spelling' then
 stages={stages[1],stages[2],stages[3],
  {lines={},text='runn'},
  {lines={'runn'},source='runn',keys={'Spell Check'}},
  {lines={'Spelling: runn','> run','ruin','I:ignore E:edit C:context A:add'},source='runn',text='\r'},
  {lines={'Spell Check','Spell check complete','','Enter:continue  Escape:back'},source='run',keys={'Esc'}},
  {lines={'run'},source='run',keys={'Left Ctrl','z  Z'}},
  {lines={string.rep(string.char(255),4)..string.char(235)},source='runn',keys={'Left Ctrl','y  Y'}},
  {lines={'run'},source='run',keys={'Left Ctrl','t  T'}},
  {lines={'Thesaurus','Word:[run                              ]','','Enter:accept  Escape:cancel'},source='run',keys={'Esc'}},
  {lines={'run'},source='run'}}
elseif case_name=='thesaurus' then
 stages={stages[1],stages[2],stages[3],
  {lines={},text='happy'},
  {lines={'happy'},source='happy',keys={'Home'}},
  {lines={'happy'},source='happy',keys={'Left Ctrl','t  T'}},
  {lines={'Thesaurus','Word:[happy                            ]','','Enter:accept  Escape:cancel'},text='\r'},
  {lines={'Category: happy','> pleasant (adjective)','cheerful (adjective)','Enter:category  Escape:back'},text='\r'},
  {lines={'Synonyms: happy','> pleasant','happy','Enter:use L:lookup A:opposite C:category'},text='\r'},
  {lines={'Use selected word','> Replace original word','pleasant','Enter:accept  Escape:back'},text='\r'},
  {lines={'pleasant'},source='pleasant',keys={'Left Ctrl','z  Z'}},
  {lines={string.rep(string.char(255),5)..string.char(235)},source='happy'}}
end
emu.register_frame_done(function()
 if failed then return end
 frame=frame+1
 local ok,err=pcall(function()
  if release_at and frame>=release_at then for _,field in ipairs(held)do field:clear_value()end;held=nil;release_at=nil;stable=0;return end
  if index>=3 and not ram_base then
   for address=0x1000,0x3e000,2 do if memory:read_u32(address)==0x57524954 then ram_base=address-symbols.g_writer_magic;break end end
  end
  if ram_base and frame%300==0 then print('AS STATE',index,frame,string.format('%x',cpu.state.PC.value),memory:read_u32(ram_base+symbols.g_events),memory:read_u32(ram_base+symbols.g_event_message),memory:read_u16(ram_base+symbols.g_mode),memory:read_u8(0x43d1))end
  local actual=screen();stable=actual==previous and stable+1 or 1;previous=actual
  assert(frame-start<1800,'stage deadline '..index..'\n'..actual)
  if held or not machine.natkeyboard.empty or stable<3 then return end
  if text_queue then
   local pc=cpu.state.PC.value
   if pc~=0x4d12c4 and pc~=0x4d12c2 then return end
   if text_index<=#text_queue then
    machine.natkeyboard:post(text_queue:sub(text_index,text_index));text_index=text_index+1;stable=0
   else text_queue=nil;stable=0 end
   return
  end
  local stage=stages[index]
  if stage.ready and(not ram_base or memory:read_u16(ram_base+symbols.g_ready)~=1 or(cpu.state.PC.value~=0x4d12c4 and cpu.state.PC.value~=0x4d12c2))then return end
  if stage.lines and actual~=exact(stage.lines)then return end
  if stage.contains and not actual:find(stage.contains,1,true)then return end
  -- The ROM's input wait proves completed drawing rather than transient DDRAM.
  local pc=cpu.state.PC.value
  if index>=4 and pc~=0x4d12c4 and pc~=0x4d12c2 then return end
  if stage.source then
   local record=memory:read_u32(0x3442)
   assert(record>=0x1000 and record+72<0x40000,'current file record bounds')
   local pointer,length=memory:read_u32(record),memory:read_u32(record+4)
   assert(pointer>=0x1000 and pointer+length<=0x40000,'file buffer bounds')
   local source,offset={},0
   local raw={}
   for position=0,length-1 do raw[#raw+1]=string.char(memory:read_u8(pointer+position))end
   local file=assert(io.open(output..'/file-'..index..'.bin','wb'));file:write(table.concat(raw));file:close()
   while offset<length do
    local byte=memory:read_u8(pointer+offset)
    if byte==0xbf then
     local packet_length=memory:read_u8(pointer+offset+1)
     assert(packet_length>=4 and offset+packet_length<=length and memory:read_u8(pointer+offset+packet_length-2)==packet_length and memory:read_u8(pointer+offset+packet_length-1)==0xbf,'opaque framing')
     offset=offset+packet_length
    elseif byte==0xb0 or byte==0xb1 or byte==0xb2 then
     assert(offset+2<length and memory:read_u8(pointer+offset+2)==byte,'native token framing')
     if byte==0xb0 then source[#source+1]=string.char(memory:read_u8(pointer+offset+1))end
     offset=offset+3
    else
     if byte~=0xa7 and byte~=0x8f then source[#source+1]=string.char(byte)end
     offset=offset+1
    end
   end
   assert(table.concat(source)==stage.source,'underlying native source differs')
   local expected=assert(io.open(output..'/source-'..index..'.bin','wb'));expected:write(stage.source);expected:close()
  end
  print('PASS AS3000 writer checkpoint '..index)
  if stage.keys then press(stage.keys)elseif stage.text then
   if index>=4 then text_queue=stage.text;text_index=1 else machine.natkeyboard:post(stage.text)end
  end
  index=index+1;start=frame;stable=0
  if index>#stages then print('PASS AS3000 native writer suite');failed=true;machine:exit()end
 end)
 if not ok then print('FAIL '..tostring(err));failed=true;machine:exit()end
end)
