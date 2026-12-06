-- Native matrix input and packaged BrainWise, fresh Neo 3.15 session only.
local machine=manager.machine
local cpu=machine.devices[':maincpu'];local m=cpu.spaces.program
local lcd=dofile(lcd_module)
local frame,phase,deadline,boot,index=0,'boot',2400,0,1
local queue,qi,held,nextphase,last,stable,signature
local saved,scratch,original_mode,samples,previous,base,flash
local word_seen={}
local regs={'D0','D1','D2','D3','D4','D5','D6','D7','A0','A1','A2','A3','A4','A5','A6','SP','PC','SR'}
local function field(name)
 for r=0,15 do for _,f in pairs(machine.ioport.ports[':ROW'..r].fields)do
  if f.name:sub(1,#name+2)==name..' ['then return f end
 end end;error('missing key '..name)
end
local function app()
 for i=1,31 do local p=m:read_u32(0xe0a+4*i)
  if p>=0x400000 and p<0x800000 and m:read_u16(p+20)==0xa1b2 then
   local a=m:read_u32(0x355e+4*i)
   if a>=0x1000 and a<0x80000 and m:read_u32(a+symbols.brain)==0x42524149 then
    base=a;flash=p;return a+symbols.brain
   end
  end
 end
end
local function value(name)
 local p=assert(app(),'no applet state');local width=widths[name];local a=p+layout[name]
 if width==4 then return m:read_u32(a)elseif width==2 then return m:read_u16(a)else return m:read_u8(a)end
end
local function bytes(a,n)local t={};for i=0,n-1 do t[#t+1]=string.char(m:read_u8(a+i))end;return table.concat(t)end
local function dump(path,a,n)local f=assert(io.open(path,'wb'));f:write(bytes(a,n));f:close()end
local function press(name,after)
 held=field(name);held:set_value(1);phase='release';nextphase=after;deadline=frame+90
end
local function begin(keys,after)
 queue=keys;qi=1;nextphase=after;phase='keys';deadline=frame+900
end
local function returned()return cpu.state.PC.value==0x3ff08 or cpu.state.PC.value==0x3ff0a end
local function call(address,args,trap)
 if trap then m:write_u16(0x3ff00,address);m:write_u16(0x3ff02,0x4ef9);m:write_u32(0x3ff04,0x3ff08)
 else m:write_u16(0x3ff00,0x4eb9);m:write_u32(0x3ff02,address);m:write_u16(0x3ff06,0x4e71)end
 m:write_u16(0x3ff08,0x60fe);m:write_u32(0x3fe00,0x3ff08)
 for i,a in ipairs(args)do m:write_u32(0x3fe00+4*i,a)end
 cpu.state.SP.value=trap and 0x3fe00 or 0x3fe04;cpu.state.SR.value=0x2700;cpu.state.A5.value=base;cpu.state.PC.value=0x3ff00
end
local function savecontext()
 assert(m:read_u16(0x5c72)<264 and m:read_u16(0x5c74)<66,'cursor geometry before hiding')
 saved={};scratch={};for _,r in ipairs(regs)do saved[r]=cpu.state[r].value end
 for i=0,4095 do scratch[i]=m:read_u8(0x3f000+i)end
 original_mode=m:read_u8(0x48be)
end
local function capture()
 savecontext()
 dump(string.format('%s/state-%02d.bin',output,index),app(),layout.size)
 if value('activity')>=2 and value('mode')~=0 then
  dump(string.format('%s/words-%02d.bin',output,index),base+symbols.words,layout.words_size)
 end
 if value('activity')==1 and value('mode')~=0 then
  dump(string.format('%s/hunt-%02d.bin',output,index),base+symbols.hunt,layout.hunt_size)
  dump(string.format('%s/cells-%02d.bin',output,index),m:read_u32(base+symbols.hunt+layout.hunt_cells),18*layout.cell_size)
 elseif dialog_cache and value('activity')<2 then
  if checks[index].vendor or checks[index].vendor_alpha then
   for i=0,3 do assert(m:read_u32(app()+layout.enemies+i*layout.enemy_size+layout.bitmap_offset)==0,'cache pointer retained while inactive')end
  else
   assert(m:read_u8(0x3eb8)==0,'borrowed dialog item count is not zero')
   dump(string.format('%s/cache-%02d.bin',output,index),0x3f10,576)
  end
 end
 -- At the firmware input-wait point the production incremental redraw has
 -- finished. Do not force a refresh: it could hide movement/erasure bugs.
 call(0xa018,{12},true);phase='hide';deadline=frame+300
end
local function checksatisfied()
 local spec=checks[index]
 if spec.vendor_alpha and m:read_u8(base+symbols.focused)~=0 then return false end
 if spec.vendor or spec.pool_empty then
  local count=0
  for i=0,19 do if m:read_u16(0x7e92+1504*i)~=0 then count=count+1 end end
  if spec.vendor then
   if m:read_u8(base+symbols.focused)~=0 or count<1 then return false end
   local vendor=nil
   for i=1,31 do local p=m:read_u32(0xe0a+4*i)
    if p>=0x400000 and p<0x800000 and m:read_u16(p+20)==0xa02a then vendor=m:read_u32(0x355e+4*i)end
   end
   -- Fresh MathFacts owns the one-region startup dialog in its A5+2E slot.
   if not vendor or m:read_u32(vendor+0x2e)~=0x7e92 then return false end
  elseif m:read_u8(base+symbols.focused)==0 or count~=0 then return false end
 end
 for k,v in pairs(spec.expect)do if value(k)~=v then return false end end
 if spec.word_beam then assert(value('beam_ms')>0,'word shot beam was not rendered')end
 for k,v in pairs(spec.word_expect or {})do
  local a=base+symbols.words+layout['words_'..k]
  local actual=(k=='matches'or k=='eaten')and m:read_u16(a)or m:read_u8(a)
  if actual~=v then return false end
 end
 if spec.min_active then
  local count=0;local p=app()+layout.enemies
  for i=0,value('lanes')-1 do
   if m:read_u8(p+i*layout.enemy_size+layout.enemy_active)~=0 then count=count+1 end
  end
  if count<spec.min_active then return false end
 end
 return true
end
local function nextcheck()
 if index>#checks then print('PASS BrainWise native checkpoints='..#checks);machine:exit();phase='done';return end
 local c=checks[index]
 if c.refresh then phase='refresh-ready';deadline=frame+900;return end
 if c.benchcase~=nil then phase='bench-ready';deadline=frame+900;return end
 if c.seed then m:write_u32(app()+layout.random,c.seed)end
 local keys=c.keys
 if c.word_prefix or c.word_finish or c.word_typo then
  keys={};local w=base+symbols.words;local e=w+layout.words_enemies;local chosen
  for i=0,2 do if m:read_u8(e+3*i+2)==1 then chosen=m:read_u8(e+3*i);break end end
  if not chosen then phase='word-ready';deadline=frame+900;return end
  if c.word_unique then assert(not word_seen[chosen],'word repeated within wave');word_seen[chosen]=true end
  local word=bytes(w+layout.words_pool+11*chosen,11):match('^[^%z]*')
  local typed=m:read_u8(w+layout.words_length)
  local text=c.word_typo and 'z' or c.word_prefix and word:sub(1,1)or word:sub(typed+1)
  for j=1,#text do keys[#keys+1]=text:sub(j,j):upper()end
 end
 if c.word_pick or c.word_wrong then
  keys={};local w=base+symbols.words;local matches=m:read_u16(w+layout.words_matches)
  local eaten=m:read_u16(w+layout.words_eaten);local cursor=m:read_u8(w+layout.words_cursor);local chosen
  for i=0,8 do if (eaten&(1<<i))==0 and ((matches&(1<<i))~=0)==(not not c.word_pick)then chosen=i;break end end
  assert(chosen,'no word hunt choice')
  local x,y=cursor%3,cursor//3
  while x~=chosen%3 do local right=x<chosen%3;keys[#keys+1]=right and 'Right'or'Left';x=x+(right and 1 or -1)end
  while y~=chosen//3 do local down=y<chosen//3;keys[#keys+1]=down and 'Down'or'Up';y=y+(down and 1 or -1)end
  keys[#keys+1]='Space'
 end
 if (c.hunt_pick or c.hunt_wrong)and m:read_u16(base+symbols.hunt+layout.hunt_chomp_ms)>0 then phase='hunt-ready';deadline=frame+900;return end
 if c.hunt_pick or c.hunt_wrong then
  keys={};local h=base+symbols.hunt;local cells=m:read_u32(h+layout.hunt_cells)
  local target=m:read_u16(h+layout.hunt_target);local cursor=m:read_u8(h+layout.hunt_cursor)
  local eaten=m:read_u32(h+layout.hunt_eaten);local chosen=nil
  for i=0,17 do
   local matches=m:read_u16(cells+i*layout.cell_size+24)==target
   if (eaten&(1<<i))==0 and matches==(not not c.hunt_pick) then chosen=i;break end
  end
  assert(chosen,'no selectable hunt cell')
  local x,y=cursor%6,cursor//6
  while x~=chosen%6 do local right=x<chosen%6;keys[#keys+1]=right and 'Right'or'Left';x=x+(right and 1 or -1)end
  while y~=chosen//6 do local down=y<chosen//6;keys[#keys+1]=down and 'Down'or'Up';y=y+(down and 1 or -1)end
  keys[#keys+1]='Space'
 end
 if c.answer then
  local chosen=nil
  for lane=0,value('lanes')-1 do
   if (c.lane==nil or c.lane==lane)and m:read_u8(app()+layout.enemies+lane*layout.enemy_size+layout.enemy_active)==1 then chosen=lane;break end
  end
  if not chosen then phase='answer-ready';deadline=frame+2400;return end
  keys={};local p=app()+layout.enemies+chosen*layout.enemy_size
  local answer=bytes(p+layout.enemy_answer,5):match('^[^%z]*')
  assert(#answer>0,'missing answer');for j=1,#answer do keys[#keys+1]=answer:sub(j,j)end
 end
 begin(keys,'check')
end
local release_frame
local measured,draw_start={},nil
local timing_tap=m:install_write_tap(0x3f100,0x3f101,'brainwise-render-timing',function(a,data,mask)
 if phase~='bench-running'then return end
 if data==0x10 then draw_start=machine.time:as_double()
 elseif data==0x11 then assert(draw_start,'missing begin marker');measured[#measured+1]=machine.time:as_double()-draw_start;draw_start=nil
 elseif data==0xffff then error('benchmark fixture failed')end
end)
emu.register_frame_done(function()
 if phase=='done'or phase=='failed'then return end
 local ok,err=pcall(function()
  frame=frame+1;assert(frame<deadline,'deadline '..phase..' check '..index..' PC '..string.format('%x',cpu.state.PC.value)..(app()and (' boss='..value('boss')..' hits='..value('hits')..' lives='..value('lives')..' typed='..m:read_u8(base+symbols.words+layout.words_length))or ''))
  local sig=lcd.refresh();stable=sig==last and (stable or 0)+1 or 1;last=sig
  if phase=='boot'then
   local waiting=cpu.state.PC.value==0x426758
   local bootstrap=boot<2 and cpu.state.PC.value>=0x423000 and cpu.state.PC.value<0x424000
   if (waiting or bootstrap)and stable>=3 then
    if boot==0 then boot=1;signature=sig;press('Y','boot');release_frame=frame
    elseif boot==1 and sig~=signature then boot=2;press('Enter','boot');release_frame=frame
    elseif boot==2 then boot=3;begin({'Applets','Home','Down','Enter'},'launch')end
   end
  elseif phase=='launch'then if app()then nextcheck()end
  elseif phase=='keys'then
   if qi>#queue and checks[index]and (checks[index].word_beam or checks[index].word_flash)then
    phase=nextphase;deadline=frame+900;return
   end
   -- Native debounce needs a press/release interval. Readiness and post-key
   -- completion are state predicates; these are bounded matrix pulse widths.
   if frame>=(release_frame or 0)+8 and cpu.state.PC.value==0x426758 then
    if qi>#queue then
     phase=nextphase
     -- Four naturally spawned lanes require nine game-clock seconds. The
     -- firmware clock and emulated video-frame cadence are not equivalent.
     deadline=frame+((checks[index]and checks[index].min_active)and 2400 or 900)
    else local after=nextphase;press(queue[qi],'keys');nextphase=after;qi=qi+1;release_frame=frame end
   end
  elseif phase=='release'then
   local ready=boot<3 or cpu.state.PC.value==0x426758 or (app()and value('activity')>=2)
   if frame>=release_frame+4 and ready then
    held:clear_value();held=nil;release_frame=frame
    phase=queue and 'keys'or nextphase;deadline=frame+2400
   end
  elseif phase=='refresh-ready'then
   if cpu.state.PC.value==0x426758 then
    savecontext()
    if dialog_cache then for i=0,575 do m:write_u8(0x3f10+i,0xa5)end end
    call(flash+symbols.ProcessMessage,{0x1b,0,0x3fd00},false)
    phase='refresh-return';deadline=frame+300
   end
  elseif phase=='refresh-return'and returned()then
   for i=0,4095 do m:write_u8(0x3f000+i,scratch[i])end
   for _,r in ipairs(regs)do cpu.state[r].value=saved[r]end
   phase='check';deadline=frame+300
  elseif phase=='word-ready'then
   for i=0,2 do if m:read_u8(base+symbols.words+layout.words_enemies+3*i+2)==1 then nextcheck();break end end
  elseif phase=='answer-ready'then
   local live=false;for lane=0,value('lanes')-1 do if m:read_u8(app()+layout.enemies+lane*layout.enemy_size+layout.enemy_active)==1 then live=true end end
   if live then nextcheck()end
  elseif phase=='hunt-ready'then
   if m:read_u16(base+symbols.hunt+layout.hunt_chomp_ms)==0 then nextcheck()end
  elseif phase=='bench-ready'then
   if cpu.state.PC.value==0x426758 then
    savecontext();measured={};draw_start=nil
    call(flash+symbols.bw_benchmark,{checks[index].benchcase,repeats},false)
    cpu.state.SR.value=0x2000
    phase='bench-running';deadline=frame+900
   end
  elseif phase=='bench-running'and returned()then
   assert(timing_tap and #measured==repeats,'incomplete benchmark timing')
   assert(m:read_u16(0x3f100)==2,'benchmark did not complete')
   dump(string.format('%s/state-%02d.bin',output,index),base+symbols.bench_game,layout.size)
   local f=assert(io.open(string.format('%s/timing-%02d.json',output,index),'w'))
   f:write(string.format('{"case":%d,"pllcr":%d,"pllfsr":%d,"seconds":[',checks[index].benchcase,m:read_u16(0xfffff200),m:read_u16(0xfffff202)))
   for j,t in ipairs(measured)do if j>1 then f:write(',')end;f:write(string.format('%.12f',t))end
   f:write(']}');f:close()
   assert(m:read_u16(0x5c72)<264 and m:read_u16(0x5c74)<66,'benchmark cursor geometry')
   call(0xa018,{12},true);phase='hide';deadline=frame+300
  elseif phase=='check'then
   -- ROM bitmap routines have shared state and must not be re-entered by
   -- the test refresh. Capture only after the foreground callback returned.
   if cpu.state.PC.value==0x426758 and checksatisfied()then capture()end
  elseif phase=='hide'and returned()then
   assert(m:read_u8(0x48be)==12,'cursor hide did not return hidden');samples={};previous=nil;phase='sample'
  elseif phase=='sample'then
   if previous~=sig then samples={}end;previous=sig;samples[#samples+1]=lcd.frame()
   if #samples==3 then
    lcd.save(string.format('%s/screen-%02d.lcd.json',output,index),samples)
    call(0xa018,{original_mode},true);phase='restore'
   end
  elseif phase=='restore'and returned()then
   assert(m:read_u8(0x48be)==original_mode,'cursor restore did not return original')
   for i=0,4095 do m:write_u8(0x3f000+i,scratch[i])end
   for _,r in ipairs(regs)do cpu.state[r].value=saved[r]end
   print('PASS BrainWise checkpoint '..index..' '..checks[index].name)
   index=index+1;queue=nil;nextcheck()
  end
 end)
 if not ok then
  if held then held:clear_value()end
  if app()then dump(output..'/failure-state.bin',app(),layout.size)end
  print('FAIL BrainWise '..tostring(err)..' focused='..tostring(base and m:read_u8(base+symbols.focused))..' dialog0='..m:read_u16(0x7e92)..' identity='..m:read_u16(0x3e86));
  dump(output..'/failure-ram.bin',0,0x80000); machine:exit();phase='failed'
 end
end)
