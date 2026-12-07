#!/usr/bin/env python3
"""Deterministic packet tests of the applet responder against synthetic RAM.

No USB device, firmware image, network, emulator session or screen is used.
"""
import ctypes
import os
from pathlib import Path
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
APP = HERE.parent


def Container(kind, code, tid, body=b''):
    return struct.pack('<IHHI', 12 + len(body), kind, code, tid) + body


def ObjectInfo(name, size):
    data = bytearray(52)
    struct.pack_into('<IHHI', data, 0, 0x10001, 0x3000, 0, size)
    return bytes(data) + bytes([len(name) + 1]) + name.encode('utf-16le') + b'\0\0\0\0\0'


class Peer:
    def __init__(self, lib):
        self.lib = lib
        self.tid = 0

    def Send(self, data):
        size = self.lib.UsbPacketSize()
        for off in range(0, len(data), size):
            part = data[off:off+size]
            assert self.lib.MtpCanReceive()
            self.lib.MtpReceive(part, len(part))

    def Drain(self):
        packets = []
        size = self.lib.UsbPacketSize()
        buf = ctypes.create_string_buffer(size)
        for _ in range(10000):
            if not self.lib.MtpHasOutput():
                break
            n = self.lib.MtpTransmit(buf)
            assert 0 <= n <= size
            packets.append(buf.raw[:n])
        else:
            raise AssertionError('output did not finish')
        containers, offset = [], 0
        while offset < len(packets):
            data = b''
            while len(data) < 4 or len(data) < struct.unpack_from('<I', data)[0]:
                assert offset < len(packets) and packets[offset]
                data += packets[offset]
                offset += 1
            assert len(data) == struct.unpack_from('<I', data)[0]
            if len(data) % size == 0:
                assert packets[offset] == b''
                offset += 1
            containers.append(struct.unpack_from('<IHHI', data)[1:] + (data[12:],))
        return containers

    def Op(self, code, params=(), payload=None, want=0x2001):
        self.tid += 1
        self.Send(Container(1, code, self.tid, struct.pack('<'+'I'*len(params), *params)))
        if payload is not None:
            self.Send(Container(2, code, self.tid, payload))
        result = self.Drain()
        assert result[-1][:3] == (3, want, self.tid), (hex(code), result)
        return result


