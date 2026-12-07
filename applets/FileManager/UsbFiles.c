/* AS3000 3.01 / Neo 3.15 native metadata adapter. These addresses are
 * ROM-specific: UsbStart verifies the fixed main-ROM fingerprint before entry.
 * FOLDERS selects the native table, not a copied export directory.
 */
#include "UsbFiles.h"
static bool g_neoFiles;
void UsbFilesSetNeo(bool neo) { g_neoFiles = neo; }
#define RAM_END (g_neoFiles ? 0x80000u : 0x40000u)
#define FLASH_END (g_neoFiles ? 0x800000u : 0x500000u)
#define APP_TABLE (g_neoFiles ? 0xE0Au : 0xD82u)
#define FOLDERS (g_neoFiles ? 0xFD2u : 0xF42u)
#define CLIPBOARD (g_neoFiles ? 0x34DAu : 0x344Au)
#define HEAP_END (g_neoFiles ? 0x35DEu : 0x354Eu)
#define HEAP_START (g_neoFiles ? 0x1509Cu : 0x4558u)
#define LAST_FILE (g_neoFiles ? 0x34D6u : 0x3446u)
#define FIRST_FILE (g_neoFiles ? 0x10D2u : 0x1042u)
#define STRIDE 0x48u
#ifndef ASFS_HOST
uint8_t UsbFilesMemoryByte(uint32_t address) {
    return *(const volatile uint8_t*)address;
}
#endif
static uint16_t Be16(uint32_t a) {
    return (uint16_t)UsbFilesMemoryByte(a) << 8 | UsbFilesMemoryByte(a + 1);
}
static uint32_t Be32(uint32_t a) {
    return (uint32_t)Be16(a) << 16 | Be16(a + 2);
}
static int RamRange(uint32_t a, uint32_t n) {
    return a >= 0x400u && a < RAM_END && n <= RAM_END - a;
}
static int FileRange(uint32_t a, uint32_t n) {
    if(!n)
        return !a || a < RAM_END;
    if(!RamRange(a, n))
        return 0;

    return 1;
}
static uint8_t BoundedLength(uint32_t a, uint8_t limit) {
    uint8_t n = 0;
    while(n < limit && UsbFilesMemoryByte(a + n))
        n++;
    return n;
}
static int RawFolder(uint16_t app, uint32_t* table, uint16_t* count) {
    if(app >= ASFS_APPS)
        return -1;
    *table = Be32(FOLDERS + (uint32_t)app * 8);
    *count = UsbFilesMemoryByte(FOLDERS + (uint32_t)app * 8 + 4);
    if(*count && (!FileRange(*table, (uint32_t)*count * STRIDE) || (*table & 1)))
        return -1;
    return 0;
}
/* Clipboard is working state, not an exported document. Exclude both its
 * actual global record and its reserved ID, even inside an applet table. */
