"""Native-key alignment probes against immutable published images, offline oracle."""
import argparse,importlib.util,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
sys.path.insert(0,str(REPO/'tests/mame/asneo'))
spec=importlib.util.spec_from_file_location('repl',REPO/'tests/mame/asneo/check-repl.py')
repl=importlib.util.module_from_spec(spec);spec.loader.exec_module(repl)
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('case',choices=['byte-buffers','rgb565-odd'])
parser.add_argument('--output',type=Path)
args=parser.parse_args()
case=args.case
output=(args.output or HERE/('runtime-'+case)).resolve()
if output.exists():raise SystemExit('Use a fresh --output directory; existing evidence is preserved: '+str(output))
s=repl.Scenario()
s.enter('import struct, hashlib, binascii, framebuf')
s.enter('b=bytearray(65); m=memoryview(b)[1:]')
s.enter('print(len(m))',expected='64',name='offset memoryview accepted')
if case=='byte-buffers':
    s.enter("struct.pack_into('>HI',m,0,4660,305419896)")
    s.enter("print(struct.unpack_from('>HI',m,0))",expected='(4660, 305419896)',name='big endian odd buffer')
    s.enter("struct.pack_into('<HI',m,1,4660,305419896)")
    s.enter("print(struct.unpack_from('<HI',m,1))",expected='(4660, 305419896)',name='little endian offset buffer')
    s.enter('print(len(hashlib.sha256(m).digest()))',expected='32',name='SHA256 odd input')
    s.enter('print(len(binascii.hexlify(m)))',expected='128',name='hexlify odd input')
    s.enter('f=framebuf.FrameBuffer(b,2,1,framebuf.RGB565); f.pixel(0,0,4660)')
    s.enter('print(f.pixel(0,0))',expected='4660',name='RGB565 aligned control')
else:
    s.lua.append('probe(function() audit_armed=true end)')
    s.enter('f=framebuf.FrameBuffer(m,2,1,framebuf.RGB565)')
    s.enter('print(f.pixel(0,0))',expected='0',name='RGB565 odd buffer read')
    s.enter('f.pixel(0,0,4660); print(f.pixel(0,0))',expected='4660',name='RGB565 odd buffer write')
fault=output/'address-errors.jsonl'
s.lua.insert(0, """
audit_armed=false
local audit_cpu=manager.machine.devices[":maincpu"]
local audit_mem=audit_cpu.spaces.program
audit_tap=audit_mem:install_read_tap(12,15,"v03_address_error",function(offset,data,mask)
  if audit_armed then
    audit_armed=false
    local sp=audit_cpu.state.SP.value
    local f=assert(io.open(FAULTFILE,"a"))
    f:write(string.format('{"vector":3,"pc":%d,"sp":%d,"fault_address":%d,"instruction":%d,"stacked_pc":%d,"a0":%d,"d0":%d}\\n',audit_cpu.state.PC.value,sp,audit_mem:read_u32(sp+2),audit_mem:read_u16(sp+6),audit_mem:read_u32(sp+10),audit_cpu.state.A0.value,audit_cpu.state.D0.value))
    f:close()
    print("AUDIT_ADDRESS_ERROR")
    manager.machine:exit()
  end
end)
""".replace('FAULTFILE',repl.json.dumps(str(fault))))
s.lua += ['finish()', 'run()']
original=repl.scenario
repl.scenario=lambda name,variant:s
images=HERE/'images'
sys.argv=[str(REPO/'tests/mame/asneo/check-repl.py'),'--no-build','--variant','extra','--case','terminal','--output',str(output),'--images',str(REPO.parent/'Ghidra/Alphasmart Neo/SmartApplets/alphawordplus.os3kapp'),str(images/'HelloWorld.OS3KApp'),str(images/'MicroPython-extra.OS3KApp'),str(images/'NeoFontTerminal.OS3KApp')]
raise SystemExit(repl.main())
