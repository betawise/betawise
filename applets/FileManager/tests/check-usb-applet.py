#!/usr/bin/env python3
"""Installed AS3000 applet through MAME's D11 packet transport.

Creates disposable NVRAM/config, drives the real UI, and uses genuine firmware
file operations. Requires the local USB-capable MAME build and reviewed ROMs.
No model-based display oracle or physical USB device is used.
"""
import argparse
import asyncio
import hashlib
import os
import sys
from pathlib import Path
import socket
import struct
import subprocess
import tempfile

from UsbHost import Host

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
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    lua = 'local out = '+repr(str(run))+'\n'
    lua += 'local raw = true\n'
    lua += f'local personality, access = "{personality}", "{access}"\nlocal symbols = {{\n'
    lua += ''.join(f'  {name} = 0x{value:x},\n' for name, value in symbols.items())+'}\n'
    lua += (HERE/'UsbApplet.lua').read_text()
    script = run/'check.lua'
    script.write_text(lua)
    # Preinstall two images in disposable flash. The second has the writer's
    # private identity and its own native folder; its UI is never invoked.
    # This tests genuine ROM codecs without depending on writer UI state.
    image = (HERE.parent/'build/FileManager.OS3KApp').read_bytes()
    owner = bytearray(image)
    owner[0x14:0x16] = owner_id.to_bytes(2, 'big')
    owner[0x18:0x18+36] = b'Text codec fixture\0'.ljust(36, b'\0')
    flash = bytearray(b'\xff'*0x100000)
    full = (ROOT/'tests/mame/asma3k/OS3KROM.OS3KOS').read_bytes()
    small = (roms/'asma3k/smallos3krom.os3kos').read_bytes()
    flash[:len(small)] = small
    flash[0xc0000:] = full[:0x40000]
    flash[0x4000:0x7bf0] = full[0x40000:]
    flash[0x8000:0x8000+len(image)] = image
    flash[0x8000+len(image):0x8000+2*len(image)] = owner
    if sys.byteorder == 'little':
        flash[0::2], flash[1::2] = flash[1::2], flash[0::2]
    nvram = run/'nvram/asma3k'
    nvram.mkdir(parents=True)
    (nvram/'flash').write_bytes(flash)
    command = [str(mame), 'asma3k', '-rompath', str(roms),
               '-nvram_directory', str(run/'nvram'), '-cfg_directory', str(run/'cfg'),
               '-video', 'none', '-sound', 'none', '-nothrottle',
               '-usb', f'socket.127.0.0.1:{port}', '-seconds_to_run', '360',
               '-autoboot_delay', '0', '-autoboot_script', str(script)]
    with (run/'mame.log').open('w') as log:
        proc = subprocess.Popen(command, cwd=run, stdout=log, stderr=subprocess.STDOUT,
                                env={**os.environ, 'SDL_VIDEODRIVER': 'dummy'})
        host = None
        try:
            await WaitFile(run/'ready', proc)
            reader, writer = await asyncio.open_connection('127.0.0.1', port)
            host = Host(reader, writer, run)
            await host.Request(1)
            (run/'reset-request').touch()
            await WaitFile(run/'reset-armed', proc, 15)
            await host.Request(2)
            await WaitFile(run/'reset-observed', proc, 15)
            async with asyncio.timeout(15):
                while not (await host.Request(0))[1][3] & 0x80:
                    await asyncio.sleep(.002)
            desc = await host.Control(0x80, 6, 0x100, n=18)
            assert len(desc) == 18 and desc[7] == 8
            assert desc[10] == (0xfd if personality == 'p' else 0xfe)
            await host.Control(0, 5, 7)
            cfg = await host.Control(0x80, 6, 0x200, n=39)
            assert cfg[14:17] == b'\6\1\1'
            assert cfg[22:24] == cfg[29:31] == cfg[36:38] == b'\10\0'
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
                payload = bytes((i*73+19)&255 for i in range(513))
                dataset = bytearray(52)
                struct.pack_into('<IHHI', dataset, 0, 0x10001, 0x3000, 0, len(payload))
                dataset += b'\11'+'ROUND.BIN'.encode('utf-16le')+b'\0\0\0\0\0'
                # PTP string length includes the terminating UTF-16 NUL.
                dataset[52] = len('ROUND.BIN')+1
                response = (await Op(0x100c, [0x10001, 0x10001], dataset))[1]
                handle = struct.unpack('<III', response)[2]
                await Op(0x100d, payload=payload)
                assert (await Op(0x1009, [handle]))[0][0] == payload
                await Op(0x100b, [handle])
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
            await host.Request(6)
            writer.close()
            await writer.wait_closed()
            host.log.close()
            (run/'stop').touch()
            await WaitFile(run/'passed', proc, 20)
            await asyncio.to_thread(proc.wait, timeout=10)
            print(f'PASS AS3000 {personality.upper()} access={access} owner={owner_id:04X}: '
                  'native codecs, raw isolation, packets, Esc and IRQ restoration')
        finally:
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
    parser.add_argument('--mame', type=Path, default=WORKSPACE/'mame-usb/asma3k')
    parser.add_argument('--roms', type=Path, default=WORKSPACE/'mame/roms')
    args = parser.parse_args()
    full = ROOT/'tests/mame/asma3k/OS3KROM.OS3KOS'
    assert hashlib.sha256(full.read_bytes()).hexdigest() == \
        '732dca63399d883071ce41cc07ad352fa19c506b7b8c307ace16d5c53e6f8708'
    assert (args.roms/'asma3k/os3krom.os3kos').read_bytes() == full.read_bytes()
    subprocess.run(['make', '-C', str(ROOT/'os3k'), '-j2'], check=True)
    subprocess.run(['make', '-C', str(HERE.parent), '-j2'], check=True)
    nm = ROOT/'toolchain/build/install/bin/m68k-elf-nm'
    symbols = {}
    for line in subprocess.check_output([str(nm), '-P', str(HERE.parent/'build/FileManager.elf')],
                                        text=True).splitlines():
        fields = line.split()
        if fields[0] in ('g_active', 'g_stats', 'g_startError', 'g_savedImr', 'g_ptp', 'g_writable', 'g_raw'):
            symbols[fields[0]] = int(fields[2], 16)
    with tempfile.TemporaryDirectory(prefix='file-manager-usb-applet-') as tmp:
        for personality, access, owner_id in [('m', 'w', 0xA000), ('p', 'w', 0xFF60),
                                              ('p', 'r', 0xFF60)]:
            run = Path(tmp)/f'{personality}-{access}'
            run.mkdir()
            try:
                await Run(args.mame.resolve(), args.roms.resolve(), symbols,
                          personality, access, owner_id, run)
            except BaseException:
                if (run/'mame.log').exists():
                    print((run/'mame.log').read_text())
                raise


if __name__ == '__main__':
    asyncio.run(Main())