static int DocumentRecord(uint32_t record) {
    return record != Be32(CLIPBOARD) && Be16(record + 0x44) != 0x00cb &&
           !UsbFilesMemoryByte(record + 0x18); /* Password-protected records stay private. */
}
int UsbFilesFolder(uint16_t app, struct UsbFilesFolder* out) {
    uint32_t table;
    uint16_t count;
    if(RawFolder(app, &table, &count))
        return -1;
    out->table = table;
    out->count = 0;
    out->app_id = 0;
    out->present = 0;
    for(uint16_t i = 0; i < count; i++)
        if(DocumentRecord(table + (uint32_t)i * STRIDE))
            out->count++;
    out->name.address = 0;
    out->name.length = 3;
    out->name.literal = 3; /* APP fallback */
    uint32_t header = Be32(APP_TABLE + (uint32_t)app * 4);
    if(header && header != 0xffffffffu) {
        if(header < 0x400000u || header > FLASH_END - 0x94u || (header & 1) || Be32(header) != 0xc0ffeeadu)
            return -1;
        out->app_id = Be16(header + 0x14);
        out->name.address = header + 0x18;
        out->name.length = BoundedLength(header + 0x18, 36);
        out->name.literal = 0;
        out->present = 1;
    }
    if(count)
        out->present = 1; /* Do not silently omit files with a missing applet. */
    if(app == 0) {
        out->present = 1;
        out->name.length = 6;
        out->name.literal = 1;
    }
    return 0;
}
int UsbFilesFile(uint16_t app, uint16_t index, struct UsbFilesFile* out) {
    uint32_t table;
    uint16_t count;
    if(RawFolder(app, &table, &count))
        return -1;
    uint32_t record = 0;
    uint16_t ordinal = 0;
    for(uint16_t i = 0; i < count; i++) {
        uint32_t candidate = table + (uint32_t)i * STRIDE;
        if(!DocumentRecord(candidate))
            continue;
        if(ordinal++ == index) {
            record = candidate;
            break;
        }
    }
    if(!record)
        return -1;
    out->address = Be32(record);
    out->length = Be32(record + 4);
    out->capacity = Be32(record + 12);
    out->flags = Be32(record + 0x20);
    out->id = Be16(record + 0x44);
    out->tag = Be16(record + 0x46);
    if(out->length > out->capacity || (out->capacity && !RamRange(out->address, out->capacity)) ||
       !FileRange(out->address, out->length))
        return -1;
    out->name.address = record + 0x34;
    out->name.length = BoundedLength(record + 0x34, 16);
    out->name.literal = 0;
    return 0;
}
uint8_t UsbFilesNameByte(const struct UsbFilesName* name, uint16_t index) {
    if(index >= name->length)
        return 0;
    if(name->literal == 1)
        return (uint8_t) "System"[index];
    if(name->literal == 3)
        return (uint8_t) "APP"[index];
    return UsbFilesMemoryByte(name->address + index);
}
int UsbFilesBytes(uint32_t address, uint8_t* destination, uint16_t count) {
    if(!FileRange(address, count))
        return -1;
    while(count--)
        *destination++ = UsbFilesMemoryByte(address++);
    return 0;
}
static uint32_t Mix(uint32_t h, uint32_t v) {
    return ((h << 5) | (h >> 27)) ^ v;
}
uint32_t UsbFilesMetadataHash(void) {
    uint32_t h = 0x41534653u;
    for(uint16_t a = 0; a < ASFS_APPS; a++) {
        struct UsbFilesFolder folder;
        if(UsbFilesFolder(a, &folder))
            return 0;
        h = Mix(h, folder.table);
        h = Mix(h, folder.count);
        h = Mix(h, folder.app_id);
        h = Mix(h, folder.present);
        for(uint16_t n = 0; n < folder.name.length; n++)
            h = Mix(h, UsbFilesNameByte(&folder.name, n));
        if(!folder.present)
            continue;
        for(uint16_t i = 0; i < folder.count; i++) {
            struct UsbFilesFile file;
            if(UsbFilesFile(a, i, &file))
                return 0;
            h = Mix(h, file.address);
            h = Mix(h, file.length);
            h = Mix(h, file.capacity);
            h = Mix(h, file.flags);
            h = Mix(h, file.id);
            h = Mix(h, file.tag);
            for(uint16_t n = 0; n < file.name.length; n++)
                h = Mix(h, UsbFilesNameByte(&file.name, n));
        }
    }
    return h ? h : 1;
}

uint32_t UsbFilesTotalSpace(void) {
    uint32_t ceiling = Be32(HEAP_END);
    return ceiling >= HEAP_START && ceiling <= RAM_END ? ceiling - HEAP_START : 0;
}

uint32_t UsbFilesFreeSlots(void) {
    uint32_t last = Be32(LAST_FILE), slots = 127;
    while(last > FIRST_FILE && slots) {
        last -= 72;
        --slots;
    }
    return slots;
}
