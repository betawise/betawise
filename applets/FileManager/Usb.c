#include "os3k.h"
#include "Usb.h"
#include "UsbNeo.h"
/* Native-file MTP control plane; AS3000 PDIUSBD11 and Neo ISP1763 backends.
 * GPIO/I2C and EP0 are derived from the qualified MSC experiment. Transaction
 * and native-object handling live in Mtp.c; no disk image is synthesized. */
#include "UsbFiles.h"
#ifndef PLAIN_PTP
#define PLAIN_PTP UsbIsPtp()
#endif
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#define REG8(a) (*(volatile u8*)(a))
#define REG32(a) (*(volatile u32*)(a))
#define DIR REG8(0xfffff420)
#define DATA REG8(0xfffff421)
#define SEL REG8(0xfffff423)
#define IMR REG32(0xfffff304)
#define IPENDING REG32(0xfffff310)

/* All state belongs to the installed applet's ordinary A5 allocation. */
static struct { u32 polls, i2c_errors, resets, setups, tx, rx, errors; } g_stats;
#define T g_stats
static u8 g_active, g_ptp, g_writable;
static bool g_raw, g_neo;
static u32 g_startError;
static u8 g_savedDir, g_savedData, g_savedSel;
static u32 g_savedImr;
static int32_t g_savedFolder;
static bool g_savedSleep, g_savedAutoOff;

static u16 MaskInterrupts(void) {
    u16 sr;
    __asm__ volatile("move.w %%sr,%0\n\tori.w #0x0700,%%sr" : "=d"(sr) : : "cc", "memory");
    return sr;
}

static void RestoreInterrupts(u16 sr) {
    __asm__ volatile("move.w %0,%%sr" : : "d"(sr) : "cc", "memory");
}

const char* UsbErrorMessage(void) {
    switch(g_startError) {
    case 3:
        return "USB folder unavailable";
    case 4:
        return "USB file table unavailable";
    case 5:
        return "USB controller did not respond";
    default:
        return "USB requires AS3000 3.01 or Neo 3.15";
    }
}

uint8_t UsbPacketSize(void) { return g_neo ? 64 : 8; }

bool UsbIsPtp(void) {
    return g_ptp;
}
bool UsbWritable(void) {
    return g_writable;
}
bool UsbRawEnabled(void) {
    return g_raw;
}
void UsbSetRawEnabled(bool enabled) {
    g_raw = enabled;
}
bool UsbActive(void) {
    return g_active;
}

static u8 configuration, address_pending, address_value, control_status, ctrl_zlp;
static const u8* ctrl_source;
static u16 ctrl_left;
static u8 ctrlbuf[128] __attribute__((aligned(2))), halt_in, halt_out, cancel_left;
static u8 devdesc[] = {18, 1, 0x10, 1, 0, 0, 0, 8, 0x1e, 8, 0xfd, 0xbd, 0, 1, 1, 2, 3, 1};
/* Generic EP0 on D11 is index2/3; bulk EP1 index4/5; interrupt EP2 index6/7. */
static u8 cfgdesc[] = {9,    2, 39, 0, 1, 1, 0, 0x80, 50, 9, 4, 0, 0, 3, 6,    1, 1, 4, 7, 5,
                             0x81, 2, 8,  0, 0, 7, 5, 1,    2,  8, 0, 0, 7, 5, 0x82, 3, 8, 0, 16};
