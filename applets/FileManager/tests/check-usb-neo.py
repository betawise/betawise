#!/usr/bin/env python3
"""Installed Neo 3.15 applet through MAME's ISP1763 packet transport.

Creates disposable NVRAM/config, drives the real UI, and uses genuine firmware
file operations. Requires the local USB-capable MAME build and reviewed ROMs.
No model-based display oracle or physical USB device is used.
"""
import argparse
import asyncio
import hashlib
import json
import os
import sys
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import contextlib

from UsbHost import Host as D11Host
import importlib.util
sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'tests/mame/asneo'))
from screen_bitmap import compare
from SmallListReference import Render
_spec = importlib.util.spec_from_file_location('neo_session', Path(__file__).resolve().parents[3]/'tests/mame/asneo/check.py')
_session = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_session)
PrepareSession = _session.prepare_session

class Host(D11Host):
    packet_size = 64

    def __init__(self, reader, writer, out):
        super().__init__(reader, writer, out)
        self.address = 0

    async def Request(self, op, ep=0, p=b''):
        mapped = {0:0x10, 1:1, 2:3, 3:7, 4:8, 5:9, 6:2}[op]
        self.seq += 1
        self.w.write(b'DUSB'+bytes([1, mapped, self.address, ep, 0, 0])+
                     struct.pack('<HI', self.packet_size if op == 5 else len(p), self.seq)+p)
        await self.w.drain()
        reply = await asyncio.wait_for(self.r.readexactly(16), 5)
        assert reply[:5] == b'DUSB\1' and int.from_bytes(reply[12:16], 'little') == self.seq
        status, n = reply[9], int.from_bytes(reply[10:12], 'little')
        data = await self.r.readexactly(n) if mapped in (9, 0x10) and status == 0 else b''
        if op == 2: self.address = 0
        return status, data

    async def Control(self, kind, request, value=0, index=0, n=0, p=b'', stall=False):
        data = await super().Control(kind, request, value, index, n, p, stall)
        if kind == 0 and request == 5: self.address = value
        return data


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORKSPACE = ROOT.parent


async def WaitFile(path, proc, timeout=60):
    async with asyncio.timeout(timeout):
        while not path.exists():
            if (path.parent/'failure').exists():
                raise AssertionError((path.parent/'failure').read_text())
            if proc.poll() is not None:
                raise AssertionError((path.parent/'mame.log').read_text())
            await asyncio.sleep(.02)


async def Transaction(host, code, tid, params=(), payload=None, want=0x2001):
    def Container(kind, body):
        return struct.pack('<IHHI', 12+len(body), kind, code, tid)+body
    await host.BulkOut(Container(1, struct.pack('<'+'I'*len(params), *params)))
    if payload is not None:
        await host.BulkOut(Container(2, payload))
    result = []
    for _ in range(2):
        data = bytearray()
        while len(data) < 12 or len(data) < struct.unpack_from('<I', data)[0]:
            part = await host.Packet(5, 1)
            assert part, 'premature ZLP'
            data.extend(part)
        n, kind, actual_code, actual_tid = struct.unpack_from('<IHHI', data)
        assert n == len(data) and actual_tid == tid
        if n % host.packet_size == 0:
            assert await host.Packet(5, 1) == b''
        if kind == 3:
            assert actual_code == want, (hex(code), hex(actual_code))
            return result, bytes(data[12:])
        assert kind == 2 and actual_code == code
        result.append(bytes(data[12:]))
    raise AssertionError('missing response')


