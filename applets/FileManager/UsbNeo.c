#include "os3k.h"
#include "UsbNeo.h"

/* ISP1763A Rev04, sections 9 and 11. Native Neo 3.15 IRQ5 wrapper calls
 * callback 48B6 with RTS convention; our RAM thunk supplies the applet's A5. */
#define USB(offset) (*(volatile uint16_t*)(0x02000000u + (offset)))
#define IMR (*(volatile uint32_t*)0xFFFFF304u)
#define CALLBACK (*(volatile uint32_t*)0x48B6u)
#define IRQ_BIT UINT32_C(0x00100000)
#define INTERRUPTS 0xBD81u

static bool g_owned, g_setupPending, g_controlOut, g_controlIn, g_statusIn, g_finishIn;
static volatile uint32_t g_events;
static volatile uint32_t g_irqCount, g_irqFlags;
static volatile uint16_t g_irqSr;
static uint32_t g_savedCallback, g_savedMask;
static uint16_t g_savedMode, g_savedDeviceLo, g_savedDeviceHi, g_savedHost;
static uint16_t g_savedOtg, g_savedTest, g_savedInterruptConfig;
static uint8_t g_irqEntry[18] __attribute__((aligned(2)));

static uint16_t Critical(void) {
    uint16_t sr;
    __asm__ volatile("move.w %%sr,%0\n\tori.w #0x0700,%%sr" : "=d"(sr) : : "cc", "memory");
    return sr;
}
static void Restore(uint16_t sr) {
    __asm__ volatile("move.w %0,%%sr" : : "d"(sr) : "cc", "memory");
}
static void Big32(volatile uint8_t* bytes, uint32_t value) {
    bytes[0] = value >> 24;
    bytes[1] = value >> 16;
    bytes[2] = value >> 8;
    bytes[3] = value;
}

static void UsbNeoIrqBody(void) {
    uint16_t sr;
    __asm__ volatile("move.w %%sr,%0" : "=d"(sr));
    uint32_t flags = USB(0x18) | ((uint32_t)USB(0x1A) << 16);
    USB(0x18) = flags;
    USB(0x1A) = flags >> 16;
    g_events |= flags;
    g_irqFlags |= flags;
    g_irqSr = sr;
    ++g_irqCount;
}

static uint8_t Index(uint8_t endpoint) {
    if(endpoint == 2) return g_setupPending ? 0x20 : 0;
    if(endpoint == 3) return 1;
    if(endpoint == 4) return 3;
    if(endpoint == 5) return 2;
    return 5; /* common endpoint 7 is interrupt EP2 IN */
}
static void Select(uint8_t endpoint) {
    USB(0x2C) = Index(endpoint);
}

void UsbNeoClear(uint8_t endpoint) {
    Select(endpoint);
    USB(0x28) = 0x10;
    if(endpoint == 2) {
        g_setupPending = false;
        g_controlOut = false;
    }
    if(endpoint == 3) g_controlIn = g_statusIn = g_finishIn = false;
}
void UsbNeoStall(uint8_t endpoint, bool stalled) {
    Select(endpoint);
    if(!stalled && endpoint > 3) {
        uint16_t type = USB(8);
        USB(8) = type & ~8u;
        USB(8) = type; /* reset data toggle */
    }
    USB(0x28) = stalled ? 1 : 0x10;
}
void UsbNeoConfigure(bool configured) {
    static const uint8_t endpoints[] = {2, 3, 5};
    for(unsigned i = 0; i < sizeof endpoints; ++i) {
        USB(0x2C) = endpoints[i];
        USB(8) = 0;
        USB(0x28) = 0x10;
        USB(4) = 64;
        USB(8) = configured ? (endpoints[i] == 5 ? 0x0B : 0x0A) : 0;
    }
}
void UsbNeoReset(void) {
    g_setupPending = g_controlOut = g_controlIn = g_statusIn = g_finishIn = false;
    USB(0x7C) = 0xAA37;
    USB(0x84) = 0x10; /* FORCEFS; descriptors use full-speed 64-byte packets */
    USB(0) = 0x80;
    UsbNeoConfigure(false);
    USB(0x14) = INTERRUPTS;
    USB(0x16) = 0;
}
void UsbNeoAddress(uint8_t address) {
    /* Silicon commits the wire address after the STATUS IN acknowledgment. */
    USB(0) = 0x80 | address;
}