#include "Mtp.h"
static void Lines(u8 scl, u8 sda) {
    u8 v = DIR;
    DIR = (v & ~6u) | (scl ? 0 : 4) | (sda ? 0 : 2);
}
static void Start(void) {
    Lines(0, 1);
    Lines(1, 1);
    Lines(1, 0);
    Lines(0, 0);
}
static void Stop(void) {
    Lines(0, 0);
    Lines(1, 0);
    Lines(1, 1);
}
static void Put(u8 v) {
    for(u8 i = 0; i < 8; i++) {
        u8 bit = (v & 0x80) != 0;
        Lines(0, bit);
        Lines(1, bit);
        Lines(0, bit);
        v <<= 1;
    }
    Lines(0, 1);
    Lines(1, 1);
    if(DATA & 2)
        T.i2c_errors++;
    Lines(0, 1);
}
static u8 Get(u8 Last) {
    u8 v = 0;
    for(u8 i = 0; i < 8; i++) {
        Lines(0, 1);
        Lines(1, 1);
        v = (v << 1) | ((DATA >> 1) & 1);
        Lines(0, 1);
    }
    Lines(0, Last);
    Lines(1, Last);
    Lines(0, Last);
    Lines(0, 1);
    return v;
}
static void Cmd(u8 c) {
    if(g_neo) return;
    Start();
    Put(0x36);
    Put(c);
    Stop();
}
static void Wr(u8 v) {
    Start();
    Put(0x34);
    Put(v);
    Stop();
}
static u8 Rd(void) {
    Start();
    Put(0x35);
    u8 v = Get(1);
    Stop();
    return v;
}
static void WriteRegister(u8 c, u8 v) {
    if(g_neo) {
        if(c == 0xD1) UsbNeoAddress(v & 127);
        else if(c == 0xD8) UsbNeoConfigure(v != 0);
        else UsbNeoStall(c == 0x42 ? 2 : c == 0x43 ? 3 : c == 0x44 ? 4 : 5, v != 0);
        return;
    }
    Cmd(c);
    Wr(v);
}
static u8 Full(u8 ep) {
    if(g_neo) return UsbNeoFull(ep);
    Cmd(ep);
    return Rd() & 1;
}
static u16 Irq(void) {
    if(g_neo) return UsbNeoPoll();
    Cmd(0xf4);
    Start();
    Put(0x35);
    u16 v = Get(0);
    v |= (u16)Get(1) << 8;
    Stop();
    return v;
}
static u8 Last(u8 ep) {
    if(g_neo) return UsbNeoLast(ep);
    Cmd(0x40 + ep);
    return Rd();
}
static void ClearFifo(u8 ep) {
    if(g_neo) { UsbNeoClear(ep); return; }
    Cmd(ep);
    Cmd(0xf2);
}
static void Transmit(u8 ep, const u8* p, u8 n) {
    if(g_neo) { UsbNeoTransmit(ep, p, n); ++T.tx; return; }
    Cmd(ep);
    Cmd(0xf0);
    Start();
    Put(0x34);
    Put(0);
    Put(n);
    for(u8 i = 0; i < n; i++)
        Put(p[i]);
    Stop();
    Cmd(0xfa);
    T.tx++;
}
static u8 Receive(u8 ep, u8* p) {
    if(g_neo) { ++T.rx; return UsbNeoReceive(ep, p); }
    Cmd(ep);
    Cmd(0xf0);
    Start();
    Put(0x35);
    (void)Get(0);
    u8 n = Get(0);
    if(n > 8) {
        n = 8;
        T.errors++;
    }
    for(u8 i = 0; i < n; i++)
        p[i] = Get(i + 1 == n); /* Header-only FIFO reads still end the transaction. */
    Stop();
    ClearFifo(ep);
    T.rx++;
    return n;
}
static void Halt(u8 in, u8 on) {
    WriteRegister(in ? 0x44 : 0x45, on);
    if(in)
        halt_in = on;
    else
        halt_out = on;
}
static u16 Le16(const volatile u8* p) {
    return p[0] | (u16)p[1] << 8;
}
static void Reset(void) {
    T.resets++;
    configuration = 0;
    address_pending = control_status = 0;
    ctrl_left = 0;
    ctrl_zlp = 0;
    halt_in = halt_out = 0;
    if(g_neo) UsbNeoReset();
    else {
        WriteRegister(0xd1, 0x80);
        WriteRegister(0xd8, 0);
    }
    MtpReset();
    ClearFifo(4);
    ClearFifo(5);
    ClearFifo(7);
}
static void Ctrl(const u8* p, u16 n, u16 requested) {
    ctrl_source = p;
    ctrl_left = n < requested ? n : requested;
    ctrl_zlp = (ctrl_left < requested && (ctrl_left % UsbPacketSize()) == 0);
    control_status = 0;
}
static void StallControl(void) {
    WriteRegister(0x42, 1);
    WriteRegister(0x43, 1);
    ctrl_left = 0;
    ctrl_zlp = control_status = 0;
}
static void Setup(const u8* s) {
    u8 type = s[0], r = s[1];
    u16 value = Le16(s + 2), index = Le16(s + 4), len = Le16(s + 6);
    T.setups++;
    if(g_neo) UsbNeoBeginSetup(s);
    ctrl_left = 0;
    ctrl_zlp = control_status = cancel_left = 0;
    if(type == 0x80 && r == 6) {
        u8 kind = value >> 8, id = value;
        if(kind == 1 && id == 0) {
            Ctrl(devdesc, sizeof devdesc, len);
            return;
        }
        if(kind == 2 && id == 0) {
            Ctrl(cfgdesc, sizeof cfgdesc, len);
            return;
        }
        if(kind == 3) {
            if(id == 0xee && !PLAIN_PTP) {
                static const u8 os[] = {18, 3,   'M', 0,   'S', 0,   'F', 0, 'T',
                                        0,  '1', 0,   '0', 0,   '0', 0,   1, 0};
                Ctrl(os, sizeof os, len);
                return;
            }
            if(id == 0) {
                ctrlbuf[0] = 4;
                ctrlbuf[1] = 3;
                ctrlbuf[2] = 9;
                ctrlbuf[3] = 4;
                Ctrl(ctrlbuf, 4, len);
                return;
            }
            const char* text = id == 1   ? "Betawise"
                               : id == 2 ? (PLAIN_PTP ? "AlphaSmart Files PTP" : "AlphaSmart MTP")
                               : id == 3 ? (PLAIN_PTP ? "AS3KPTP1" : "AS3KMTP1")
                               : id == 4 ? (PLAIN_PTP ? "PTP" : "MTP")
                                         : 0;
            if(text) {
                u8 n = 2;
                while(*text && n < 62) {
                    ctrlbuf[n++] = *text++;
                    ctrlbuf[n++] = 0;
                }
                ctrlbuf[0] = n;
                ctrlbuf[1] = 3;
                Ctrl(ctrlbuf, n, len);
                return;
            }
        }
    }
    if(type == 0 && r == 5 && value < 128 && index == 0 && len == 0) {
        address_pending = !g_neo;
        address_value = value;
        if(g_neo) UsbNeoAddress(value);
        control_status = 1;
        return;
    }
    if(type == 0 && r == 9 && value <= 1 && index == 0 && len == 0) {
        configuration = value;
        WriteRegister(0xd8, value ? 3 : 0);
        Halt(1, 0);
        Halt(0, 0);
        MtpReset();
        ClearFifo(4);
        ClearFifo(5);
        ClearFifo(7);
        control_status = 1;
        return;
    }
    if(type == 0x80 && r == 8 && value == 0 && index == 0 && len == 1) {
        ctrlbuf[0] = configuration;
        Ctrl(ctrlbuf, 1, len);
        return;
    }
    if((type == 0x80 || type == 0x81 || type == 0x82) && r == 0 && value == 0 && len == 2) {
        ctrlbuf[0] = type == 0x82 ? (index == 0x81 ? halt_in : index == 1 ? halt_out : 0) : 0;
        ctrlbuf[1] = 0;
        Ctrl(ctrlbuf, 2, len);
        return;
    }
    if(type == 2 && (r == 1 || r == 3) && value == 0 && len == 0 && (index == 0x81 || index == 1)) {
        Halt(index == 0x81, r == 3);
        control_status = 1;
        return;
    }
    if(type == 0x21 && r == 0x64 && len == 6) {
        cancel_left = 6;
        MtpReset();
        ClearFifo(4);
        ClearFifo(5);
        return;
    }
    if(type == 0x21 && r == 0x66 && len == 0) {
        MtpReset();
        ClearFifo(4);
        ClearFifo(5);
        control_status = 1;
        return;
    }
    if(type == 0xa1 && r == 0x67 && len >= 4) {
        ctrlbuf[0] = 4;
        ctrlbuf[1] = 0;
        ctrlbuf[2] = 1;
        ctrlbuf[3] = 0x20;
        Ctrl(ctrlbuf, 4, len);
        return;
    }
    /* Microsoft OS 1.0 compatible-ID descriptor for Windows MTP binding. */
    if(!PLAIN_PTP && type == 0xc0 && r == 1 && index == 4) {
        static const u8 os[] = {40,  0, 0, 0, 0, 1, 4, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 'M', 'T',
                                'P', 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,   0};
        Ctrl(os, sizeof os, len);
        return;
    }
    if(type == 0x81 && r == 10 && value == 0 && index == 0 && len == 1) {
        ctrlbuf[0] = 0;
        Ctrl(ctrlbuf, 1, len);
        return;
    }
    if(type == 1 && r == 11 && value == 0 && index == 0 && len == 0) {
        control_status = 1;
        return;
    }
    StallControl();
}
static void ControlPoll(void) {
    u8 p[64];
    if(address_pending && control_status == 2 && !Full(3)) {
        WriteRegister(0xd1, 0x80 | address_value);
        address_pending = 0;
        control_status = 0;
    }
    if(Full(2)) {
        u8 status = Last(2);
        if(status & 0x20) {
            Cmd(2);
            Cmd(0xf1);
            Cmd(3);
            Cmd(0xf1);
        }
        u8 n = Receive(2, p);
        if((status & 0x20) && n == 8)
            Setup(p);
        else if(cancel_left) {
            cancel_left = 0;
            control_status = 1;
        }
    }
    if((ctrl_left || ctrl_zlp || control_status == 1) && !Full(3)) {
        if(ctrl_left) {
            u8 n = ctrl_left > UsbPacketSize() ? UsbPacketSize() : ctrl_left;
            Transmit(3, ctrl_source, n);
            ctrl_source += n;
            ctrl_left -= n;
            if(g_neo && !ctrl_left && !ctrl_zlp) UsbNeoControlInDone();
        } else if(ctrl_zlp) {
            Transmit(3, ctrlbuf, 0);
            ctrl_zlp = 0;
            if(g_neo) UsbNeoControlInDone();
        } else if(control_status == 1) {
            if(g_neo) UsbNeoStatusIn();
            else Transmit(3, ctrlbuf, 0);
            control_status = 2;
        }
    }
}
static void BulkPoll(void) {
    u8 p[64];
    if(!configuration)
        return;
    if(MtpCanReceive() && Full(5)) {
        (void)Last(5);
        u8 n = Receive(5, p);
        MtpReceive(p, n);
    }
    if(MtpHasOutput() && !Full(4)) {
        int n = MtpTransmit(p);
        if(n >= 0)
            Transmit(4, p, n);
    }
    if(MtpHasEvent() && !Full(7)) {
        int n = MtpEvent(p);
        if(n >= 0)
            Transmit(7, p, n);
    }
}
/* Hash only the fixed main segment, before touching ROM-specific RAM or GPIO.
 * FNV-1a is an accidental-revision guard, not a cryptographic authenticity check.
 * Source package SHA256 is recorded in USB.md and the regression fixture. */
