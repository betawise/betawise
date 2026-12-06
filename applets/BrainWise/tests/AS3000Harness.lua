-- Disposable AS3000 native-key acceptance. Exact DDRAM, no model vision.
local machine=manager.machine;local cpu=machine.devices[':maincpu'];local m=cpu.spaces.program
local frame,index,phase,deadline=0,1,'boot',2400
local sleep_samples=0
local base,flash,queue,qi,held,released,previous,stable,saved,scratch
local transient_mode
local word_seen={}
local registers={'D0','D1','D2','D3','D4','D5','D6','D7','A0','A1','A2','A3','A4','A5','A6','SP','PC','SR'}
local function key(name)
 for _,port in pairs(machine.ioport.ports)do for _,field in pairs(port.fields)do if field.name==name then return field end end end
 error('missing key '..name)
end
local function bytes(a,n)local t={};for i=0,n-1 do t[#t+1]=string.char(m:read_u8(a+i))end;return table.concat(t)end
local function dump(path,a,n)local f=assert(io.open(path,'wb'));f:write(bytes(a,n));f:close()end
local function screen()
 local rows={};local glyph={[0]='g',[1]='y',[2]='p',[3]='q'}
 for _,tag in ipairs({':ks0066_0',':ks0066_1'})do
  local device=machine.devices[tag];local d=emu.item(assert(device.items['0/m_ddram']))
  for _,offset in ipairs({0,64})do rows[#rows+1]=(d:read_block(offset,40):gsub('.',function(c)return glyph[c:byte()]or c end))end
 end
 return table.concat(rows,'\n')
end
local function waiting()
 if cpu.state.PC.value==0x4d12c4 or cpu.state.PC.value==0x4d12c2 then return true end
 return base and m:read_u8(base+symbols.focused)~=0 and
  m:read_u8(base+symbols.brain+layout.mode)==1 and m:read_u8(base+symbols.brain+layout.activity)==0 and
  m:read_u8(base+symbols.brain_view+layout.view_initialized)==1
end
local function app()
 for i=1,31 do local p=m:read_u32(0xd82+4*i)
  if p>=0x400000 and p<0x500000 and m:read_u16(p+20)==0xa1b2 then
   local b=m:read_u32(0x34ce+4*i)
   if b>=0x1000 and b<0x40000 and m:read_u32(b+symbols.brain)==0x42524149 then base=b;flash=p;return b+symbols.brain end
  end
 end
end
local function value(k)
 local p=assert(app())+layout[k];local n=widths[k]
 return n==4 and m:read_u32(p)or n==2 and m:read_u16(p)or m:read_u8(p)
end
local function prepare()
 local c=checks[index]
 if not c then assert(sleep_samples>0,'no sleeping input-loop samples during timed play');print('PASS timer sleep samples '..sleep_samples);print('PASS AS3000 BrainWise complete '..#checks);machine:exit();phase='done';return end
 if c.pick~=nil and m:read_u16(base+symbols.hunt+layout.hunt_chomp_ms)>0 then phase='hunt-ready';deadline=frame+900;return end
 if c.refresh then phase='refresh';deadline=frame+900;return end
 if c.seed then m:write_u32(app()+layout.random,c.seed)end
 queue={};qi=1
 for _,a in ipairs(c.keys or {})do queue[#queue+1]={key=a}end
 if c.text then for i=1,#c.text do queue[#queue+1]={text=c.text:sub(i,i)}end end
 if c.word_prefix or c.word_finish or c.word_typo then
  local w=base+symbols.words;local chosen
  for i=0,2 do local e=w+layout.words_enemies+3*i;if m:read_u8(e+2)==1 then chosen=m:read_u8(e);break end end
  if not chosen then phase='word-ready';deadline=frame+900;return end
  if c.word_unique then assert(not word_seen[chosen],'word repeated within wave');word_seen[chosen]=true end
  local word=bytes(w+layout.words_pool+11*chosen,11):match('^[^%z]*')
  local n=m:read_u8(w+layout.words_length)
  local text=c.word_typo and 'z'or c.word_prefix and word:sub(1,1)or word:sub(n+1)
  for i=1,#text do queue[#queue+1]={text=text:sub(i,i)}end
 end
 if c.word_pick or c.word_wrong then
  local w=base+symbols.words;local mask=m:read_u16(w+layout.words_matches);local eaten=m:read_u16(w+layout.words_eaten)
  local cursor=m:read_u8(w+layout.words_cursor);local chosen
  for i=0,8 do if(eaten&(1<<i))==0 and ((mask&(1<<i))~=0)==(not not c.word_pick)then chosen=i;break end end
  assert(chosen,'no word hunt choice');local x,y=cursor%3,cursor//3
  while x~=chosen%3 do local right=x<chosen%3;queue[#queue+1]={key=right and 'Cursor Right'or'Cursor Left'};x=x+(right and 1 or -1)end
  while y~=chosen//3 do local down=y<chosen//3;queue[#queue+1]={key=down and 'Cursor Down'or'Cursor Up'};y=y+(down and 1 or -1)end
  queue[#queue+1]={text=' '}
 end
 if c.answer then
  local chosen=nil
  for lane=0,value('lanes')-1 do
   if(c.lane==nil or c.lane==lane)and m:read_u8(app()+layout.enemies+lane*layout.enemy_size+layout.enemy_active)==1 then chosen=lane;break end
  end
  if not chosen then phase='answer-ready';deadline=frame+2400;return end
  local answer=bytes(app()+layout.enemies+chosen*layout.enemy_size+layout.enemy_answer,5):match('^[^%z]*')
  assert(#answer>0);for i=1,#answer do queue[#queue+1]={text=answer:sub(i,i)}end
 end
 if c.pick~=nil then
  local h=base+symbols.hunt;local cells=m:read_u32(h+layout.hunt_cells)
  local target=m:read_u16(h+layout.hunt_target);local cursor=m:read_u8(h+layout.hunt_cursor)
  local eaten=m:read_u32(h+layout.hunt_eaten);local chosen=nil
  for i=0,11 do if (eaten&(1<<i))==0 and (m:read_u16(cells+28*i+24)==target)==c.pick then chosen=i;break end end
  assert(chosen,'no hunt choice');local x,y=cursor%4,cursor//4
  while x~=chosen%4 do local right=x<chosen%4;queue[#queue+1]={key=right and 'Cursor Right'or'Cursor Left'};x=x+(right and 1 or -1)end
  while y~=chosen//4 do local down=y<chosen//4;queue[#queue+1]={key=down and 'Cursor Down'or'Cursor Up'};y=y+(down and 1 or -1)end
  queue[#queue+1]={text=' '}
 end
 phase='keys';deadline=frame+2400
end
local function capture(actual,deferred)
 assert(m:read_u8(0x423b)>=1 and m:read_u8(0x423b)<=4 and m:read_u8(0x423c)>=1 and m:read_u8(0x423c)<=40,'cursor geometry')
 assert(m:read_u8(0x43d1)==1,'idle sleep policy disabled')
 local anim=m:read_u16(base+symbols.hunt+layout.hunt_hop_ms)>0 or m:read_u16(base+symbols.hunt+layout.hunt_chomp_ms)>0
 if value('mode')==1 and (value('activity')==0 or value('activity')==2 or anim) then
  assert(m:read_u8(base+symbols.timer_armed)~=0 or m:read_u8(base+symbols.timer_event)~=0,'timed play has no wakeup')
 else assert(m:read_u8(base+symbols.timer_armed)==0,'timer retained outside timed play')end
 assert(m:read_u8(0x423a)==12,'production cursor not hidden')
 for _,tag in ipairs({':ks0066_0',':ks0066_1'})do
  local d=machine.devices[tag]
  for name,want in pairs({m_display_on=1,m_cursor_on=0,m_blink_on=0,m_disp_shift=0})do
   assert(emu.item(assert(d.items['0/'..name])):read(0)==want,'controller flag '..name)
  end
 end
 local f=assert(io.open(string.format('%s/screen-%02d.txt',output,index),'wb'));f:write(actual);f:close()
 dump(string.format('%s/state-%02d.bin',output,index),app(),layout.size)
 if value('activity')>=2 and value('mode')~=0 then dump(string.format('%s/words-%02d.bin',output,index),base+symbols.words,layout.words_size)end
 if value('activity')==1 and value('mode')~=0 then
  dump(string.format('%s/hunt-%02d.bin',output,index),base+symbols.hunt,layout.hunt_size)
  dump(string.format('%s/cells-%02d.bin',output,index),m:read_u32(base+symbols.hunt+layout.hunt_cells),12*28)
 end
 print('PASS AS3000 BrainWise checkpoint '..index..' '..checks[index].name)
 if not deferred then index=index+1;stable=0;prepare()end
end
local function transient_cursor(mode)
 m:write_u16(0x37f00,0xa018);m:write_u16(0x37f02,0x60fe)
 m:write_u32(0x37e00,0x37f02);m:write_u32(0x37e04,mode)
 cpu.state.SP.value=0x37e00;cpu.state.SR.value=0x2700;cpu.state.PC.value=0x37f00
end
local function transient_returned()return cpu.state.PC.value==0x37f02 or cpu.state.PC.value==0x37f04 end
emu.register_frame_done(function()
 if phase=='done'then return end
 local ok,err=pcall(function()
  frame=frame+1;assert(frame<deadline,'deadline '..phase..' '..index..' PC '..string.format('%x',cpu.state.PC.value)..'\n'..screen())
  if base and m:read_u8(base+symbols.focused)~=0 and m:read_u8(base+symbols.brain+layout.mode)==1 and (m:read_u8(base+symbols.brain+layout.activity)==0 or m:read_u8(base+symbols.brain+layout.activity)==2) and (cpu.state.PC.value==0x4d12c2 or cpu.state.PC.value==0x4d12c4)then sleep_samples=sleep_samples+1 end
  local actual=screen();stable=actual==previous and (stable or 0)+1 or 1;previous=actual
  if held and frame>=released+4 then held:clear_value();held=nil;released=frame;return end
  if phase=='boot'then
   if not machine.natkeyboard.empty or stable<3 then return end
   if actual:find('lithium',1,true)then machine.natkeyboard:post('y');stable=0
   elseif actual:find('Press the enter',1,true)then machine.natkeyboard:post('\r');stable=0
   elseif app()and m:read_u8(base+symbols.focused)~=0 and waiting()then prepare()
   elseif actual:find('BrainWise',1,true)and waiting()then machine.natkeyboard:post('\r');stable=0 end
  elseif phase=='keys'then
   if qi>#queue and checks[index].word_flash and not held and machine.natkeyboard.empty and waiting()then phase='transient-ready';deadline=frame+120;return end
   if held or not machine.natkeyboard.empty or frame<(released or 0)+8 or not waiting()then return end
   if qi>#queue then phase='check';stable=0
   else local a=queue[qi];qi=qi+1;released=frame
    if a.key then held=key(a.key);held:set_value(1)else machine.natkeyboard:post(a.text)end
   end
  elseif phase=='transient-ready'and waiting()then
   local lock=value('lock');local c=checks[index]
   if lock>0 and ((360-lock)//60)%2==0 then
    for k,v in pairs(c.expect)do assert(value(k)==v,'transient state '..k)end
    for k,v in pairs(c.word_expect)do assert(m:read_u8(base+symbols.words+layout['words_'..k])==v,'transient word state '..k)end
    assert(m:read_u8(0x423b)>=1 and m:read_u8(0x423b)<=4 and m:read_u8(0x423c)>=1 and m:read_u8(0x423c)<=40,'cursor geometry before hide')
    saved={};scratch={};for _,r in ipairs(registers)do saved[r]=cpu.state[r].value end
    for i=0,4095 do scratch[i]=m:read_u8(0x37000+i)end
    transient_mode=m:read_u8(0x423a);transient_cursor(12);phase='transient-hide'
   end
  elseif phase=='transient-hide'and transient_returned()then
   assert(m:read_u8(0x423a)==12,'transient cursor hide return');previous=nil;stable=0;phase='transient-samples'
  elseif phase=='transient-samples'then
   -- The guest is parked after the real cursor API returned. No test edits
   -- to text pixels, animation state or keyboard queues produce this image.
   if stable>=3 then capture(actual,true);transient_cursor(transient_mode);phase='transient-restore'end
  elseif phase=='transient-restore'and transient_returned()then
   assert(m:read_u8(0x423a)==transient_mode,'transient cursor restore return')
   for i=0,4095 do m:write_u8(0x37000+i,scratch[i])end
   for _,r in ipairs(registers)do cpu.state[r].value=saved[r]end
   index=index+1;stable=0;prepare()
  elseif phase=='check'then
   if stable<3 or not waiting()or not machine.natkeyboard.empty then return end
   local c=checks[index]
   for k,v in pairs(c.expect)do if value(k)~=v then return end end
   for k,v in pairs(c.word_expect or {})do local a=base+symbols.words+layout['words_'..k];local got=(k=='eaten'or k=='matches')and m:read_u16(a)or m:read_u8(a);if got~=v then return end end
   if m:read_u8(base+symbols.focused)==0 then return end
   if c.min_active then
    local count=0;for i=0,2 do if m:read_u8(app()+layout.enemies+i*layout.enemy_size+layout.enemy_active)~=0 then count=count+1 end end
    if count<c.min_active then return end
   end
   capture(actual)
  elseif phase=='word-ready'then
   for i=0,2 do if m:read_u8(base+symbols.words+layout.words_enemies+3*i+2)==1 then prepare();break end end
  elseif phase=='answer-ready'then
   local live=false;for lane=0,value('lanes')-1 do if m:read_u8(app()+layout.enemies+lane*layout.enemy_size+layout.enemy_active)==1 then live=true end end
   if live then prepare()end
  elseif phase=='hunt-ready'then
   if m:read_u16(base+symbols.hunt+layout.hunt_chomp_ms)==0 then prepare()end
  elseif phase=='refresh'and waiting()then
   saved={};scratch={};for _,r in ipairs(registers)do saved[r]=cpu.state[r].value end
   for i=0,4095 do scratch[i]=m:read_u8(0x37000+i)end
   for i=0,335 do m:write_u8(0x3e7e+i,0xa5)end
   for i=0,159 do m:write_u8(0x3e7e+736+i,0xa5)end
   m:write_u16(0x37f00,0x4eb9);m:write_u32(0x37f02,flash+symbols.ProcessMessage);m:write_u16(0x37f06,0x60fe)
   m:write_u32(0x37e00,0x1b);m:write_u32(0x37e04,0);m:write_u32(0x37e08,0x37d00)
   cpu.state.SP.value=0x37e00;cpu.state.A5.value=base;cpu.state.SR.value=0x2700;cpu.state.PC.value=0x37f00
   phase='refresh-return';deadline=frame+300
  elseif phase=='refresh-return'and(cpu.state.PC.value==0x37f06 or cpu.state.PC.value==0x37f08)then
   for i=0,4095 do m:write_u8(0x37000+i,scratch[i])end
   for _,r in ipairs(registers)do cpu.state[r].value=saved[r]end
   phase='check';stable=0;deadline=frame+900
  end
 end)
 if not ok then if base then dump(output..'/failure-state.bin',app(),layout.size);dump(output..'/failure-ram.bin',0,0x40000)end; if held then held:clear_value()end;print('FAIL AS3000 BrainWise '..tostring(err));machine:exit();phase='done'end
end)
