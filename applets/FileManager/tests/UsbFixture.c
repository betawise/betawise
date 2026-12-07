/* Synthetic metadata and allocator peer; no device or saved session access.
 * The responder and native reader are the production C sources. */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include "os3k.h"

static uint8_t ram[0x40000], flash[0x100000];
static uint32_t folder, nextAddress;
static bool writable, ptp, raw;
static unsigned count;
static uint8_t packetSize = 8;

uint8_t UsbFilesMemoryByte(uint32_t a) {
    if(a < sizeof ram) return ram[a];
    if(a >= 0x400000 && a < 0x500000) return flash[a - 0x400000];
    return 0;
}
static void Put16(uint32_t a, uint16_t n) { ram[a] = n >> 8; ram[a+1] = n; }
static void Put32(uint32_t a, uint32_t n) { Put16(a, n >> 16); Put16(a+2, n); }
static uint32_t Get32(uint32_t a) {
    return (uint32_t)ram[a]<<24 | (uint32_t)ram[a+1]<<16 |
           (uint32_t)ram[a+2]<<8 | ram[a+3];
}
static uint32_t Record(unsigned index) { return 0x1042 + index * 72; }
static void Publish(void) {
    Put32(0xF4A, 0x1042); ram[0xF4E] = count;
    Put32(0x3446, 0x1042 + count*72);
}
uint8_t UsbPacketSize(void) { return packetSize; }
void FixturePacketSize(uint8_t size) { packetSize = size; }
bool UsbIsPtp(void) { return ptp; }
bool UsbWritable(void) { return writable; }
bool UsbRawEnabled(void) { return raw; }
int32_t FileSetFolder(uint32_t a, uint32_t* unused) {
    (void)unused;
    if(a != 1) return -7;
    uint32_t old = folder; folder = a; return old;
}
void FileClose(void) {}
uint32_t FileGetFreeSpace(void) { return 0x30000 - nextAddress; }
int32_t FileCreate(uint8_t a, const char* name, uint32_t b, uint32_t length) {
    (void)a; (void)b;
    if(folder != 1 || count >= 100 || length > FileGetFreeSpace()) return -1;
    uint32_t r = Record(count++);
    memset(ram+r, 0, 72);
    Put32(r, nextAddress); Put32(r+12, length);
    nextAddress += length;
    strncpy((char*)ram+r+0x34, name, 15);
    Put16(r+0x44, count); Publish(); return count;
}
int32_t FileWriteBuffer(uint16_t id, const void* bytes, uint32_t n, uint32_t mode) {
    if(folder != 1 || !id || id > count || mode != 1) return -1;
    uint32_t r = Record(id-1), len = Get32(r+4);
    if(n > Get32(r+12)-len) return -1;
    memcpy(ram+Get32(r)+len, bytes, n); Put32(r+4, len+n); return n;
}
int32_t FileTestFlags(uint16_t id, uint32_t mask) {
    if(!id || id > count) return -1;
    return Get32(Record(id-1)+0x20) & mask;
}
int32_t FileDelete(uint16_t id) {
    if(folder != 1 || !id || id > count) return -1;
    memmove(ram+Record(id-1), ram+Record(id), (count-id)*72);
    --count;
    for(unsigned i=0; i<count; ++i) Put16(Record(i)+0x44, i+1);
    Publish(); return 0;
}
void FixtureInit(int isPtp, int isWritable) {
    memset(ram, 0, sizeof ram); memset(flash, 0, sizeof flash);
    folder = 1; count = 0; nextAddress = 0x5000;
    ptp = isPtp; writable = isWritable; raw = false;
    flash[0x8000]=0xC0; flash[0x8001]=0xFF;
    flash[0x8002]=0xEE; flash[0x8003]=0xAD;
    memcpy(flash+0x8018, "Fixture", 8); Put32(0xD86, 0x408000);
    Put32(0x354E, 0x30000);
    int32_t id = FileCreate(0, "FIRST.BIN", 0, 9);
    FileWriteBuffer(id, "123456789", 9, 1);
    FileCreate(0, "SECRET.BIN", 0, 0);
    ram[Record(1)+0x18] = 'x';
    id = FileCreate(0, "SPECIAL.BIN", 0, 0);
    Put32(Record(id-1)+0x20, 1);
}
unsigned FixtureCount(void) { return count; }