static bool SupportedRom(void) {
    u32 hardware = 0, hash = 2166136261u;
    g_startError = 1;
    if(!CallSysInt(0, SYS_INT_GET_HW_LEVEL, &hardware) || (hardware != 1 && hardware != 2))
        return false;
    g_neo = hardware == 2;
    u32 start = g_neo ? 0x410000 : 0x4C0000;
    u32 end = g_neo ? 0x470000 : 0x500000;
    for(u32 a = start; a < end; ++a) hash = (hash ^ REG8(a)) * 16777619u;
    g_startError = 2;
    if(hash != (g_neo ? 0xCEF5154Au : 0x42ECA08Fu)) return false;
    /* Neo 3.15 chooses the older USB backend for board type 2. Do not probe
     * ISP1763 registers on that board. Chip identity is checked before takeover. */
    if(g_neo && REG8(0x41A) == 2) return false;
    UsbFilesSetNeo(g_neo);
    return true;
}

bool UsbStart(bool ptp, bool writable) {
    if(g_active || !SupportedRom())
        return false;
    g_ptp = ptp;
    g_writable = writable;
    /* Close the cached file before any allocator operation. Save folder context
     * once for the whole exclusive session, not across individual packets. */
    FileClose();
    g_startError = 3;
    u32 index = AppletFindById(FILE_MANAGER_ID);
    if(!index)
        return false;
    g_savedFolder = FileSetFolder(index, NULL);
    if(g_savedFolder < 0)
        return false;
    g_startError = 4;
    if(MtpInit()) {
        FileSetFolder(g_savedFolder, NULL);
        return false;
    }
    g_savedSleep = IsIdleSleepEnabled();
    g_savedAutoOff = IsAutoPowerOffEnabled();
    SetIdleSleepEnabled(false);
    SetAutoPowerOffEnabled(false);
    if(!g_neo) {
        g_savedDir = DIR;
        g_savedData = DATA;
        g_savedSel = SEL;
        u16 sr = MaskInterrupts();
        g_savedImr = IMR;
        IMR = g_savedImr | 0x00100000;
        RestoreInterrupts(sr);
    }
    devdesc[10] = ptp ? 0xFD : 0xFE;
    devdesc[7] = cfgdesc[22] = cfgdesc[29] = cfgdesc[36] = UsbPacketSize();
    configuration = address_pending = control_status = ctrl_zlp = 0;
    ctrl_left = cancel_left = halt_in = halt_out = 0;
    T.i2c_errors = T.errors = 0;
    if(g_neo) {
        g_startError = 5;
        if(!UsbNeoStart()) {
            FileSetFolder(g_savedFolder, NULL);
            SetIdleSleepEnabled(g_savedSleep);
            SetAutoPowerOffEnabled(g_savedAutoOff);
            return false;
        }
    } else {
        DATA &= ~6u;
        SEL |= 6;
        Lines(1, 1);
        Cmd(0xF3);
        Start();
        Put(0x34);
        Put(0x91);
        Put(3);
        Stop();
        WriteRegister(0xD1, 0x80);
        WriteRegister(0xD8, 0);
    }
    g_active = 1;
    g_startError = 5;
    if(T.i2c_errors) {
        UsbStop();
        return false;
    }
    g_startError = 0;
    return true;
}

