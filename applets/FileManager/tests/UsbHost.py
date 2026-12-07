"""Bounded packet peer for the MAME D11 socket (no physical USB access)."""
import asyncio
import json
import struct
import time

HEADER = struct.Struct('!5I')


class Host:
    packet_size = 8
    def __init__(self, reader, writer, out):
        self.r, self.w = reader, writer
        self.seq = 0
        self.log = (out/'packets.jsonl').open('w')

    async def Request(self, op, ep=0, p=b''):
        self.seq += 1
        self.w.write(HEADER.pack(0x44313150, self.seq, op, ep, len(p)) + p)
        await self.w.drain()
        header = HEADER.unpack(await asyncio.wait_for(self.r.readexactly(20), 5))
        assert header[:2] == (0x44313150, self.seq) and header[3] == ep
        assert header[4] <= 8
        data = await asyncio.wait_for(self.r.readexactly(header[4]), 5)
        self.log.write(json.dumps(dict(seq=self.seq, op=op, ep=ep, out=p.hex(),
                                       status=header[2], data=data.hex()))+'\n')
        return header[2], data

    async def Packet(self, op, ep=0, p=b'', stall=False):
        deadline = time.monotonic()+12
        while time.monotonic() < deadline:
            status, data = await self.Request(op, ep, p)
            if status == 0:
                return data
            if status == 2 and stall:
                return None
            assert status == 1, ('packet error', op, ep, status)
            await asyncio.sleep(.001)
        raise TimeoutError(('packet deadline', op, ep))

    async def Control(self, kind, request, value=0, index=0, n=0, p=b'', stall=False):
        await self.Packet(3, 0, struct.pack('<BBHHH', kind, request, value, index, n))
        if kind & 128:
            data = bytearray()
            while len(data) < n:
                part = await self.Packet(5, stall=stall)
                if part is None:
                    return None
                data.extend(part)
                if len(part) < self.packet_size:
                    break
            await self.Packet(4)
            return bytes(data)
        for offset in range(0, len(p), self.packet_size):
            await self.Packet(4, 0, p[offset:offset+self.packet_size])
        return await self.Packet(5, stall=stall)

    async def BulkOut(self, data):
        for offset in range(0, len(data), self.packet_size):
            await self.Packet(4, 1, data[offset:offset+self.packet_size])