bool UsbNeoStart(void) {
    if(g_owned || USB(0x70) != 0x6320 || USB(0x72) != 0x0017) return false;
    uint16_t sr = Critical();
    g_savedCallback = CALLBACK;
    if(g_savedCallback && g_savedCallback != 0x41FF82u) {
        Restore(sr);
        return false;
    }
    g_savedMask = IMR;
    g_savedMode = USB(0x0C);
    g_savedDeviceLo = USB(0x14);
    g_savedDeviceHi = USB(0x16);
    g_savedHost = USB(0xD6);
    g_savedOtg = USB(0xE4);
    g_savedTest = USB(0x84);
    g_savedInterruptConfig = USB(0x10);
    IMR |= IRQ_BIT;
    USB(0xE6) = 1; /* disconnect D+ pull-up before changing ownership */
    USB(0x14) = USB(0x16) = USB(0xD6) = 0;
    USB(0x0C) = 0x80; /* clock on, global DC interrupt disabled */
    USB(0x18) = USB(0x1A) = 0xFFFF;
    uint32_t a5;
    __asm__ volatile("move.l %%a5,%0" : "=d"(a5));
    /* move.l a5,-(sp); movea.l #owner,a5; jsr body; movea.l (sp)+,a5; rts */
    g_irqEntry[0] = 0x2F; g_irqEntry[1] = 0x0D;
    g_irqEntry[2] = 0x2A; g_irqEntry[3] = 0x7C;
    Big32(g_irqEntry+4, a5);
    g_irqEntry[8] = 0x4E; g_irqEntry[9] = 0xB9;
    Big32(g_irqEntry+10, (uint32_t)UsbNeoIrqBody);
    g_irqEntry[14] = 0x2A; g_irqEntry[15] = 0x5F;
    g_irqEntry[16] = 0x4E; g_irqEntry[17] = 0x75;
    __asm__ volatile("" : : : "memory");
    CALLBACK = (uint32_t)g_irqEntry;
    g_events = g_irqCount = g_irqFlags = 0;
    g_irqSr = 0;
    /* Pure peripheral; disable VBUS drive/charge and both data pull-downs. */
    USB(0xE6) = 0x7F;
    USB(0xE4) = 0x480;
    USB(0x10) = 0x54 | ((USB(0xB6) >> 2) & 1); /* ACK-only, level IRQ */
    for(unsigned ep = 2; ep < 16; ++ep) {
        USB(0x2C) = ep;
        USB(8) = 0;
        USB(0x28) = 0x10;
    }
    UsbNeoReset();
    g_owned = true;
    USB(0x0C) = 0x88; /* CLKAON | GLINTENA, no reserved connection bit */
    IMR &= ~IRQ_BIT;
    USB(0xE4) = 1;
    Restore(sr);
    return true;
}

void UsbNeoStop(void) {
    if(!g_owned) return;
    uint16_t sr = Critical();
    IMR |= IRQ_BIT;
    USB(0xE6) = 1;
    USB(0x14) = USB(0x16) = 0;
    USB(0x18) = USB(0x1A) = 0xFFFF;
    USB(0) = 0;
    UsbNeoConfigure(false);
    /* No RAM callback can remain registered after the applet gives up focus. */
    CALLBACK = g_savedCallback;
    USB(0xD6) = g_savedHost;
    USB(0x10) = g_savedInterruptConfig;
    USB(0x84) = g_savedTest;
    USB(0xE6) = 0xFFFF;
    USB(0xE4) = g_savedOtg & ~1u; /* intentionally disconnected */
    USB(0x14) = g_savedDeviceLo;
    USB(0x16) = g_savedDeviceHi;
    USB(0x0C) = g_savedMode & 0x02FCu;
    IMR = (IMR & ~IRQ_BIT) | (g_savedMask & IRQ_BIT);
    g_events = 0;
    g_owned = false;
    Restore(sr);
}

uint16_t UsbNeoPoll(void) {
    uint16_t sr = Critical();
    uint32_t flags = g_events;
    g_events = 0;
    Restore(sr);
    if(flags & 0x100) {
        g_setupPending = true;
        g_controlIn = g_controlOut = g_statusIn = g_finishIn = false;
    } else {
        if(flags & 0x400) g_controlOut = true;
        if(flags & 0x800) {
            g_controlIn = false;
            if(g_finishIn) {
                USB(0x2C) = 0;
                USB(0x28) = 2; /* hardware STATUS OUT acknowledgment */
                g_finishIn = false;
            }
        }
    }
    return flags & 1 ? 0x4000 : 0;
}
bool UsbNeoFull(uint8_t endpoint) {
    if(endpoint == 2) return g_setupPending || g_controlOut;
    if(endpoint == 3) {
        if(g_statusIn) {
            USB(0x2C) = 1;
            if(!(USB(0x28) & 2)) g_statusIn = false;
        }
        return g_controlIn || g_statusIn;
    }
    Select(endpoint);
    return (USB(0x1E) & 3) != 0;
}
uint8_t UsbNeoLast(uint8_t endpoint) {
    return endpoint == 2 && g_setupPending ? 0x20 : 0;
}
uint8_t UsbNeoReceive(uint8_t endpoint, uint8_t* bytes) {
    Select(endpoint);
    uint16_t length = USB(0x1C);
    uint8_t n = length > 64 ? 64 : length;
    for(uint8_t i = 0; i < n; i += 2) {
        uint16_t word = USB(0x20);
        bytes[i] = word;
        if(i+1 < n) bytes[i+1] = word >> 8;
    }
    USB(0x28) = 0x10;
    if(endpoint == 2) g_setupPending = g_controlOut = false;
    return n;
}
void UsbNeoTransmit(uint8_t endpoint, const uint8_t* bytes, uint8_t count) {
    Select(endpoint);
    if(endpoint == 3) { USB(0x28) = 4; g_controlIn = true; }
    USB(0x1C) = count;
    for(uint8_t i = 0; i < count; i += 2) {
        uint16_t word = bytes[i];
        if(i+1 < count) word |= (uint16_t)bytes[i+1] << 8;
        USB(0x20) = word;
    }
    USB(0x28) = endpoint == 3 ? 12 : 8;
}
void UsbNeoBeginSetup(const uint8_t* setup) {
    if(!(setup[0] & 0x80) && (setup[6] || setup[7])) {
        USB(0x2C) = 0;
        USB(0x28) = 4; /* arm control OUT data */
    }
}
void UsbNeoControlInDone(void) {
    g_finishIn = true;
}
void UsbNeoStatusIn(void) {
    USB(0x2C) = 1;
    USB(0x28) = 2;
    g_statusIn = true;
}