void UsbPoll(void) {
    if(!g_active)
        return;
    ++T.polls;
    u16 pending = Irq();
    if(pending & 0x4000)
        Reset();
    ControlPoll();
    BulkPoll();
}

void UsbStop(void) {
    if(!g_active)
        return;
    /* Disconnect first; never resume an old host configuration. The user must
     * unplug before returning to native firmware USB operation. */
    if(g_neo) UsbNeoStop();
    else {
        Cmd(0xF3);
        Start();
        Put(0x34);
        Put(0x81);
        Put(3);
        Stop();
        WriteRegister(0xD8, 0);
    }
    MtpReset();
    FileClose();
    FileSetFolder(g_savedFolder, NULL);
    if(!g_neo) {
        DATA = g_savedData;
        SEL = g_savedSel;
        DIR = g_savedDir;
        /* Keyboard polling may change other IMR bits while we own USB. Restore
         * only our source, preserving those unrelated changes. */
        u16 sr = MaskInterrupts();
        IMR = (IMR & ~0x00100000u) | (g_savedImr & 0x00100000u);
        RestoreInterrupts(sr);
    }
    SetIdleSleepEnabled(g_savedSleep);
    SetAutoPowerOffEnabled(g_savedAutoOff);
    configuration = 0;
    g_active = 0;
}
