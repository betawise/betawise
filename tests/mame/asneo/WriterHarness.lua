-- Native-key writer acceptance, Neo 3.15. Only test code reads ROM globals.
local machine=manager.machine
local cpu=machine.devices[':maincpu'];local m=cpu.spaces.program
local lcd=dofile(lcd_module)
io.stdout:setvbuf('no')
local function bytes(a,n)local t={};for i=0,n-1 do t[#t+1]=string.char(m:read_u8(a+i))end;return table.concat(t)end
local function dump(name,a,n)local f=assert(io.open(output..'/'..name,'wb'));f:write(bytes(a,n));f:close()end
local function key(name)
 for row=0,15 do for _,f in pairs(machine.ioport.ports[':ROW'..row].fields)do
  if f.name:sub(1,#name+2)==name..' ['then return f end
 end end
 error('missing key '..name)
end
local function app()
 for i=1,31 do local p=m:read_u32(0xe0a+4*i)
  if p>=0x400000 and p<0x800000 and m:read_u16(p+20)==applet_id then
   return i,p,m:read_u32(0x355e+4*i)
  end
 end
end
local function state()
 local index,flash,a=app()
 if not a or a<0x1000 or a>=0x80000 then return end
 if stock then
  return a+0x12,0,0,0,index,flash,a
 end
 if m:read_u32(a+symbols.g_writer_magic)~=0x57524954 then return end
 local slot=m:read_u16(a+symbols.g_active_slot)
 assert(slot<8,'workspace index')
 return a+symbols.g_workspaces+96*slot,m:read_u16(a+symbols.g_mode),
  m:read_u32(a+symbols.g_error),m:read_u32(a+symbols.g_focus_count),index,flash,a
end
local frame,phase,start,index=0,'boot',0,1
local last,stable=nil,0
local held,queue,qindex,after,signature
local fixture_begin
local timing_tap,timing_start,timing_message,stack_tap,entry_sp,minimum_sp
local timings={}
local stack_guard
local character_layout_taps={}
local character_layout_calls={}
local edit_layout_calls={}
local edit_stage_tap
local edit_stages={}
local native_entry_tap
local native_return_taps={}
local native_active
local native_edits={}
local native_layout_tap
local native_layouts={}
local enter_taps={}
local enter_trace={}
local enter_scroll=false
local enter_counts={}
local boot_step=resume and 2 or 0
local private_launched=false
local function press(names,nextphase)
 if type(names)=='string'then names={names}end
 held={};for _,n in ipairs(names)do local f=key(n);f:set_value(1);held[#held+1]=f end
 after=nextphase;phase='release';start=frame
end
local function begin_keys(keys,nextphase)
 if nextphase=='check'and checks[index].fixture and not checks[index].fixture_done then fixture_begin(checks[index]);return end
 queue=keys;qindex=1;after=nextphase;phase=#queue>0 and 'keys' or nextphase;start=frame
end
local scratch,code,stack=0x3f000,0x3ff00,0x3fe00
local registers={'D0','D1','D2','D3','D4','D5','D6','D7','A0','A1','A2','A3','A4','A5','A6','SP','PC','SR'}
local saved,ram,mode,samples,sample_signature
local function cursor(n)
 m:write_u16(code,0xa018);m:write_u16(code+2,0x60fe)
 m:write_u32(stack,code+2);m:write_u32(stack+4,n)
 cpu.state.SR.value=0x2700;cpu.state.SP.value=stack;cpu.state.PC.value=code
end
local function returned()return cpu.state.PC.value==code+2 or cpu.state.PC.value==code+4 or cpu.state.PC.value==code+6 or cpu.state.PC.value==code+8 end
local fixture_saved,fixture_ram,fixture_ops,fixture_index,pressure_id,fixture_target,fixture_check,fixture_addresses,fixture_font
local layout_taps,layout_started,layout_elapsed
local layout_times={}
local function fixture_call()
 local op=fixture_ops[fixture_index]
 if op[4]=='seek' then
  local record=m:read_u32(0x34d2);assert(record~=0,'benchmark current file')
  m:write_u32(scratch+1104,m:read_u32(record+4))
 end
 layout_started=nil;layout_elapsed=nil
 if op.catalog_name then for i=1,#op.catalog_name do m:write_u8(scratch+511+i,op.catalog_name:byte(i))end;m:write_u8(scratch+512+#op.catalog_name,0)end
 if op.payload then for i=1,#op.payload do m:write_u8(scratch+511+i,op.payload:byte(i))end end
 if op.event then
  local e=op.event
  m:write_u32(scratch+1400,0xdeadbeef)
  if e.borrow_clobber then
   local _,_,_,_,_,flash=state()
   op[1]=flash+symbols.BorrowForegroundStorage;op[2]={scratch+1100}
  elseif e.owner_folder then
   local ai=app();e.native=0xa1c0;op[1]=e.native;op[2]={ai,0}
  elseif e.master_check then
   local word='secret';for i=1,#word do m:write_u8(scratch+63+i,word:byte(i))end;m:write_u8(scratch+64+#word,0)
   op[1]=0xa24c;op[2]={scratch+64}
  elseif e.provider_mask then
   local provider
   for ai=1,31 do local address=m:read_u32(0xe0a+4*ai);if address>=0x400000 and address<0x800000 and m:read_u16(address+20)==e.provider_mask then provider=ai;break end end
   assert(provider,'installed dictionary provider')
   e.native=e.disabled and 0xa264 or 0xa268;op[1]=e.native;op[2]={provider}
  elseif e.spell then
   local provider
   for ai=1,31 do local address=m:read_u32(0xe0a+4*ai);if address>=0x400000 and address<0x800000 and m:read_u16(address+20)==0xa005 then provider=ai;break end end
   assert(provider,'installed SpellCheck provider')
   local word=e.word or ''
   for i=1,#word do m:write_u8(scratch+63+i,word:byte(i))end;m:write_u8(scratch+64+#word,0)
   m:write_u32(scratch,#word);m:write_u32(scratch+4,scratch+64);m:write_u32(scratch+8,e.selector==2 and 4 or 1);m:write_u32(scratch+12,0);m:write_u32(scratch+16,scratch+1100)
   op[1]=0xa244;op[2]={provider,e.selector,scratch,scratch+1400}
  elseif e.manager then
   for i=1,#e.packet do m:write_u8(scratch+1099+i,e.packet:byte(i))end
   op[2]={scratch+1100,#e.packet,scratch+64,scratch+1400,1024}
  elseif e.command then
   op[2]={e.message,e.parameter or 0,scratch+1400}
  elseif e.settings then
   m:write_u16(scratch,e.flags or 0x29);m:write_u16(scratch+2,e.type);m:write_u16(scratch+4,e.id)
   m:write_u16(scratch+6,e.data and #e.data or 0);m:write_u32(scratch+8,e.data and scratch+64 or 0)
   if e.data then for i=1,#e.data do m:write_u8(scratch+63+i,e.data:byte(i))end end
  else
   m:write_u32(scratch,e.key and 2 or(e.input and #e.input or 0));m:write_u32(scratch+4,scratch+1100)
   m:write_u32(scratch+8,e.capacity or 0);m:write_u32(scratch+12,0);m:write_u32(scratch+16,scratch+64)
   if e.key then m:write_u16(scratch+1100,e.key)end
   if e.input then for i=1,#e.input do m:write_u8(scratch+1099+i,e.input:byte(i))end end
  end
 end
 if op[1]>0xffff then
  local _,_,_,_,_,_,base=state();assert(base,'foreground C fixture context')
  cpu.state.A5.value=base
  m:write_u16(code,0x4ef9);m:write_u32(code+2,op[1]);m:write_u16(code+6,0x60fe);m:write_u32(stack,code+6)
 else m:write_u16(code,op[1]);m:write_u16(code+2,0x60fe);m:write_u32(stack,code+2)end
 for i,v in ipairs(op[2])do m:write_u32(stack+4*i,v)end
 cpu.state.SR.value=op.event and op.event.spell and 0x2000 or 0x2700;cpu.state.SP.value=stack;cpu.state.PC.value=code
 phase='fixture_call';start=frame
end
fixture_begin=function(check)
 fixture_check=check;fixture_saved={};fixture_ram={}
 for _,r in ipairs(registers)do fixture_saved[r]=cpu.state[r].value end
 fixture_addresses={scratch,code,stack}
 scratch=cpu.state.SP.value-4096;code=scratch+3840;stack=scratch+3584
 assert(scratch>=0x7d800 and scratch+4096<=0x80000,'fixture stack outside file heap and applet RAM')
 for i=0,4095 do fixture_ram[i]=m:read_u8(scratch+i)end
 fixture_ops={};fixture_index=1
 local f=check.fixture;local ed,_,_,_,ai=state();local current=m:read_u16(ed)
 fixture_font=m:read_u32(ed+78)
 local folder=m:read_u32(0xfd2+8*ai);local count=m:read_u8(0xfd6+8*ai)
 local function add(op,args,expected,label)fixture_ops[#fixture_ops+1]={op,args,expected,label}end
 local function put(a,text)for i=1,#text do m:write_u8(a+i-1,text:byte(i))end;m:write_u8(a+#text,0)end
 -- Test-only initial state in disposable Neo 3.15 RAM, as in the native
 -- master-password syscall harness. Production uses only the public prompt.
 if f.master_password then assert(#f.master_password<=6);put(0x118a3,f.master_password)end
 local function measure_calls(addresses)
  -- Passive instruction-fetch taps, not patched code. Arm only after the
  -- chosen ROM routine is entered, ignoring prefetch before the trap.
  layout_taps={}
  for _,address in ipairs(addresses)do
   layout_taps[#layout_taps+1]=m:install_read_tap(address,address+1,'layout_entry_'..address,function()
    local op=fixture_ops and fixture_ops[fixture_index]
    if phase=='fixture_call'and op and op.measure==address and not layout_started and not layout_elapsed then
     layout_started=machine.time:as_double()
    end
   end)
  end
  layout_taps[#layout_taps+1]=m:install_read_tap(code+2,code+3,'layout_return',function()
   if phase=='fixture_call'and layout_started then
    layout_elapsed=1000*(machine.time:as_double()-layout_started);layout_started=nil
   end
  end)
 end
 if f.catalog then
  local total=f.catalog.total;assert(total>=9 and total<=127)
  if f.catalog.rename_slots then
   for id=1,8 do
    add(0xa1f0,{id,scratch+512,1},nil,'catalog-rename')
    fixture_ops[#fixture_ops].catalog_name=string.format('Catalog %03d end',id)
   end
  end
  for id=9,total do
   add(0xa1cc,{},nil)
   add(0xa1e8,{0,scratch+512,512,512},id,'catalog-create')
   fixture_ops[#fixture_ops].catalog_name=string.format('Catalog %03d end',id)
   add(0xa1f4,{id,0xff,0},0,'catalog-tag')
  end
 elseif f.prescroll then
  measure_calls({0x429102,0x4291be,0x42882c})
  add(0xa2c8,{ed,scratch+1100,1},0,'scan-init');fixture_ops[#fixture_ops].measure=0x429102
  add(0xa2cc,{scratch+1100,1,0,0,0,1,1,0,1,0},nil,'prescroll-step');fixture_ops[#fixture_ops].measure=0x4291be
  if not f.defer_redraw then add(0xa2c0,{ed,27,0,0,scratch+1400},1,'prescroll-redraw');fixture_ops[#fixture_ops].measure=0x42882c end
 elseif f.layout then
  measure_calls({0x428366,0x429818,0x4298ae})
  for trial=1,3 do
   add(0xa2c4,{ed},0,'refresh');fixture_ops[#fixture_ops].measure=0x428366
   add(0xa2c8,{ed,scratch+1100,0},0)
   add(0xa2d8,{scratch+1100,1},0,'seek');fixture_ops[#fixture_ops].measure=0x429818
   add(0xa2dc,{ed,0,0,0,0,1},0,'font-reflow');fixture_ops[#fixture_ops].measure=0x4298ae
  end
 elseif f.transport then
  local _,_,_,_,_,flash=state()
  for _,event in ipairs(f.transport)do
   local op={event.native or flash+symbols.ProcessMessage,event.args or {event.message,event.null and 0 or scratch,scratch+1400}}
   op.event=event;fixture_ops[#fixture_ops+1]=op
  end
 elseif f.clipboard~=nil then
  put(scratch+512,f.clipboard)
  add(0xa20c,{scratch+512,#f.clipboard,f.clipboard_format or 1},#f.clipboard)
 elseif f.pressure then
  add(0xa1cc,{},nil)
  put(scratch+512,'Writer pressure')
  put(scratch+700,f.pressure_clipboard or 'clipboard keeps')
  local length=#(f.pressure_clipboard or 'clipboard keeps');add(0xa20c,{scratch+700,length,1},length)
  add(0xa1cc,{},nil)
  add(0xa1ac,{},nil,'free')
 elseif f.release_pressure then
  assert(pressure_id,'pressure allocation missing');add(0xa1ec,{pressure_id},0)
 else
  local tags={0x2d,0x2c,4,15,14,10,1,39};local target
  if f.clear_passwords then
   m:write_u8(scratch+900,0)
   for j=0,count-1 do add(0xa1dc,{m:read_u16(folder+j*72+68),scratch+900,0},nil)end
  end
  for j=0,count-1 do if m:read_u16(folder+j*72+70)==tags[f.slot]then target=m:read_u16(folder+j*72+68)end end
  assert(target and target~=current,'fixtures only replace an inactive workspace')
  fixture_target=target
  add(0xa1c8,{target,0},target);add(0xa1a0,{},target)
  for offset=1,#f.text,512 do
   local part=f.text:sub(offset,offset+511)
   add(0xa198,{target,scratch+512,#part,1},#part)
   fixture_ops[#fixture_ops].payload=part
  end
  if f.password then put(scratch+800,f.password);add(0xa1dc,{target,scratch+800,0},target)end
  if f.protection then add(0xa258,{1},nil)end
 end
 -- FileOpen's <25 KiB fallback would itself discard recovery metadata.
 -- A closed cached file remains logically current through the native fallback.
 if not f.pressure and not f.transport and not f.layout and not f.prescroll and f.clipboard==nil then add(0xa1c8,{current,0},current)end
 fixture_call()
end
local function capture()
 local check=checks[index]
 local ed,ui,err,focus,ai,flash,a=state();assert(ed,'writer state missing')
 if check.mode~=nil then assert(ui==check.mode,'wrong UI mode '..ui)end
 if check.error~=nil then assert(err==check.error,'wrong operation status '..err)end
 if check.document_font or check.family_picker then dump(string.format('global-font-%02d.bin',index),0x5c7a,20)end
 if check.word_menu then
  assert(m:read_u8(0x48be)==(legacy_rom and check.word_menu.field and 15 or 12),'word menu cursor mode')
  assert(m:read_u8(a+symbols.menu_rows)==check.word_menu.body_rows,'word menu row count')
  if check.word_menu.items then
   assert(m:read_u16(a+symbols.choice)==check.word_menu.selected,'word menu selection')
   assert(m:read_u16(a+symbols.choice_count)==#check.word_menu.items,'word menu count')
   assert(m:read_u8(a+symbols.menu_columns)==check.word_menu.columns,'word menu columns')
   local cache=m:read_u32(a+symbols.word_scratch)
   assert(cache==(legacy_rom and 0x3ed6 or 0x3f10),'word cache outside borrowed span')
   local kind=m:read_u8(a+symbols.cache_kind)
   assert(kind==(check.word_phase==7 and 1 or 2),'wrong cache kind')
   assert(m:read_u8(legacy_rom and 0x3e7e or 0x3eb8)==0,'borrowed cache left ordinary dialog items active')
   if kind==2 then dump(string.format('packed-words-%02d.bin',index),cache,896)end
  end
 end
 if not stock and ui~=12 then
  assert(m:read_u8(a+symbols.cache_kind)==0 and m:read_u32(a+symbols.word_scratch)==0,'inactive word cache retained')
 end
 if check.catalog then assert(m:read_u16(a+symbols.g_list_count)==check.catalog.count,'catalog count');assert(m:read_u16(a+symbols.g_list_choice)==check.catalog.choice,'catalog selection')end
 if check.font_height then assert(m:read_u8(m:read_u32(ed+78))==check.font_height,'selected font height')end
 if check.family_picker then
  local fp=a+symbols.g_font_picker;local handle=m:read_u16(fp)
  local id=handle==32 and 0x10000 or 0
  if handle>0 and handle<32 then id=m:read_u16(m:read_u32(0xe0a+4*handle)+20)end
  assert(id==check.family_picker.id,'picker provider identity '..id)
  assert(m:read_u8(fp+4)==check.family_picker.target,'picker target line count')
 end
 if check.document_font then
  for face=0,3 do
   local p=m:read_u32(ed+78+4*face);assert(p>=0x1000 and p<0x800000,'font descriptor bounds')
   local prefix=string.format('font-%d-%02d',face,index)
   dump(prefix..'.bin',p,16)
   local h,w,stride=m:read_u8(p),m:read_u8(p+1),m:read_u8(p+2)
   local wp,op,bp=m:read_u32(p+4),m:read_u32(p+8),m:read_u32(p+12)
   if wp~=0 then dump(prefix..'-widths.bin',wp,256)end
   if op~=0 then dump(prefix..'-offsets.bin',op,512)end
   local extent=0
   for c=0,255 do
    local width=wp~=0 and m:read_u8(wp+c)or w
    local offset=op~=0 and m:read_u16(op+2*c)or c*stride
    extent=math.max(extent,offset+width*((h+7)//8))
   end
   assert(extent<=32768,'font pixel extent');dump(prefix..'-pixels.bin',bp,extent)
  end
 end
 if check.fallbacks then local _,_,_,_,_,_,base=state();assert(m:read_u32(base+symbols.g_paste_fallback)==check.fallbacks,'paste fallback count')end
 if check.prescrolls then local _,_,_,_,_,_,base=state();assert(m:read_u32(base+symbols.g_prescroll_count)==check.prescrolls,'prescroll count')end
 if check.focus_min then assert(focus>=check.focus_min,'missing native focus cycle')end
 if stack_guard then assert(bytes(0x7d800,512)==stack_guard,'reserved stack guard changed')end
 local folder=m:read_u32(0xfd2+8*ai);local count=m:read_u8(0xfd6+8*ai)
 assert(count<=127 and folder>=0x1000 and folder+count*72<0x80000,'folder bounds')
 local rec=m:read_u32(0x34d2)
 if rec==0 then
  for j=0,count-1 do local r=folder+j*72
   if m:read_u16(r+68)==m:read_u16(ed)and(m:read_u32(r+32)&2)~=0 then rec=r end
  end
 end
 assert(rec>=0x1000 and rec+72<0x80000,'current record or native fallback')
 if check.ui_cursor then
  assert(ui~=0,'dialog cursor requires a dialog')
  assert(m:read_u16(0x5c72)==check.ui_cursor[1] and m:read_u16(0x5c74)==check.ui_cursor[2],'dialog caret geometry')
 end
 if ui==0 and not check.usb and not check.native_dialog then
  assert(m:read_u16(ed)==m:read_u16(rec+68),'editor/current file identity')
  assert(m:read_u16(ed+18)==264 and m:read_u16(ed+22)==66,'native full-screen legacy viewport')
  local x,y=m:read_u16(ed+60),m:read_u16(ed+62)
  assert(x<264 and y<64,'cursor geometry')
  assert(m:read_u16(0x5c72)==x and m:read_u16(0x5c74)==y,string.format('hardware caret geometry editor=%d,%d hardware=%d,%d',x,y,m:read_u16(0x5c72),m:read_u16(0x5c74)))
  if check.cursor then assert(x==check.cursor[1]and y==check.cursor[2],string.format('expected caret pixel position %d,%d actual %d,%d',check.cursor[1],check.cursor[2],x,y))end
  if check.selection then assert(m:read_u16(ed+54)~=0,'native selection absent')end
  local first,lastgap=m:read_u32(ed+40),m:read_u32(ed+44)
  assert(first<=lastgap and lastgap<=m:read_u32(rec+4),'native gap bounds')
  for p=first,lastgap-1 do assert(m:read_u8(m:read_u32(rec)+p)==0xa7,'native gap sentinel')end
 end
 dump(string.format('editor-%02d.bin',index),ed,94)
 if symbols.g_history then dump(string.format('history-%02d.bin',index),a+symbols.g_history,32)end
 if symbols.g_perf then dump(string.format('perf-%02d.bin',index),a+symbols.g_perf,30)end
 dump(string.format('current-%02d.bin',index),rec,72)
 dump(string.format('table-%02d.bin',index),folder,count*72)
 for j=0,count-1 do
  local r=folder+j*72;local n=m:read_u32(r+4);assert(n<=160000,'file bound')
  dump(string.format('file-%02d-%02d.bin',index,j+1),m:read_u32(r),n)
  local extent=math.max(n,m:read_u32(r+8));assert(extent<=m:read_u32(r+12),'retained extent bounds')
  if extent>n then dump(string.format('retained-%02d-%02d.bin',index,j+1),m:read_u32(r),extent)end
 end
 local clip=m:read_u32(0x34da);assert(clip>=0x1000 and clip+72<0x80000,'clipboard record')
 dump(string.format('clipboard-info-%02d.bin',index),clip,72)
 dump(string.format('clipboard-format-%02d.bin',index),0x3dfb,1)
 local clip_length=m:read_u32(clip+4);assert(clip_length<=160000,'clipboard bound')
 dump(string.format('clipboard-%02d.bin',index),m:read_u32(clip),clip_length)
 if applet_id~=0xa000 then
  local other
  for i=1,31 do local h=m:read_u32(0xe0a+4*i)
   if h>=0x400000 and h<0x800000 and m:read_u16(h+20)==0xa000 then other=i end
  end
  assert(other and other~=ai,'private build must coexist with stock AlphaWord')
  local first=m:read_u32(0xfd2+8*other);local n=m:read_u8(0xfd6+8*other)
  dump(string.format('other-table-%02d.bin',index),first,n*72)
  for j=0,n-1 do local r=first+j*72;dump(string.format('other-file-%02d-%02d.bin',index,j+1),m:read_u32(r),m:read_u32(r+4))end
 end
 local f=assert(io.open(string.format('%s/state-%02d.json',output,index),'w'))
 f:write(string.format('{"mode":%d,"error":%d,"focus":%d,"file_count":%d,"ram_base":%d,"flash":%d}',ui,err,focus,count,a,flash));f:close()
 saved={};ram={};for _,r in ipairs(registers)do saved[r]=cpu.state[r].value end
 for i=0,4095 do ram[i]=m:read_u8(scratch+i)end
 mode=m:read_u8(0x48be);cursor(12);phase='hide';start=frame
end
local failed=false
emu.register_frame_done(function()
 if failed then return end
 local ok,err=pcall(function()
  frame=frame+1
  if frame%300==0 then print('STATE',phase,boot_step,frame,string.format('%x',cpu.state.PC.value))end

  assert(frame<36000,'overall deadline')
  local sig=lcd.refresh();stable=sig==last and stable+1 or 1;last=sig
  local waiting=cpu.state.PC.value==0x426758
  if legacy_rom then
   -- The older dispatcher can be idle outside its keyboard scan. An ended
   -- applet callback is an explicit readiness predicate there.
   local _,_,_,_,_,_,a=state()
   waiting=(a and m:read_u16(a+symbols.g_event_phase)==0) or
           (cpu.state.PC.value>=0x5d2400 and cpu.state.PC.value<0x5d2b00)
  end
  if phase=='boot'then
   assert(frame-start<2400,'boot deadline')
   -- Fresh-RAM confirmation polls ScanKeyboard before the foreground event
   -- loop exists. Recognize that ROM input path, not a fixed boot delay.
   local bootstrap=boot_step<2 and cpu.state.PC.value>=0x423000 and cpu.state.PC.value<0x424000
   if (waiting or bootstrap) and stable>=3 then
    if boot_step==0 then signature=sig;boot_step=1;press('Y','boot')
    elseif boot_step==1 and sig~=signature then boot_step=2;press('Enter','boot')
    elseif boot_step==2 then
     local ed=state()
     if applet_id~=0xa000 and not private_launched then
      private_launched=true
      local initial=initialize_legacy_font and {{'Left Ctrl','Left Alt','Command','F'},'Home','End','Enter','Applets','Home','Down','Enter'} or {'Applets','Home','Down','Enter'}
      begin_keys(initial,'boot')
     elseif ed and m:read_u16(ed)~=0 then
      if not native_layout_tap then
       native_layout_tap=m:install_read_tap(0x42b5d0,0x42b5d1,'writer_native_layout_mode',function()
        if phase=='fixture_call'or phase=='hide'or phase=='sample'or phase=='restore'then return end
        local sp=cpu.state.SP.value
        local ed,_,_,_,_,_,a=state()
        local top=m:read_u32(sp)
        local full,caller
        -- M68000 absolute JSR fetches the target before pushing its return;
        -- BSR entry fetches see the pushed return. Verify the owned descriptor
        -- before interpreting either observed stack shape; ignore other editors.
        if top==ed then full=m:read_u32(sp+4);caller=cpu.state.PC.value
        elseif m:read_u32(sp+4)==ed then full=m:read_u32(sp+8);caller=top
        else return end
        assert(full==0 or full==1,'unknown native layout argument')
        native_layouts[#native_layouts+1]={check=index,full=full,caller=caller,
         stage=not stock and symbols.g_edit_stage and m:read_u16(a+symbols.g_edit_stage)or 0,
         message=not stock and(m:read_u16(a+symbols.g_event_phase)==1 and m:read_u32(a+symbols.g_event_message)or 0)or(native_active and native_active.message or 0),
         param=not stock and m:read_u32(a+symbols.g_perf+24)or(native_active and native_active.param or 0)}
       end)
      end
      if #enter_taps==0 then
       for _,address in ipairs({0x429090,0x4290da,0x4290e8,0x4290f2,0x42b5d0,0x42bec4,0x42d58a,0x42beb2,0x42d63c,0x42d660,0x42d71c})do
        enter_taps[#enter_taps+1]=m:install_read_tap(address,address+1,'writer_enter_point_'..address,function()
         if native_active and native_active.message==32 and native_active.param==13 then
          if address==0x42d58a then enter_scroll=true elseif address==0x42beb2 then enter_scroll=false end
          enter_trace[#enter_trace+1]={check=index,address=address,time=1000*machine.time:as_double(),caret=m:read_u32(state()+36),viewport=m:read_u32(state()+24)}
         end
        end)
       end
      end
      if not enter_counts.taps then
       enter_counts.taps={}
       for _,address in ipairs({0x42c2a4,0x42c120})do
        enter_counts.taps[#enter_counts.taps+1]=m:install_read_tap(address,address+1,'writer_enter_scan_'..address,function()
         if enter_scroll and native_active and native_active.message==32 and native_active.param==13 then
          local ret=m:read_u32(cpu.state.SP.value)
          -- Reject speculative prefetch into the adjacent helper after RTS.
          if address==0x42c2a4 and ret~=0x42d622 and ret~=0x42d686 and ret~=0x42d6f8 then return end
          if address==0x42c120 and ret~=0x42d6ce then return end
          local t=enter_counts[address]or{count=0,first=1000*machine.time:as_double()}
          t.count=t.count+1;t.last=1000*machine.time:as_double();enter_counts[address]=t
         end
        end)
       end
      end
      if not native_entry_tap then
       native_entry_tap=m:install_read_tap(0x42882c,0x42882d,'writer_native_edit_entry',function()
        if phase=='fixture_call'or phase=='hide'or phase=='sample'or phase=='restore'then return end
        local sp=cpu.state.SP.value
        local message=m:read_u32(sp+8);if message~=32 and message~=33 then return end
        local ret=m:read_u32(sp)
        native_active={check=index,message=message,param=m:read_u32(sp+12),time=machine.time:as_double(),sp=sp,ret=ret};enter_scroll=false
        if not native_return_taps[ret]then
         native_return_taps[ret]=m:install_read_tap(ret,ret+1,'writer_native_edit_return_'..ret,function()
          local t=native_active
          if t and t.ret==ret and cpu.state.SP.value>=t.sp then
           native_edits[#native_edits+1]={check=t.check,message=t.message,param=t.param,milliseconds=1000*(machine.time:as_double()-t.time)}
           native_active=nil
          end
         end)
        end
       end)
      end
      if not stock and not timing_tap then
       local _,_,_,_,_,_,a=state()
       if measure_stack then
        local t={};for offset=0,511 do local value=(offset*17+0x5a)&255;m:write_u8(0x7d800+offset,value);t[#t+1]=string.char(value)end
        stack_guard=table.concat(t)
       end
       if measure_stack then stack_tap=m:install_write_tap(0x7c000,0x7ffff,'writer_callback_stack',function()
        if timing_start and phase~='fixture_call'and phase~='hide'and phase~='sample'and phase~='restore'then
         minimum_sp=math.min(minimum_sp,cpu.state.SP.value)
        end
       end)end
       -- Observe public full-layout entry points without changing guest execution.
       for _,address in ipairs({0x428366,0x429818,0x4298ae})do
        character_layout_taps[#character_layout_taps+1]=m:install_read_tap(address,address+1,'writer_character_layout_'..address,function()
         local message=m:read_u32(a+symbols.g_event_message)
         if m:read_u16(a+symbols.g_event_phase)==1 and m:read_u16(a+symbols.g_perf+28)==1 and(message==32 or message==33)then
          edit_layout_calls[#edit_layout_calls+1]={check=index,address=address,message=message,stage=m:read_u16(a+symbols.g_edit_stage)}
         end
         if m:read_u16(a+symbols.g_event_phase)==1 and m:read_u32(a+symbols.g_event_message)==32 then
          character_layout_calls[#character_layout_calls+1]={check=index,address=address}
         end
        end)
       end
       if symbols.g_edit_stage then
        edit_stage_tap=m:install_write_tap(a+symbols.g_edit_stage,a+symbols.g_edit_stage+1,'writer_edit_stage',function(_,data,mask)
         if mask~=0 then edit_stages[#edit_stages+1]={check=index,stage=data,param=m:read_u32(a+symbols.g_perf+24),time=1000*machine.time:as_double()}end
        end)
       end
       timing_tap=m:install_write_tap(a+symbols.g_event_phase,a+symbols.g_event_phase+1,'writer_callback_time',function(_,data,mask)
        if mask~=0 then
         if data==1 then timing_start=machine.time:as_double();timing_message=m:read_u32(a+symbols.g_event_message);entry_sp=cpu.state.SP.value;minimum_sp=entry_sp
         elseif data==0 and timing_start then timings[#timings+1]={index,timing_message,1000*(machine.time:as_double()-timing_start),entry_sp-minimum_sp,entry_sp,minimum_sp};timing_start=nil end
        end
       end)
      end
      -- Use the foreground applet's actual picker to select the font fixture.
      -- Resumed sessions retain their existing preference without reselection.
      begin_keys(font_setup_keys,'ready')
     end
    end
   end
  elseif phase=='keys'then
   assert(frame-start<900,'key deadline')
   if waiting and stable>=2 and frame-start>=8 then
    if qindex>#queue then phase=after;start=frame
    else local nextphase=after;press(queue[qindex],'keys');after=nextphase;qindex=qindex+1 end
   end
  elseif phase=='release'and frame-start>=(legacy_rom and 16 or 4) then
   for _,f in ipairs(held)do f:clear_value()end
   -- A queued sequence returns to keys; boot single presses return to boot.
   phase=queue and qindex<=#queue+1 and 'keys' or after
   if phase=='keys'and qindex>#queue then phase=after;queue=nil end
   start=frame;stable=0;last=nil
  elseif phase=='ready'then
   assert(frame-start<900,'editor ready deadline')
   local ed=state()
   if waiting and stable>=3 and ed and m:read_u8(m:read_u32(ed+78))==font_height then
    begin_keys(checks[index].keys,'check')
   end
  elseif phase=='check'then
   assert(frame-start<1200,'checkpoint deadline '..index)
   local _,ui=state()
   local _,_,_,_,_,_,base=state()
   local word_ready=not checks[index].word_phase or(base and m:read_u16(base+symbols.word_tool_phase)==checks[index].word_phase)
   if waiting and stable>=3 and frame-start>=8 and word_ready and (checks[index].mode==nil or ui==checks[index].mode) then capture()end
  elseif phase=='fixture_call'then
   assert(frame-start<1200,'fixture call deadline')
   if returned()then
    local op=fixture_ops[fixture_index];local result=cpu.state.D0.value
    if op[4]=='prescroll-step'then
     local pos=scratch+1100;local y=m:read_u16(pos+10)
     assert(result>0,'prescroll hit EOF')
     op.steps=(op.steps or 0)+1;assert(op.steps<512,'prescroll scan deadline')
     if y==0 then fixture_index=fixture_index-1
     else
      assert(m:read_u16(pos+8)==0,'prescroll must stop at a visual line start')
      local ed=state();local cy=m:read_u16(ed+62);assert(y<=cy,'prescroll would move caret above view')
      m:write_u32(ed+24,m:read_u32(pos+4));m:write_u16(ed+32,m:read_u16(pos+12));m:write_u16(ed+34,m:read_u16(pos+14));m:write_u16(ed+62,cy-y)
      print('PRESCROLL',op.steps,m:read_u32(pos+4),y)
     end
    end
    if op.measure then
     assert(layout_elapsed and layout_elapsed>0,'missing passive layout timing')
     layout_times[#layout_times+1]={check=index,operation=op[4],milliseconds=layout_elapsed}
     local log=assert(io.open(output..'/layout-times.json','w'))
     log:write('[')
     for i,t in ipairs(layout_times)do
      if i>1 then log:write(',')end
      log:write(string.format('{"check":%d,"operation":"%s","milliseconds":%.6f}',t.check,t.operation,t.milliseconds))
     end
     log:write(']');log:close()
    end
    if op.event then
     local e=op.event;local reply=m:read_u32(scratch+1400)
     local _,_,_,_,_,_,base=state()
     local record=assert(io.open(string.format('%s/callback-%02d-%02d.json',output,index,fixture_index),'w'))
     record:write(string.format('{"message":%d,"reply":%d,"phase":%d,"usb_connected":%d,"native_helper":%s}',
      e.message or e.native or e.selector or 0,reply,m:read_u8(base+symbols.g_transfer+2),m:read_u16(base+symbols.g_usb_connected),e.native and 'true'or'false'));record:close()
     if not e.native and not e.null and not e.borrow_clobber then dump(string.format('request-%02d-%02d.bin',index,fixture_index),scratch,e.settings and 12 or 20)end
     if e.borrow_clobber then
      assert(m:read_u32(scratch+1100)==896,'borrowed capacity')
      local p=result;assert(p==(legacy_rom and 0x3ed6 or 0x3f10),'borrowed pointer')
      for offset=0,895 do m:write_u8(p+offset,(offset*19+0xa5)&255)end
     elseif e.spell then
      assert(reply==e.reply,'provider reply')
      if e.selector==2 then
       assert(m:read_u32(scratch+12)==4,'suggestion pointer size')
       local p=m:read_u32(scratch+1100);assert(p>=0x1000 and p<0x800000,'suggestion pointer')
       local list='';for i=0,2047 do local c=m:read_u8(p+i);if c==0 then break end;list=list..string.char(c)end
       assert(#list<2047,'bounded suggestions');print('NATIVE SUGGESTIONS',string.format('%q',list))
      elseif e.selector==4 or e.selector==5 or e.selector==6 then assert(m:read_u32(scratch+12)==0,'provider setter length')
      else assert(m:read_u32(scratch+12)==1 and m:read_u8(scratch+1100)==e.value,'provider result byte')end
     elseif e.manager then
      local response=bytes(scratch+64,reply)
      dump(string.format('manager-%02d-%02d.bin',index,fixture_index),scratch+64,reply)
      if e.no_response then assert(reply==0,'partial block must not acknowledge early')
      else
       assert(reply>=8,'missing updater response')
       local sum=0;for j=1,7 do sum=(sum+response:byte(j))&255 end
       assert(response:byte(8)==sum,'updater header checksum')
       assert(response:byte(1)==e.status,string.format('updater status %x expected %x',response:byte(1),e.status))
       if e.argument then assert(m:read_u32(scratch+65)==e.argument,'updater response count')end
       if e.attributes then
        assert(reply==48,'native attribute record length')
        local a=e.attributes
        if a.name then assert(response:sub(9,24):match('^[^%z]*')==a.name,'attribute name')end
        if a.password then assert(response:sub(25,31):match('^[^%z]*')==a.password,'attribute password')end
        if a.reserved then assert(m:read_u32(scratch+64+8+24)==a.reserved,'attribute reservation')end
        if a.tag then assert(m:read_u16(scratch+64+8+36)==a.tag,'attribute tag')end
       end
       if e.payload then
        assert(response:sub(9)==e.payload,'updater content bytes')
        local checksum=0;for j=1,#e.payload do checksum=(checksum+e.payload:byte(j))&65535 end
        assert(m:read_u16(scratch+69)==checksum,'updater payload checksum')
       end
       if e.resources then
        local payload=response:sub(9);local checksum=0
        for j=1,#payload do checksum=(checksum+payload:byte(j))&65535 end
        assert(m:read_u16(scratch+69)==checksum,'settings stream checksum')
        local found={};local pos=1
        while pos+5<=#payload do
         local typ,id,n=string.unpack('>I2I2I2',payload,pos)
         assert(pos+5+n<=#payload,'settings resource bounds')
         if typ==0 then break end
         found[id]=payload:sub(pos+6,pos+5+n);pos=pos+6+((n+1)&~1)
        end
        for id,wanted in pairs(e.resources)do assert(found[tonumber(id)]==wanted,'serialized setting '..id)end
       end
      end
      dump(string.format('manager-%02d-%02d.bin',index,fixture_index),scratch+64,reply)
     elseif e.expected_low_byte~=nil then assert((result&255)==e.expected_low_byte,'public idle-sleep policy')
     elseif e.reply then assert(reply==e.reply,string.format('transport reply %x expected %x event %d',reply,e.reply,fixture_index))end
     local _,_,_,_,_,_,a=state()
     if e.phase then assert(m:read_u8(a+symbols.g_transfer+2)==e.phase,'transfer phase')end
     if e.manager or e.native or e.command or e.spell or e.borrow_clobber then
      -- Native updater helpers use a separate five-argument buffer ABI.
     elseif e.settings then
      if e.expected then assert(bytes(m:read_u32(scratch+8),m:read_u16(scratch+6))==e.expected,'settings bytes')end
     else
      local n=m:read_u32(scratch+12);assert(n<=(e.capacity or 0),'output exceeds capacity')
      if e.output then assert(bytes(scratch+64,n)==e.output,'converted export bytes')end
      if e.collect then
       e.collected=(e.collected or '')..bytes(scratch+64,n)
       assert(e.collect:sub(1,#e.collected)==e.collected,'Send exported non-source bytes')
       local phase=m:read_u8(a+symbols.g_transfer+2)
       if phase==1 then
        local _,_,_,_,_,flash=state()
        local next_event={message=0x30007,reply=6,capacity=e.capacity,collect=e.collect,collected=e.collected,drains=(e.drains or 0)+1}
        assert(next_event.drains<256,'bounded Send drain')
        local next_op={flash+symbols.ProcessMessage,{0x30007,scratch,scratch+1400}};next_op.event=next_event
        table.insert(fixture_ops,fixture_index+1,next_op)
       else assert(phase==5 and e.collected==e.collect,'complete live-source Send')end
      end
      dump(string.format('transfer-%02d-%02d.bin',index,fixture_index),scratch+64,n)
     end
     print('PASS transfer callback',index,fixture_index,string.format('%x',e.message or e.native or e.selector or 0),reply)
    end
    local ed=state();local font=m:read_u32(ed+78)
    if not fixture_check.fixture.font_change then assert(font==fixture_font,'fixture changed active editor font')end
    if fixture_check.fixture.pressure then
     local _,_,_,_,ai=state();local first=m:read_u32(0xfd2+8*ai)
     print('PRESSURE API',string.format('%x',op[1]),result,'current',string.format('%x',m:read_u32(0x34d2)),
      'saved1',m:read_u32(first+8),'saved2',m:read_u32(first+72+8),'clip',m:read_u32(m:read_u32(0x34da)+4))
    end
    if op[3]~=nil then assert(result==op[3],'fixture API result')end
    if op[4]=='free'then
     assert(result>8192,'pressure fixture needs initial free space')
     local capacity=((result-1024)//512)*512
     table.insert(fixture_ops,fixture_index+1,{0xa1e8,{0,scratch+512,capacity,capacity},nil,'pressure'})
    elseif op[4]=='pressure'then
     assert(result>0 and result<128,'pressure file creation');pressure_id=result
     if fixture_check.fixture.pressure_hidden then table.insert(fixture_ops,fixture_index+1,{0xa1f4,{pressure_id,0x7e,0},0,'pressure-internal-tag'})end
    end
    fixture_index=fixture_index+1
    if fixture_index<=#fixture_ops then fixture_call()
    else
     for i=0,4095 do m:write_u8(scratch+i,fixture_ram[i])end
     for _,r in ipairs(registers)do cpu.state[r].value=fixture_saved[r]end
     scratch,code,stack=table.unpack(fixture_addresses)
     fixture_check.fixture_done=true;begin_keys(fixture_check.keys,'check')
    end
   end
  elseif phase=='hide'and returned()then
   assert(m:read_u8(0x48be)==12,'cursor hide return');samples={};sample_signature=nil;phase='sample'
  elseif phase=='sample'then
   if sample_signature and sig~=sample_signature then samples={}end
   sample_signature=sig;samples[#samples+1]=lcd.frame()
   if #samples==3 then lcd.save(string.format('%s/checkpoint-%02d.lcd.json',output,index),samples);cursor(mode);phase='restore'end
  elseif phase=='restore'and returned()then
   assert(m:read_u8(0x48be)==mode,'cursor restore return')
   for i=0,4095 do m:write_u8(scratch+i,ram[i])end
   for _,r in ipairs(registers)do cpu.state[r].value=saved[r]end
   print('PASS writer checkpoint '..index..' '..checks[index].name)
   index=index+1
   if index>#checks then
    local f=assert(io.open(output..'/callback-times.json','w'));f:write('[')
    for i,t in ipairs(timings)do if i>1 then f:write(',')end;f:write(string.format('{"check":%d,"message":%d,"milliseconds":%.6f,"observed_stack_bytes":%d,"entry_sp":%d,"minimum_sp":%d}',table.unpack(t)))end
    f:write(']');f:close()
    local counts=assert(io.open(output..'/character-layout-calls.json','w'));counts:write('[')
    for i,t in ipairs(character_layout_calls)do if i>1 then counts:write(',')end;counts:write(string.format('{"check":%d,"address":%d}',t.check,t.address))end
    counts:write(']');counts:close()
    local stages=assert(io.open(output..'/edit-stages.json','w'));stages:write('[')
    for i,t in ipairs(edit_stages)do if i>1 then stages:write(',')end;stages:write(string.format('{"check":%d,"stage":%d,"param":%d,"time":%.6f}',t.check,t.stage,t.param,t.time))end
    stages:write(']');stages:close()
    local native=assert(io.open(output..'/native-edits.json','w'));native:write('[')
    for i,t in ipairs(native_edits)do if i>1 then native:write(',')end;native:write(string.format('{"check":%d,"message":%d,"param":%d,"milliseconds":%.6f}',t.check,t.message,t.param,t.milliseconds))end
    native:write(']');native:close()
    local layouts=assert(io.open(output..'/native-layout-modes.json','w'));layouts:write('[')
    for i,t in ipairs(native_layouts)do if i>1 then layouts:write(',')end;layouts:write(string.format('{"check":%d,"full":%d,"caller":%d,"stage":%d,"message":%d,"param":%d}',t.check,t.full,t.caller,t.stage,t.message,t.param))end
    layouts:write(']');layouts:close()
    local enter=assert(io.open(output..'/enter-trace.json','w'));enter:write('[')
    for i,t in ipairs(enter_trace)do if i>1 then enter:write(',')end;enter:write(string.format('{"check":%d,"address":%d,"time":%.6f,"caret":%d,"viewport":%d}',t.check,t.address,t.time,t.caret,t.viewport))end
    enter:write(']');enter:close()
    local scans=assert(io.open(output..'/enter-scan-counts.json','w'));scans:write('[')
    local sep='';for _,address in ipairs({0x42c2a4,0x42c120})do local t=enter_counts[address];if t then scans:write(sep..string.format('{"address":%d,"count":%d,"first":%.6f,"last":%.6f}',address,t.count,t.first,t.last));sep=','end end
    scans:write(']');scans:close()
    local edits=assert(io.open(output..'/edit-layout-calls.json','w'));edits:write('[')
    for i,t in ipairs(edit_layout_calls)do if i>1 then edits:write(',')end;edits:write(string.format('{"check":%d,"address":%d,"message":%d,"stage":%d}',t.check,t.address,t.message,t.stage))end
    edits:write(']');edits:close()
    print('PASS native writer suite');failed=true;machine:exit()
   else begin_keys(checks[index].keys,'check')end
  end
 end)
 if not ok then
  failed=true;print('FAIL '..phase..' '..tostring(err)..string.format(' PC=%x frame=%d',cpu.state.PC.value,frame))
  print('FAIL_REGS',cpu.state.SP.value,cpu.state.A6.value,cpu.state.A5.value,cpu.state.D0.value)
  dump('failure-ram.bin',0,0x80000);machine:exit()
 end
end)
