// Controller contract used by FileManager, independent of firmware/UI.
#include "neo_isp1763.h"
#include <cassert>
#include <cstdio>

int main() {
    neo::isp1763 chip;
    using neo_usb::handshake;
    unsigned char setup[8]={0,5,7,0,0,0,0,0}, bytes[64]={};
    auto Packet=[&](unsigned op,unsigned ep=0,unsigned length=0) {
        return chip.upstream(op,chip.device_address(),ep,0,setup,bytes,length);
    };
    chip.write(0x0c,0x89);
    assert(!(chip.read(0x0c)&1)); // Reserved MODE bit cannot connect.
    Packet(1);
    assert(Packet(3).status==handshake::timeout);
    chip.write(0xe4,0x481);chip.write(0,0x80);
    chip.write(0x14,0xbd81);
    assert(Packet(3).status==handshake::ack);
    assert(chip.read(0x14)==1 && chip.irq());
    chip.write(0x18,0xffff);chip.write(0x14,0xbd81);chip.write(0,0x80);
    assert(Packet(7,0,8).status==handshake::ack);
    chip.write(0x2c,0x20);
    assert(chip.read(0x1e)==0xffff && chip.read(0x1c)==8);
    chip.write(0x28,0x10);chip.write(0x18,0xffff);
    chip.write(0,0x87);chip.write(0x2c,1);chip.write(0x28,2);
    assert(chip.device_address()==0);
    assert(Packet(9,0,64).status==handshake::ack);
    assert(chip.device_address()==7 && !chip.irq()); // STATUS ACK has no IRQ.
    for(unsigned ep=2;ep<=3;++ep) {
        chip.write(0x2c,ep);chip.write(4,64);chip.write(8,0xa);
    }
    chip.write(0x2c,3);chip.write(0x1c,63);
    for(unsigned i=0;i<32;++i)chip.write(0x20,0x5aa5);
    chip.write(0x28,8);
    auto reply=Packet(9,1,64);
    assert(reply.status==handshake::ack && reply.size==63 && bytes[62]==0xa5);
    assert(chip.read(0x18)&0x2000);
    chip.write(0x2c,3);chip.write(0x28,1);
    assert(Packet(9,1,64).status==handshake::stall);
    chip.write(0x28,0x10);
    assert(Packet(9,1,64).status==handshake::nak);
    chip.write(0xe6,1);
    assert(Packet(9,1,64).status==handshake::timeout);
    std::puts("PASS Neo controller: pull-up, reset, EP0 status, odd FIFO, IRQ and stall");
}
