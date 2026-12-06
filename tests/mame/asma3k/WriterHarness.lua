-- Owned BetaWriter on disposable AS3000 3.01 RAM. DDRAM is the oracle.
local machine=manager.machine
local cpu=machine.devices[':maincpu']
local memory=cpu.spaces.program
local frame,index,start,previous,stable=0,1,0,nil,0
local held,release_at,failed
local text_queue,text_index
local ram_base
local callback_sp,minimum_sp,lowest_sp,maximum_stack,stack_guard
local stack_watch,time_watch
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
-- Test-only public helper and real refresh callback. Preserve guest registers
-- and 4 KiB of reserved stack, then wait for the normal exact DDRAM predicate.
local refresh
local registers={'D0','D1','D2','D3','D4','D5','D6','D7','A0','A1','A2','A3','A4','A5','A6','SP','PC','SR'}
local function begin_refresh()
 local saved={};for _,r in ipairs(registers)do saved[r]=cpu.state[r].value end
 local base=saved.SP-4096;assert(base>=0x3d800,'refresh fixture overlaps file heap')
 local bytes={};for offset=0,4095 do bytes[offset]=memory:read_u8(base+offset)end
 local image
 for ai=1,31 do local p=memory:read_u32(0xd82+4*ai)
  if p>=0x400000 and p<0x800000 and memory:read_u16(p+20)==0xa000 then image=p;break end
 end
 assert(image,'installed writer')
 refresh={saved=saved,bytes=bytes,base=base,code=base+3840,stack=base+3584,image=image,step=1,deadline=frame+600}
 local t=refresh;memory:write_u16(t.code,0x4ef9);memory:write_u32(t.code+2,image+symbols.BorrowForegroundStorage);memory:write_u16(t.code+6,0x60fe)
 memory:write_u32(t.stack,t.code+6);memory:write_u32(t.stack+4,base+1100)
 cpu.state.SR.value=0x2700;cpu.state.A5.value=ram_base;cpu.state.SP.value=t.stack;cpu.state.PC.value=t.code
