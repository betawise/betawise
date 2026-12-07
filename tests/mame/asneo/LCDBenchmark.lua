-- Timing is taken at guest marker writes, never host/video frame duration.
local machine=manager.machine
local cpu=machine.devices[':maincpu'];local state=cpu.state;local m=cpu.spaces.program
local lcd=dofile(@LCD@)
local runs=@RUNS@
local phase,index,frame,deadline='boot',0,0,360
local times,scans,events={},{},{}
local first,draw_start,scan_start,injected,accepted,ack,finished
local previous,samples,saved,scratch,original_mode
local registers={'D0','D1','D2','D3','D4','D5','D6','D7','A0','A1','A2','A3','A4','A5','A6','SP','PC','SR'}
local function named(name)
 for row=0,15 do for _,f in pairs(machine.ioport.ports[':ROW'..row].fields) do
  if f.name:sub(1,#name+2)==name..' [' then return f end
 end end;error('missing key '..name)
end
local key=named('A')
local function now()return machine.time:as_double()end
local function logevent(label,t)
 events[#events+1]=string.format('{"kind":%q,"seconds":%.12f,"iteration":%d}',label,t,m:read_u32(0x7600c))
end
local tap=m:install_write_tap(0x76018,0x76019,'lcd-benchmark',function(address,data,mask)
 local t=now();local run=runs[index]
 if not run or phase~='running' then return end
 if data==1 then first=t;logevent('begin',t)
 elseif data==0x10 then draw_start=t
 elseif data==0x11 then
  times[#times+1]=t-draw_start;scan_start=t
 elseif data==0x12 and run.latency==1 then scans[#scans+1]=t-scan_start
 elseif data==4 then scans[#scans+1]=t-scan_start;accepted=t;logevent('accepted',t);key:clear_value()
 elseif data==5 then ack=t;logevent('acknowledged',t)
 elseif data==2 then finished=t;logevent('end',t) end
 if run.latency==1 and not injected and data==run.inject and m:read_u32(0x7600c)==2 then
  injected=t;key:set_value(1);logevent('matrix-down',t)
 end
end)
local function load(path,address)
 local f=assert(io.open(path,'rb'));local b=f:read('*a');f:close()
 for i=1,#b do m:write_u8(address+i-1,b:byte(i))end
end
local function modecall(mode)
 m:write_u16(0x3ff00,0xa018);m:write_u16(0x3ff02,0x60fe)
 m:write_u32(0x3fe00,0x3ff02);m:write_u32(0x3fe04,mode)
 state.SR.value=0x2700;state.SP.value=0x3fe00;state.PC.value=0x3ff00
end
local function modereturned()return state.PC.value==0x3ff02 or state.PC.value==0x3ff04 end
local function savecontext()
 saved={};scratch={}
 for _,r in ipairs(registers)do saved[r]=state[r].value end
 for i=0,4095 do scratch[i]=m:read_u8(0x3f000+i)end
end
local function restorecontext()
 for i=0,4095 do m:write_u8(0x3f000+i,scratch[i])end
 for _,r in ipairs(registers)do state[r].value=saved[r]end
end
local function launch()
 index=index+1
 if index>#runs then print('PASS LCD benchmark runs='..#runs);machine:exit();phase='done';return end
 local run=runs[index]
 times={};scans={};events={};first=nil;injected=nil;accepted=nil;ack=nil;finished=nil
 key:clear_value()
 original_mode=m:read_u8(0x48be)
 m:write_u32(0x76000,run.mode);m:write_u32(0x76004,run.latency)
 m:write_u32(0x76008,@REPEATS@);m:write_u32(0x7600c,0);m:write_u32(0x76014,0)
 m:write_u16(0x77f00,0x60fe);m:write_u32(0x77ef0,0x77f00)
 -- Both phases use a runnable IRQ context. CPU time includes any firmware IRQs.
 state.SP.value=0x77ef0;state.SR.value=0x2000;state.A5.value=0;state.PC.value=@ENTRY@
 phase='running';deadline=frame+600
end
local function persist()
 local run=runs[index];local stem=string.format(@OUT@..'/run-%03d',index)
 lcd.save(stem..'.lcd.json',samples)
 local f=assert(io.open(stem..'.json','w'))
 f:write(string.format('{"mode":%d,"latency":%d,"inject_marker":%d,"trial":%d,"iterations":%d,"key":%d,"begin":%.12f,"end":%.12f,"cursor_mode":%d,"cursor_x":%d,"cursor_y":%d,"pllcr":%d,"pllfsr":%d,"draw_seconds":[',
  run.mode,run.latency,run.inject,run.trial,m:read_u32(0x7600c),m:read_u32(0x76010),first,finished,m:read_u8(0x48be),m:read_u16(0x5c72),m:read_u16(0x5c74),m:read_u16(0xfffff200),m:read_u16(0xfffff202)))
 local strings={};for _,v in ipairs(times)do strings[#strings+1]=string.format('%.12f',v)end
 f:write(table.concat(strings,','),'],"scan_seconds":[')
 strings={};for _,v in ipairs(scans)do strings[#strings+1]=string.format('%.12f',v)end
 f:write(table.concat(strings,','),'],"events":[',table.concat(events,','),'],"keyboard_settings":[')
 strings={};for i=0,5 do strings[#strings+1]=tostring(m:read_u32(0x76040+4*i))end
 f:write(table.concat(strings,','),']}\n');f:close()
 print(string.format('RESULT run=%d mode=%d latency=%d iterations=%d',index,run.mode,run.latency,m:read_u32(0x7600c)))
end
emu.register_frame_done(function()
 assert(tap);frame=frame+1
 local ok,err=pcall(function()
  assert(frame<deadline,'deadline phase='..phase..' PC='..string.format('%x',state.PC.value))
  if phase=='boot' then
   if state.PC.value>=0x410000 and state.PC.value<0x470000 and state.SP.value>=0x1000 and state.SP.value<0x80000 and m:read_u32(0x28)==0x426768 then
    load(@BINARY@,0x60000);launch()
   end
  elseif phase=='running' and m:read_u32(0x76014)==0x70617373 and (state.PC.value==0x77f00 or state.PC.value==0x77f02) then
   assert(first and finished and #times==m:read_u32(0x7600c),'incomplete timing')
   if runs[index].latency==1 then assert(injected and accepted and ack,'key timeout');assert(m:read_u32(0x76010)==0x18,'unexpected key')end
   assert(m:read_u16(0x5c72)<264 and m:read_u16(0x5c74)<66,'cursor geometry before capture')
   savecontext();modecall(12);phase='hide'
  elseif phase=='hide' and modereturned() then
   assert(m:read_u8(0x48be)==12,'hide did not take effect');previous=nil;samples={};phase='samples'
  elseif phase=='samples' then
   local signature=lcd.refresh()
   if signature~=previous then samples={}end;previous=signature;samples[#samples+1]=lcd.frame()
   if #samples==3 then persist();modecall(original_mode);phase='restore'end
  elseif phase=='restore' and modereturned() then
   assert(m:read_u8(0x48be)==original_mode,'restore did not take effect');restorecontext();launch()
  end
 end)
 if not ok then
  key:clear_value();lcd.refresh();lcd.save(@OUT@..'/failure.lcd.json',{lcd.frame()})
  print('FAIL LCD benchmark '..tostring(err));machine:exit();phase='failed'
 end
end)