with tempfile.TemporaryDirectory(prefix='file-manager-usb-') as tmp:
    library = Path(tmp) / 'usb.so'
    subprocess.run(['cc', '-std=c99', '-Wall', '-Wextra', '-Werror', '-shared',
                    '-fPIC', '-DASFS_HOST', '-I'+str(HERE/'stubs'),
                    str(APP/'Mtp.c'), str(APP/'UsbFiles.c'), str(APP/'UsbText.c'),
                    str(HERE/'UsbFixture.c'),
                    '-o', str(library)], check=True)
    lib = ctypes.CDLL(str(library))
    packetSize = int(os.environ.get('FILE_MANAGER_PACKET_SIZE', '8'))
    assert packetSize in (8, 64)
    lib.FixturePacketSize(packetSize)
    lib.MtpReceive.argtypes = [ctypes.c_char_p, ctypes.c_uint8]
    lib.FixtureEncoded.argtypes = [ctypes.c_char_p, ctypes.c_uint32]
    for ptp in (0, 1):
        for writable in (0, 1):
            lib.MtpReset()
            lib.FixtureInit(ptp, writable)
            assert lib.MtpInit() == 0
            peer = Peer(lib)
            device = peer.Op(0x1001)[0][3]
            assert struct.unpack_from('<I', device, 2)[0] == (0 if ptp else 6)
            peer.Op(0x1002, [1])
            handles = peer.Op(0x1007, [0xffffffff, 0, 0])[0][3]
            # System + Fixture folders; FIRST + SPECIAL files; no SECRET.
            assert struct.unpack_from('<I', handles)[0] == 4
            assert peer.Op(0x1009, [1])[0][3] == b'123456789'
            peer.Op(0x1005, [0x10001])
            if not writable:
                for code in (0x100b, 0x100c, 0x100d):
                    peer.Op(code, [1], want=0x2005)
            else:
                peer.Op(0x100b, [2], want=0x200f)  # Special native record.
                lib.FixtureRejectFolder()
                before = lib.FixtureCount()
                peer.Op(0x100c, [0x10001, 0x10002], ObjectInfo('WRONG.BIN', 1),
                        want=0x201a)
                assert lib.FixtureCount() == before
                made = []
                for size in (0, 1, 7, 8, 9, 127, 128, 129, 511, 512, 513, 4096):
                    payload = bytes((i*73+19) & 255 for i in range(size))
                    response = peer.Op(0x100c, [0x10001, 0x10001],
                                       ObjectInfo(f'T{size}.BIN', size))[-1][3]
                    handle = struct.unpack('<III', response)[2]
                    peer.Op(0x100d, payload=payload)
                    assert peer.Op(0x1009, [handle])[0][3] == payload
                    made.append((handle, payload))
                peer.Op(0x100b, [made[1][0]])
                for handle, payload in made[2:]:
                    assert peer.Op(0x1009, [handle])[0][3] == payload
                peer.Op(0x1008, [made[1][0]], want=0x2009)
                peer.Op(0x100c, [0x10001, 0x10001], ObjectInfo('FIRST.BIN', 1),
                        want=0x201d)
                before = lib.FixtureCount()
                peer.Op(0x100c, [0x10001, 0x10001], ObjectInfo('CANCEL.BIN', 4096))
                peer.tid += 1
                peer.Send(Container(1, 0x100d, peer.tid))
                peer.Send(struct.pack('<IHHI', 4108, 2, 0x100d, peer.tid) + b'x'*128)
                lib.MtpReset()
                assert lib.FixtureCount() == before
                peer.Op(0x1002, [2])
                assert peer.Op(0x1009, [1])[0][3] == b'123456789'
            peer.Op(0x1003)
            print(f'PASS {"PTP" if ptp else "MTP"} {"read/write" if writable else "read only"}')

    def Metadata(peer, handle):
        body = peer.Op(0x1008, [handle])[0][3]
        chars = body[52]
        name = body[53:53+2*(chars-1)].decode('utf-16le')
        return name, struct.unpack_from('<I', body, 8)[0], struct.unpack_from('<H', body, 6)[0]

    for owner in (0xA000, 0xFF60):
        lib.MtpReset()
        lib.FixtureInit(0, 1)
        lib.FixtureOwner(owner, 1)
        encoded = (b'## Heading\r\nA\xb1\x04\xb1bold\xb2\x04\xb2 '
                   b'\xb1\x01\xb1HIDDEN\xb2\x01\xb2'
                   b'\xbf\x08UNDO\x08\xbf'
                   b'\xb0\xb0\xb0 caf\xe9 \x93quote\x94\x8fEND\xa7')
        lib.FixtureEncoded(encoded, len(encoded))
        assert lib.MtpInit() == 0
        peer = Peer(lib)
        peer.Op(0x1002, [1])
        expected = '## Heading\nAbold ° café “quote”END'.encode()
        assert Metadata(peer, 1)[:2] == ('FIRST.BIN.md', len(expected))
        assert peer.Op(0x1009, [1])[0][3] == expected
        assert Metadata(peer, 2) == ('FIRST.BIN.raw', len(encoded), 1)
        assert peer.Op(0x1009, [2])[0][3] == encoded
        peer.Op(0x100b, [2], want=0x200f)
        peer.Op(0x100c, [0x10001, 0x10001], ObjectInfo('BAD.raw', 1), want=0x200f)
        for index, (source, suffix) in enumerate([
                ('', '.txt'), ('plain\r\ntext\rnext\n', '.txt'), ('# Heading\n', '.md'),
                ('## Heading\n', '.md'), ('### Heading\n', '.md'),
                ('**bold**', '.md'), ('***bold italic***', '.md'),
                ('__bold__', '.md'), ('___bold italic___', '.md'),
                ('under_score', '.txt'), ('```code```', '.md'), ('- item', '.md'),
                ('a'*63+'**split**', '.md'), ('a'*127+'é€°', '.txt'),
                ('a'*127+'\r\nnext', '.txt'), ('“quoted” € café ° §', '.txt')]):
            wire = b'\xef\xbb\xbf'+source.encode()
            canonical = source.replace('\r\n', '\n').replace('\r', '\n').encode()
            response = peer.Op(0x100c, [0x10001, 0x10001],
                               ObjectInfo(f'Doc{index}.txt', len(wire)))[-1][3]
            handle = struct.unpack('<III', response)[2]
            peer.Op(0x100d, payload=wire)
            assert Metadata(peer, handle)[:2] == (f'Doc{index}'+suffix, len(canonical))
            assert peer.Op(0x1009, [handle])[0][3] == canonical
            assert Metadata(peer, handle+1)[0] == f'Doc{index}.raw'
            # Read-only mirror never grants a deletion path to the source.
            peer.Op(0x100b, [handle+1], want=0x200f)
        peer.Op(0x100b, [handle])
        peer.Op(0x1008, [handle], want=0x2009)
        peer.Op(0x1008, [handle+1], want=0x2009)
        response = peer.Op(0x100c, [0x10001, 0x10001], ObjectInfo('EMPTY.md', 0))[-1][3]
        empty = struct.unpack('<III', response)[2]
        peer.Op(0x100d, payload=b'')
        assert Metadata(peer, empty) == ('EMPTY.txt', 0, 0)
        assert peer.Op(0x1009, [empty])[0][3] == b''
        for wire, want in [(b'\xc0\xaf', 0xa806), (b'\xe2\x82', 0xa806),
                           ('emoji 😀'.encode(), 0xa806), (b'bad\0text', 0xa806)]:
            before = lib.FixtureCount()
            peer.Op(0x100c, [0x10001, 0x10001], ObjectInfo('INVALID.md', len(wire)))
            peer.Op(0x100d, payload=wire, want=want)
            assert lib.FixtureCount() == before
        peer.Op(0x1003)
        # Advanced exports are disabled by default and selected on-device only.
        lib.FixtureInit(0, 1)
        lib.FixtureOwner(owner, 0)
        assert lib.MtpInit() == 0
        peer = Peer(lib)
        peer.Op(0x1002, [1])
        body = peer.Op(0x1007, [0xffffffff, 0, 0])[0][3]
        assert struct.unpack_from('<I', body)[0] == 4
        assert Metadata(peer, 1)[0].endswith('.txt')
        peer.Op(0x1003)
        for malformed in (b'bad\xbf\0text', b'bad\xb0x', b'bad\xb1\4X',
                          b'bad\xbf\10oops\7\xbf', b'\xa8<FORM>data\x9d'):
            lib.FixtureInit(0, 1)
            lib.FixtureOwner(owner, 1)
            lib.FixtureEncoded(malformed, len(malformed))
            assert lib.MtpInit() == 0
            peer = Peer(lib)
            peer.Op(0x1002, [1])
            assert Metadata(peer, 1)[0] == 'FIRST.BIN.raw'
            assert peer.Op(0x1009, [1])[0][3] == malformed
            peer.Op(0x1003)
        print(f'PASS owner {owner:04X}: text codecs, Markdown, UTF-8 and read-only raw aliases')