async def Run(mame, roms, symbols, personality, access, owner_id, run):
    accepted = asyncio.get_running_loop().create_future()
    async def Accept(reader, writer):
        assert not accepted.done(), 'unexpected second USB connection'
        accepted.set_result((reader, writer))
    server = await asyncio.start_server(Accept, '127.0.0.1', 0)
    port = server.sockets[0].getsockname()[1]
    lua = 'local out = '+repr(str(run))+'\n'
    lua += f'local personality, access = "{personality}", "{access}"\nlocal symbols = {{\n'
    lua += ''.join(f'  {name} = 0x{value:x},\n' for name, value in symbols.items())+'}\n'
    lua += 'local lcd_module = '+repr(str(ROOT/'tests/mame/asneo/NeoLCD.lua'))+'\n'
    lua += (HERE/'UsbNeoApplet.lua').read_text()
    script = run/'check.lua'
    script.write_text(lua)
    image = HERE.parent/'build/FileManager.OS3KApp'
    owner_path = run/'Owner.OS3KApp'
    toolchain = ROOT/'toolchain/build/install/bin'
    cc, ld, objcopy = [str(toolchain/('m68k-elf-'+tool)) for tool in ('gcc', 'ld', 'objcopy')]
    subprocess.run([cc, '-Os', '-ffunction-sections', '-fdata-sections',
        '-I'+str(ROOT/'os3k'), '-I'+str(ROOT/'os3k/build'),
        '-DTEXT_OWNER_ID='+str(owner_id), '-c', str(HERE/'UsbOwner.c'),
        '-o', str(run/'Owner.o')], check=True)
    runtime = subprocess.check_output([cc, '-print-libgcc-file-name'], text=True).strip()
    subprocess.run([ld, str(run/'Owner.o'), '--os3k', '--gc-sections', '--emit-relocs',
        '-static', '-T', str(ROOT/'os3k/os3k.lds'), '--start-group',
        str(ROOT/'os3k/build/libos3k.a'), runtime, '--end-group', '-o', str(run/'Owner.elf')], check=True)
    subprocess.run([objcopy, '-O', 'binary', str(run/'Owner.elf'), str(owner_path)], check=True)
    images = [image, owner_path]
    for index in range(1, 6):
        fixture = bytearray(owner_path.read_bytes())
        fixture[20:22] = (0xe000+index).to_bytes(2, 'big')
        fixture[24:60] = ('List fixture '+str(index)).encode().ljust(36, b'\0')
        path = run/f'List{index}.OS3KApp'
        path.write_bytes(fixture)
        images.append(path)
    PrepareSession(run, roms, 'extra', mame, images)
    link = run/'link.usb'
    link.write_text(f'socket.127.0.0.1:{port}\n')
    command = [str(mame), 'asneo', '-rompath', str(run/'roms'),
               '-nvram_directory', str(run/'nvram'), '-cfg_directory', str(run/'cfg'),
               '-video', 'none', '-sound', 'none', '-nothrottle',
               '-usbc', str(link), '-seconds_to_run', '360',
               '-autoboot_delay', '0', '-autoboot_script', str(script)]
    with (run/'mame.log').open('w') as log:
        proc = subprocess.Popen(command, cwd=run, stdout=log, stderr=subprocess.STDOUT,
                                env={**os.environ, 'SDL_VIDEODRIVER': 'dummy'})
        host = None
        try:
            await WaitFile(run/'ready', proc)
            reader, writer = await asyncio.wait_for(accepted, 30)
            host = Host(reader, writer, run)
            await host.Request(1)
            (run/'reset-request').touch()
            await WaitFile(run/'reset-armed', proc, 15)
            reset_reply = await host.Request(2)
            assert reset_reply[0] == 0, ('USB reset rejected', reset_reply)
            await WaitFile(run/'reset-observed', proc, 15)
            async with asyncio.timeout(15):
                while not (await host.Request(0))[1][1]:
                    await asyncio.sleep(.002)
            desc = await host.Control(0x80, 6, 0x100, n=18)
            assert len(desc) == 18 and desc[7] == 64
            assert desc[10] == (0xfd if personality == 'p' else 0xfe)
            await host.Control(0, 5, 7)
            cfg = await host.Control(0x80, 6, 0x200, n=39)
            assert cfg[14:17] == b'\6\1\1'
            assert cfg[22:24] == cfg[29:31] == cfg[36:38] == b'\100\0'
            assert await host.Control(0x80, 0x7f, n=1, stall=True) is None
            assert await host.Control(0x80, 6, 0x100, n=18) == desc
            await host.Control(0, 9, 1)
            tid = 0

            async def Op(code, params=(), payload=None, want=0x2001):
                nonlocal tid
                tid += 1
                return await Transaction(host, code, tid, params, payload, want)

            info = (await Op(0x1001))[0][0]
            assert struct.unpack_from('<I', info, 2)[0] == (0 if personality == 'p' else 6)
            await Op(0x1002, [1])
            await Op(0x1005, [0x10001])
            if access == 'w':
                for length in (52, 64, 513):
                    payload = bytes((i*73+19)&255 for i in range(length))
                    dataset = bytearray(52)
                    struct.pack_into('<IHHI', dataset, 0, 0x10001, 0x3000, 0, len(payload))
                    dataset += b'\11'+'ROUND.BIN'.encode('utf-16le')+b'\0\0\0\0\0'
                    # PTP string length includes the terminating UTF-16 NUL.
                    dataset[52] = len('ROUND.BIN')+1
                    response = (await Op(0x100c, [0x10001, 0x10001], dataset))[1]
                    handle = struct.unpack('<III', response)[2]
                    await Op(0x100d, payload=payload)
                    event = await host.Packet(5, 2)
                    assert len(event) == 16 and struct.unpack('<IHHII', event) == (16, 4, 0x4002, tid, handle)
                    assert (await host.Request(5, 2))[0] == 1, 'no spurious event ZLP at 64 bytes'
                    assert (await Op(0x1009, [handle]))[0][0] == payload
                    await Op(0x100b, [handle])
                    removed = await host.Packet(5, 2)
                    assert struct.unpack('<IHHII', removed) == (16, 4, 0x4003, tid, handle)
                    await Op(0x1008, [handle], want=0x2009)
                source = '## Heading\r\n'+'a'*118+' **bold** café “quote” € – ° §\rfinal\n'
                payload = b'\xef\xbb\xbf'+source.encode()
                canonical = source.replace('\r\n', '\n').replace('\r', '\n').encode()
                dataset = bytearray(52)
                struct.pack_into('<IHHI', dataset, 0, 0x10001, 0x3004, 0, len(payload))
                name = 'SOURCE.txt'
                dataset += bytes([len(name)+1])+name.encode('utf-16le')+b'\0\0\0\0\0'
                response = (await Op(0x100c, [0x10001, 0x10002], dataset))[1]
                text_handle = struct.unpack('<III', response)[2]
                await Op(0x100d, payload=payload)
                info = (await Op(0x1008, [text_handle]))[0][0]
                assert info[53:53+2*(info[52]-1)].decode('utf-16le') == 'SOURCE.md'
                assert struct.unpack_from('<I', info, 8)[0] == len(canonical)
                assert (await Op(0x1009, [text_handle]))[0][0] == canonical
                # A native editor flag must not make ordinary text read-only.
                assert struct.unpack_from('<H', info, 6)[0] == 0
                info = (await Op(0x1008, [text_handle+1]))[0][0]
                assert info[53:53+2*(info[52]-1)].decode('utf-16le') == 'SOURCE.raw'
                assert struct.unpack_from('<H', info, 6)[0] == 1
                raw_bytes = (await Op(0x1009, [text_handle+1]))[0][0]
                assert len(raw_bytes) > len(canonical)
                assert b'\xb0\xb0\xb0' in raw_bytes  # Native escaped degree sign.
                await Op(0x100b, [text_handle+1], want=0x200f)
                assert (await Op(0x1009, [text_handle]))[0][0] == canonical
                invalid = 'bad 😀'.encode()
                dataset = bytearray(52)
                struct.pack_into('<IHHI', dataset, 0, 0x10001, 0x3004, 0, len(invalid))
                dataset += b'\10'+'BAD.txt'.encode('utf-16le')+b'\0\0\0\0\0'
                await Op(0x100c, [0x10001, 0x10002], dataset)
                await Op(0x100d, payload=invalid, want=0xa806)
                # Cancellation must remove a native editable staging file too.
                struct.pack_into('<I', dataset, 8, 4096)
                await Op(0x100c, [0x10001, 0x10002], dataset)
                tid += 1
                await host.BulkOut(struct.pack('<IHHI', 12, 1, 0x100d, tid))
                await host.BulkOut(struct.pack('<IHHI', 4108, 2, 0x100d, tid)+b'x'*128)
                await host.Control(0x21, 0x64, n=6, p=struct.pack('<HI', 0x4001, tid))
                await Op(0x1002, [2])
                # Empty converted objects commit during SendObjectInfo; their
                # following zero-byte SendObject must not create a second file.
                struct.pack_into('<I', dataset, 8, 0)
                response = (await Op(0x100c, [0x10001, 0x10002], dataset))[1]
                empty_handle = struct.unpack('<III', response)[2]
                await Op(0x100d, payload=b'')
                assert (await Op(0x1009, [empty_handle]))[0][0] == b''
                await Op(0x100b, [empty_handle])
                await Op(0x1008, [empty_handle+1], want=0x2009)
                await Op(0x1003)
                (run/'codec-fixture-request').touch()
                await WaitFile(run/'codec-fixture-ready', proc, 15)
                await Op(0x1002, [2])
                # Session handles rebuild from the modified, owned fixture.
                native_text = '## Native\nVisible bold café °\n'.encode()
                raw_before = (await Op(0x1009, [2]))[0][0]
                assert b'HIDDEN' in raw_before and b'UNDO' in raw_before
                assert b'\xa7'*512 in raw_before
                assert (await Op(0x1009, [1]))[0][0] == native_text
                assert (await Op(0x1009, [2]))[0][0] == raw_before
            else:
                await Op(0x100b, [1], want=0x2005)
            await Op(0x1003)
            # Keep VBUS attached while Esc releases callback/controller ownership.
            (run/'stop').touch()
            await WaitFile(run/'passed', proc, 20)
            await asyncio.to_thread(proc.wait, timeout=10)
            rom = (roms/'os3kneorom.os3kos').read_bytes()
            usb_title = ('PTP' if personality == 'p' else 'MTP')+' file transfer '+('(read/write)' if access == 'w' else '(read only)')
            usb_footer = ('M:MTP' if personality == 'p' else 'P:PTP')+' R/W:access X:raw Esc:files'
            entries = ['File Manager', 'Text codec fixture'] + [f'List fixture {i}' for i in range(1, 6)]
            screens = {
                'usb': Render(rom, usb_title, usb_footer,
                              ['Mode changed: reconnect USB', 'UTF-8 text; raw export ON']),
                'local': Render(rom, 'File Manager: applets', 'Up/Down Enter:files U:USB', entries, 0),
                'list-end': Render(rom, 'File Manager: applets', 'Up/Down Enter:files U:USB', entries, 6),
                'list-up': Render(rom, 'File Manager: applets', 'Up/Down Enter:files U:USB', entries, 5, first=2),
                'list-home': Render(rom, 'File Manager: applets', 'Up/Down Enter:files U:USB', entries, 0),
            }
            if access == 'w':
                info = json.loads((run/'file-state.json').read_text())
                assert info['tag'] == 255
                rows = [f"SOURCE  {info['size']}B ID:{info['id']:04X} Tag:00FF"]
                selected = 0
            else:
                rows, selected = ['No files'], None
            screens['owner-files'] = Render(rom, 'Text codec fixture',
                'R:rename M:move D:delete Esc:back', rows, selected)
            for name, reference in screens.items():
                expected = run/(name+'.expected.png')
                reference.save(expected)
                compare([run/(name+'.lcd.json')], expected, run/(name+'-bitmap'))
            print(f'PASS Neo {personality.upper()} access={access} owner={owner_id:04X}: '
                  'native codecs, raw isolation, 64-byte packets, Esc and callback restoration')
        finally:
            server.close()
            await server.wait_closed()
            if host is not None:
                host.w.close()
                host.log.close()
            if proc.poll() is None:
                proc.terminate()
                try:
                    await asyncio.to_thread(proc.wait, timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    await asyncio.to_thread(proc.wait, timeout=5)


async def Main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mame', type=Path, default=WORKSPACE/'mame/neodiag')
    parser.add_argument('--roms', type=Path, default=WORKSPACE/'Ghidra/Alphasmart Neo/SmartApplets')
    parser.add_argument('--output', type=Path, help='retain disposable test artifacts explicitly')
    parser.add_argument('--case', choices=['m-w', 'p-w', 'p-r'])
    args = parser.parse_args()
    subprocess.run(['make', '-C', str(ROOT/'os3k'), '-j2'], check=True)
    subprocess.run(['make', '-C', str(HERE.parent), '-j2'], check=True)
    nm = ROOT/'toolchain/build/install/bin/m68k-elf-nm'
    symbols = {}
    for line in subprocess.check_output([str(nm), '-P', str(HERE.parent/'build/FileManager.elf')],
                                        text=True).splitlines():
        fields = line.split()
        if fields[0] in ('g_state', 'g_active', 'g_stats', 'g_startError', 'g_savedCallback', 'g_savedMask', 'g_irqEntry', 'g_irqCount', 'g_irqSr', 'g_events', 'g_irqFlags', 'UsbNeoStart', 'ProcessMessage', 'g_ptp', 'g_writable', 'g_raw'):
            symbols[fields[0]] = int(fields[2], 16)
    with (contextlib.nullcontext(str(args.output.resolve())) if args.output else
          tempfile.TemporaryDirectory(prefix='file-manager-usb-neo-')) as tmp:
        Path(tmp).mkdir(parents=True, exist_ok=True)
        for personality, access, owner_id in [('m', 'w', 0xFF60), ('p', 'w', 0xA000),
                                              ('p', 'r', 0xFF60)]:
            if args.case and args.case != f'{personality}-{access}': continue
            run = Path(tmp)/f'{personality}-{access}'
            run.mkdir()
            try:
                await Run(args.mame.resolve(), args.roms.resolve(), symbols,
                          personality, access, owner_id, run)
            except BaseException:
                if (run/'debug').exists(): print((run/'debug').read_text())
                if (run/'failure').exists(): print((run/'failure').read_text())
                if (run/'mame.log').exists():
                    print((run/'mame.log').read_text())
                raise


if __name__ == '__main__':
    asyncio.run(Main())