void FixtureRejectFolder(void) {
    /* A valid installed applet with an empty folder rejected by native -7. */
    memcpy(flash+0x9000, flash+0x8000, 0x94);
    memcpy(flash+0x9018, "Empty", 6);
    Put32(0xD8A, 0x409000);
}

void FixtureOwner(uint16_t id, int rawEnabled) {
    flash[0x8014] = id >> 8; flash[0x8015] = id;
    raw = rawEnabled;
}

int32_t FileOpen(uint16_t id, unsigned unused) {
    (void)unused;
    return id && id <= count ? id : -1;
}
int32_t FileQuerySize(uint16_t id) {
    return id && id <= count ? (int32_t)Get32(Record(id-1)+4) : -1;
}
int32_t FileAccessTag(uint16_t id, uint16_t tag, uint16_t* result) {
    if(!id || id > count) return -1;
    uint32_t a = Record(id-1)+0x46;
    if(result) *result = ((uint16_t)ram[a]<<8) | ram[a+1];
    else Put16(a, tag);
    return 0;
}
int32_t TextEditorInit(TextEditor_t* editor, uint16_t id, unsigned flags, uint32_t max,
                       uint16_t x, uint16_t y, uint16_t w, uint16_t h) {
    (void)max; (void)x; (void)y; (void)w; (void)h;
    if(!id || id > count) return -1;
    uint32_t r = Record(id-1);
    if(flags && !(Get32(r+0x20)&4)) return -1;
    editor->file_id = id; editor->read_only = flags & TEXT_EDITOR_READ_ONLY;
    if(!flags) Put32(r+0x20, Get32(r+0x20)|4);
    return 0;
}
int32_t TextScanInit(TextEditor_t* editor, TextScan_t* scan, unsigned unused) {
    (void)unused;
    scan->editor = editor; scan->offset = scan->flags = 0; return 0;
}
uint32_t TextScanRead(TextScan_t* scan, uint32_t maximum, uint8_t* output,
                      bool reverse, unsigned mode, bool hidden, bool protected,
                      bool forms, bool sensitive, const char* needle) {
    (void)reverse; (void)mode; (void)protected; (void)forms; (void)sensitive; (void)needle;
    uint32_t r = Record(scan->editor->file_id-1), length = Get32(r+4), n = 0;
    const uint8_t* data = ram+Get32(r);
    while(scan->offset < length && n < maximum) {
        uint8_t c = data[scan->offset++];
        if(c == 0xB1 || c == 0xB2) {
            uint8_t mask = data[scan->offset];
            if(c == 0xB1) scan->flags |= mask; else scan->flags &= ~mask;
            scan->offset += 2; continue;
        }
        if(c == 0xBF) { scan->offset += data[scan->offset]-1; continue; }
        if(c == 0xA7 || c == 0x8F) continue;
        if(c == 0xB0) { c = data[scan->offset]; scan->offset += 2; }
        if(hidden && (scan->flags&1)) continue;
        if(c == 0x81) c = ' ';
        output[n++] = c;
    }
    return n;
}
int32_t TextScanInsert(TextScan_t* scan, void* data, uint32_t count, unsigned mode) {
    (void)mode;
    if(scan->editor->read_only) return -1;
    for(uint32_t i=0; i<count; ++i) {
        uint8_t c = ((uint8_t*)data)[i], bytes[3] = {0xB0, c, 0xB0};
        bool quote = c == 0x8F || (c >= 0xA1 && c <= 0xBF);
        uint32_t n = quote ? 3 : 1;
        if(FileWriteBuffer(scan->editor->file_id, quote ? bytes : &c, n, 1) != (int32_t)n)
            return -1;
    }
    return 0;
}
int32_t TextEditorSavePosition(TextEditor_t* unused) { (void)unused; return 0; }

void FixtureEncoded(const uint8_t* bytes, uint32_t length) {
    uint32_t r = Record(0), address = Get32(r);
    memcpy(ram+address, bytes, length);
    Put32(r+4, length); Put32(r+12, length); Put32(r+0x20, 4);
    if(nextAddress < address+length) nextAddress = address+length;
}