end
local function advance_refresh()
 local t=refresh;assert(frame<t.deadline,'refresh callback deadline')
 if cpu.state.PC.value~=t.code+6 and cpu.state.PC.value~=t.code+8 then return end
 if t.step==1 then
  assert(memory:read_u32(t.base+1100)==896,'borrow capacity')
  local p=cpu.state.D0.value;assert(p==0x3e7e,'AS3000 borrowed span')
  for offset=0,895 do memory:write_u8(p+offset,(offset*19+0xa5)&255)end
  t.step=2;memory:write_u32(t.code+2,t.image+symbols.ProcessMessage)
  memory:write_u32(t.stack,t.code+6);memory:write_u32(t.stack+4,0x1b);memory:write_u32(t.stack+8,0);memory:write_u32(t.stack+12,t.base+1400)
  cpu.state.SR.value=0x2000;cpu.state.A5.value=ram_base;cpu.state.SP.value=t.stack;cpu.state.PC.value=t.code
 else
  assert(memory:read_u32(t.base+1400)==0,'refresh status')
  for offset=0,4095 do memory:write_u8(t.base+offset,t.bytes[offset])end
  for _,r in ipairs(registers)do if r~='SR'then cpu.state[r].value=t.saved[r]end end;cpu.state.SR.value=t.saved.SR
  refresh=nil;stable=0;previous=nil
 end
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
-- Reviewed seven native suggestions and eight pleasant-group words.
-- Author columns from character-cell widths, independently of applet state.
local function word_grid(title,items,selected,footer)
 local longest=0;for _,word in ipairs(items)do longest=math.max(longest,#word)end
 local columns=1
 for count=2,3 do if #items>2*(count-1)and longest+2<=40//count then columns=count end end
 local rows={};local capacity=2*columns;local first=selected//capacity*capacity
 for row=0,1 do
  local cells={};for column=1,40 do cells[column]=' 'end
  for column=0,columns-1 do
   local index=first+column*2+row
   if index<#items then
    local left=column*40//columns;local right=(column+1)*40//columns
    local value=(index==selected and '> 'or'  ')..items[index+1]
    for at=1,math.min(#value,right-left)do cells[left+at]=value:sub(at,at)end
   end
  end
  rows[row+1]=table.concat(cells):gsub(' +$','')
 end
 return{title,rows[1],rows[2],footer}
end
local spell_words={'run','ruin','rune','runt','rung','runny','runs'}
local pleasant_words=provided_pleasant_words or {'pleasant','happy','ecstatic','joyful','likeable','euphoric','blissful','cheerful'}
if case_name=='word-limit' then
 local error_screen={'BetaWriter','Word list exceeds supported size','','Escape:back  File keys:switch'}
 stages={stages[1],stages[2],stages[3],
  {lines={},text='happy'},
  {lines={'happy'},keys={'Home'}},
  {lines={'happy'},keys={'Left Ctrl','t  T'}},
  {lines={'Thesaurus','Word:[happy                            ]','','Enter:accept  Escape:cancel'},text='\r'},
  {lines={'Category: happy','> pleasant (adjective)','  cheerful (adjective)','Enter:category  Escape:back'},text='\r'},
  {lines=error_screen,source='happy',keys={'Esc'}},
  {lines={'happy'},source='happy',keys={'F2 (File 2)'}},
  {lines={},text='runn'},
  {lines={'runn'},source='runn',keys={'Spell Check'}},
  {lines=error_screen,source='runn',keys={'Esc'}},
  {lines={string.rep(string.char(255),4)..string.char(235)},source='runn'}}
elseif case_name=='catalog' then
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
  {lines=word_grid('Spelling: runn',spell_words,0,'I:ignore E:edit C:context A:add'),source='runn',refresh=true,keys={'Cursor Right'}},
  {lines=word_grid('Spelling: runn',spell_words,2,'I:ignore E:edit C:context A:add'),source='runn',keys={'Cursor Left'}},
  {lines=word_grid('Spelling: runn',spell_words,0,'I:ignore E:edit C:context A:add'),source='runn',keys={'End'}},
  {lines=word_grid('Spelling: runn',spell_words,6,'I:ignore E:edit C:context A:add'),source='runn',keys={'Home'}},
  {lines=word_grid('Spelling: runn',spell_words,0,'I:ignore E:edit C:context A:add'),source='runn',text='\r'},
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
  {lines={'Category: happy','> pleasant (adjective)','  cheerful (adjective)','Enter:category  Escape:back'},refresh=true,text='\r'},
  {lines=word_grid('Synonyms: happy',pleasant_words,0,'Enter:use L:lookup A:opposite C:category'),refresh=true,keys={'Cursor Right'}},
  {lines=word_grid('Synonyms: happy',pleasant_words,2,'Enter:use L:lookup A:opposite C:category'),keys={'Cursor Left'}},
  {lines=word_grid('Synonyms: happy',pleasant_words,0,'Enter:use L:lookup A:opposite C:category'),keys={'End'}},
  {lines=word_grid('Synonyms: happy',pleasant_words,#pleasant_words-1,'Enter:use L:lookup A:opposite C:category'),keys={'Home'}},
  {lines=word_grid('Synonyms: happy',pleasant_words,0,'Enter:use L:lookup A:opposite C:category'),text='\r'},
  {lines={'Use selected word','> Replace original word','pleasant','Enter:accept  Escape:back'},refresh=true,text='\r'},
  {lines={'pleasant'},source='pleasant',keys={'Left Ctrl','z  Z'}},
  {lines={string.rep(string.char(255),5)..string.char(235)},source='happy'}}
end
emu.register_frame_done(function()
 if failed then return end
 frame=frame+1
 local ok,err=pcall(function()
  if refresh then advance_refresh();return end
  if release_at and frame>=release_at then for _,field in ipairs(held)do field:clear_value()end;held=nil;release_at=nil;stable=0;return end
  if index>=3 and not ram_base then
   for address=0x1000,0x3e000,2 do if memory:read_u32(address)==0x57524954 then ram_base=address-symbols.g_writer_magic;break end end
  end
  if ram_base and not stack_watch then
   local guard={};for offset=0,511 do local value=(offset*17+0x5a)&255;memory:write_u8(0x3d800+offset,value);guard[#guard+1]=string.char(value)end
   stack_guard=table.concat(guard);maximum_stack=0;lowest_sp=0x40000
   stack_watch=memory:install_write_tap(0x3d800,0x3ffff,'writer_callback_stack',function()
    if callback_sp then minimum_sp=math.min(minimum_sp,cpu.state.SP.value)end
   end)
   time_watch=memory:install_write_tap(ram_base+symbols.g_event_phase,ram_base+symbols.g_event_phase+1,'writer_callback_entry',function(_,data,mask)
    if mask~=0 then
     if data==1 then callback_sp=cpu.state.SP.value;minimum_sp=callback_sp
     elseif data==0 and callback_sp then
      lowest_sp=math.min(lowest_sp,minimum_sp);maximum_stack=math.max(maximum_stack,callback_sp-minimum_sp);callback_sp=nil
     end
    end
   end)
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
  if stack_guard then
   local guard={};for offset=0,511 do guard[#guard+1]=string.char(memory:read_u8(0x3d800+offset))end
   assert(table.concat(guard)==stack_guard,'reserved stack guard changed')
   assert(lowest_sp>=0x3dc00,'less than 1 KiB native stack headroom')
  end
  if stage.refresh and not stage.refreshed then stage.refreshed=true;begin_refresh();return end
  print('PASS AS3000 writer checkpoint '..index)
  if stage.keys then press(stage.keys)elseif stage.text then
   if index>=4 then text_queue=stage.text;text_index=1 else machine.natkeyboard:post(stage.text)end
  end
  index=index+1;start=frame;stable=0
  if index>#stages then
   local report=assert(io.open(output..'/stack-summary.json','w'))
   report:write(string.format('{"minimum_sp":%d,"headroom_bytes":%d,"maximum_callback_bytes":%d,"guard_bytes":512}',lowest_sp,lowest_sp-0x3d800,maximum_stack));report:close()
   print('PASS AS3000 native writer suite');failed=true;machine:exit()
  end
 end)
 if not ok then print('FAIL '..tostring(err));failed=true;machine:exit()end
end)
