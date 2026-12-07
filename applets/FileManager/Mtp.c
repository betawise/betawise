#include "os3k.h"
#include "Usb.h"
/* Minimal native-object MTP responder. AS3000 3.01; foreground polling only.
 * No disk image or whole-file upload buffer. No other native writers may run.
 * Object properties/extensions are deliberately not advertised: ObjectInfo is
 * the metadata API, as in jacobly0/transfer. All multibyte wire values are LE. */
#include "Mtp.h"
#include "UsbFiles.h"
#include "UsbText.h"
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#ifndef PLAIN_PTP
#define PLAIN_PTP UsbIsPtp()
#endif
#ifndef WRITABLE
#define WRITABLE 1
#endif
#define STORAGE 0x10001u
#define FOLDER(a) (0x10000u + (a))
#define MAX_HANDLES 256u
#define OK 0x2001
static u8 header[32], dataset[384], response[24];
static u16 used, built, opcode;
static u32 transaction, session, params[5], remaining, txoff, txsize, file_address;
static u8 phase, source, need_zlp, response_zlp;
enum { COMMAND, OUTPUT, INPUT };
enum { BUFFER, FILE_BYTES, HANDLES, TEXT_BYTES };
enum { NATIVE_VIEW, TEXT_VIEW, RAW_VIEW };
static u32 filter_parent, filter_format;
static u16 response_len, response_off;
#if WRITABLE
static u16 result;
static u8 rxkind;
/* Monotonic session handles; tombstones are never reused within a session.
 * Ordinals are updated after native table compaction/ID renumbering. */
static struct {
    u16 app, index;
    u8 kind, markdown;
    u32 length;
} handles[MAX_HANDLES];
static u32 handle_count;
static struct {
    u32 size, handle, rawHandle;
    u16 app, id, index;
    u8 valid, created, converted;
    char name[16];
} upload;
static u8 write_buffer[128];
static u16 write_used;
static u8 event_bytes[16], event_used, event_left, event_zlp;
static int SelectFolder(u16 a) {
    FileClose();
    return FileSetFolder(a, 0) < 0 ? -1 : 0;
}
#else
#define handle_count 0u
#endif
static u16 Get16(const volatile u8* p) {
    return p[0] | (u16)p[1] << 8;
}
static u32 Get32(const volatile u8* p) {
    return p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24;
}
static void Put16(volatile u8* p, u16 v) {
    p[0] = v;
    p[1] = v >> 8;
}
static void Put32(volatile u8* p, u32 v) {
    Put16(p, v);
    Put16(p + 2, v >> 16);
}
static void B8(u8 v) {
    if(built < sizeof dataset)
        dataset[built++] = v;
}
static void B16(u16 v) {
    B8(v);
    B8(v >> 8);
}
static void B32(u32 v) {
    B16(v);
    B16(v >> 16);
}
static void B64(u32 v) {
    B32(v);
    B32(0);
}
static void Str(const char* s) {
    u16 n = 0;
    while(s[n])
        n++;
    B8(n + 1);
    for(u16 i = 0; i < n; i++)
        B16((u8)s[i]);
    B16(0);
}
static void Name(const struct UsbFilesName* n) {
    B8(n->length + 1);
    for(u16 i = 0; i < n->length; i++)
        B16(UsbFilesNameByte(n, i));
    B16(0);
}
static int FolderHandle(u32 h, u16* a) {
    if(h < 0x10000 || h >= 0x10020)
        return -1;
    *a = h - 0x10000;
    struct UsbFilesFolder f;
    return UsbFilesFolder(*a, &f) || !f.present ? -1 : 0;
}
static int FileHandle(u32 h, u16* a, u16* i, struct UsbFilesFile* f) {
#if WRITABLE
    if(!h || h > handle_count || handles[h - 1].app == 0xffff)
        return -1;
    *a = handles[h - 1].app;
    *i = handles[h - 1].index;
#else
    if(!h || h >= 0x10000)
        return -1;
    h--;
    *a = h >> 8;
    *i = h & 255;
#endif
    return UsbFilesFile(*a, *i, f);
}
static u8 Lower(u8 c) {
    return c >= 'A' && c <= 'Z' ? c + 32 : c;
}
static bool EndsWith(const char* name, const char* suffix) {
    u16 n = strlen(name), m = strlen(suffix);
    if(n < m)
        return false;
    for(u16 i = 0; i < m; ++i)
        if(Lower(name[n - m + i]) != suffix[i])
            return false;
    return true;
}
static u16 StemLength(const char* name) {
    u16 n = strlen(name);
    if(EndsWith(name, ".txt") || EndsWith(name, ".raw"))
        return n - 4;
    if(EndsWith(name, ".md"))
        return n - 3;
    return n;
}
static void ExportName(const struct UsbFilesFile* file, u8 kind, bool markdown, char* name) {
    u16 n = 0;
    while(n < file->name.length && n < 15) {
        name[n] = UsbFilesNameByte(&file->name, n);
        ++n;
    }
    name[n] = 0;
    if(!n) {
        const char* fallback = "File-0000";
        while(fallback[n]) {
            name[n] = fallback[n];
            ++n;
        }
        const char* hex = "0123456789ABCDEF";
        for(u8 i = 0; i < 4; ++i)
            name[5 + i] = hex[(file->id >> (12 - 4 * i)) & 15];
        name[n] = 0;
    }
    if(kind == NATIVE_VIEW)
        return;
    n = StemLength(name);
    const char* suffix = kind == RAW_VIEW ? ".raw" : markdown ? ".md" : ".txt";
    while(*suffix)
        name[n++] = *suffix++;
    name[n] = 0;
}
static u16 Format(u32 h, const struct UsbFilesFile* file) {
    if(handles[h - 1].kind == TEXT_VIEW)
        return 0x3004;
    if(handles[h - 1].kind == RAW_VIEW)
        return 0x3000;
    char name[24] __attribute__((aligned(2)));
    ExportName(file, NATIVE_VIEW, false, name);
    return EndsWith(name, ".txt") || EndsWith(name, ".md") ? 0x3004 : 0x3000;
}
static u32 MutationMask(u32 handle) {
    /* Flag 04 is the native text/editor flag, not read-only. Keep unresolved
     * special-file bits guarded; raw aliases remain immutable separately. */
    return handles[handle - 1].kind == TEXT_VIEW ? 0x09 : 0x0D;
}
static u32 MatchingHandle(u32 ordinal) {
    for(u16 a = 0; a < 32; ++a) {
        struct UsbFilesFolder folder;
        if(UsbFilesFolder(a, &folder) || !folder.present)
            continue;
        if((!filter_format || filter_format == 0x3001) &&
           (filter_parent == 0 || filter_parent == 0xffffffffu) && ordinal-- == 0)
            return FOLDER(a);
        if(filter_parent != 0 && filter_parent != FOLDER(a))
            continue;
        for(u16 h = 0; h < handle_count; ++h) {
            if(handles[h].app != a)
                continue;
            struct UsbFilesFile file;
            if(UsbFilesFile(a, handles[h].index, &file))
                continue;
            if(filter_format && filter_format != Format(h + 1, &file))
                continue;
            if(ordinal-- == 0)
                return h + 1;
        }
    }
    return 0;
}
static u32 MatchingCount(void) {
    u32 n = 0;
    while(MatchingHandle(n))
        n++;
    return n;
}
static void MakeResponse(u16 code, const u32* p, u8 count) {
    response_len = 12 + 4 * count;
    response_off = 0;
    response_zlp = (response_len % UsbPacketSize()) == 0;
    Put32(response, response_len);
    Put16(response + 4, 3);
    Put16(response + 6, code);
    Put32(response + 8, transaction);
    for(u8 i = 0; i < count; i++)
        Put32(response + 12 + 4 * i, p[i]);
}
static void Reply(u16 code) {
    MakeResponse(code, 0, 0);
    remaining = txsize = 0;
    txoff = 0;
    need_zlp = 0;
    phase = OUTPUT;
}
static void DataStart(u8 src, u32 n) {
    source = src;
    txsize = n + 12;
    txoff = 0;
    need_zlp = (txsize % UsbPacketSize()) == 0;
    phase = OUTPUT;
    MakeResponse(OK, 0, 0);
}
#if WRITABLE
static void QueueEvent(u16 code, u32 h) {
    if(event_left || event_zlp)
        return;
    Put32(event_bytes, 16);
    Put16(event_bytes + 4, 4);
    Put16(event_bytes + 6, code);
    Put32(event_bytes + 8, transaction);
    Put32(event_bytes + 12, h);
    event_used = 0;
    event_left = 16;
    event_zlp = (16 % UsbPacketSize()) == 0;
}
static void IndicesDeleted(u16 a, u16 i) {
    for(u16 h = 0; h < handle_count; h++)
        if(handles[h].app == a) {
            if(handles[h].index == i)
                handles[h].app = 0xffff;
            else if(handles[h].index > i)
                handles[h].index--;
        }
}
static void DiscardUpload(void) {
    if(upload.created) {
        struct UsbFilesFolder f;
        if(!UsbFilesFolder(upload.app, &f) && f.count && !SelectFolder(upload.app)) {
            if(FileDelete(upload.id) == 0)
                IndicesDeleted(upload.app, upload.index);
        }
    }
    upload.valid = upload.created = 0;
    write_used = 0;
}
static int AddHandle(u16 app, u16 index, u8 kind, u32 length, bool markdown) {
    if(handle_count == MAX_HANDLES)
        return -1;
    handles[handle_count].app = app;
    handles[handle_count].index = index;
    handles[handle_count].kind = kind;
    handles[handle_count].length = length;
    handles[handle_count++].markdown = markdown;
    return 0;
}
static int Rebuild(void) {
    handle_count = 0;
    for(u16 a = 0; a < 32; ++a) {
        struct UsbFilesFolder folder;
        if(UsbFilesFolder(a, &folder))
            return -1;
        bool converted = UsbTextOwner(a);
        for(u16 i = 0; i < folder.count; ++i) {
            struct UsbFilesFile file;
            if(UsbFilesFile(a, i, &file))
                return -1;
            if(converted) {
                u32 length;
                bool markdown;
                if(!UsbTextMeasure(a, &file, &length, &markdown) &&
                   AddHandle(a, i, TEXT_VIEW, length, markdown))
                    return -1;
                if(UsbRawEnabled() && AddHandle(a, i, RAW_VIEW, file.length, false))
                    return -1;
            } else if(AddHandle(a, i, NATIVE_VIEW, file.length, false))
                return -1;
        }
    }
    return 0;
}
static int FlushWrite(void) {
    if(!write_used)
        return 0;
    if(SelectFolder(upload.app))
        return -1;
    if(upload.converted) {
        int error = UsbTextWrite(write_buffer, write_used);
        if(error)
            return error;
    } else if(FileWriteBuffer(upload.id, write_buffer, write_used, 1) != write_used)
        return -1;
    write_used = 0;
    return 0;
}
static u16 UploadInfo(void) {
    if(used < 53)
        return 0xa806;
    u32 size = Get32(dataset + 8);
    u16 app, format = Get16(dataset + 4);
    if(format != 0x3000 && format != 0x3004)
        return 0x200b;
    if(FolderHandle(params[1], &app) || !app)
        return 0x201a;
    if(params[0] != STORAGE)
        return 0x2008;
    u8 chars = dataset[52];
    if(chars < 2 || chars > 20 || used < 53u + 2u * chars)
        return 0xa806;
    char incoming[20] __attribute__((aligned(2)));
    for(u16 i = 0; i < chars; ++i) {
        u16 c = Get16(dataset + 53 + 2 * i);
        if(i == chars - 1) {
            if(c)
                return 0xa806;
        } else if(c < 32 || c > 126 || c == '/' || c == '\\' || c == ':' || c == '*' || c == '?' ||
                  c == '"' || c == '<' || c == '>' || c == '|')
            return 0xa806;
        incoming[i] = c;
    }
    if(EndsWith(incoming, ".raw"))
        return 0x200f;
    bool converted = UsbTextOwner(app);
    if(converted && !EndsWith(incoming, ".txt") && !EndsWith(incoming, ".md"))
        return 0x200b;
    u16 length = converted ? StemLength(incoming) : chars - 1;
    if(!length || length > 15)
        return 0xa806;
    for(u16 i = 0; i < length; ++i)
        upload.name[i] = incoming[i];
    upload.name[length] = 0;
    if((length == 1 && upload.name[0] == '.') ||
       (length == 2 && upload.name[0] == '.' && upload.name[1] == '.'))
        return 0xa806;
    struct UsbFilesFolder folder;
    u32 slots = converted && UsbRawEnabled() ? 2 : 1;
    if(UsbFilesFolder(app, &folder) || folder.count >= 254 || handle_count + slots > MAX_HANDLES)
        return 0x200c;
    for(u16 i = 0; i < folder.count; ++i) {
        struct UsbFilesFile file;
        char existing[24] __attribute__((aligned(2)));
        if(UsbFilesFile(app, i, &file))
            return 0x2002;
        ExportName(&file, NATIVE_VIEW, false, existing);
        if(converted)
            existing[StemLength(existing)] = 0;
        u16 j = 0;
        while(existing[j] && upload.name[j] && Lower(existing[j]) == Lower(upload.name[j]))
            ++j;
        if(!existing[j] && !upload.name[j])
            return 0x201d;
    }
    if(SelectFolder(app))
        return 0x201a;
    if(size > 0x28000 || size + (converted ? 1024 : 0) > FileGetFreeSpace())
        return 0x200c;
    upload.app = app;
    upload.size = size;
    upload.converted = converted;
    upload.handle = ++handle_count;
    handles[upload.handle - 1].app = 0xffff;
    upload.rawHandle = 0;
    if(slots == 2) {
        upload.rawHandle = ++handle_count;
        handles[upload.rawHandle - 1].app = 0xffff;
    }
    upload.valid = 1;
    upload.created = 0;
    return OK;
}
static u16 CreateUpload(void) {
    if(SelectFolder(upload.app))
        return 0x201a;
    int32_t id = FileCreate(0, upload.name, upload.converted ? 512 : 0,
                            upload.size + (upload.converted ? 512 : 0));
    if(id < 0)
        return 0x200c;
    upload.id = id;
    upload.created = 1;
    struct UsbFilesFolder folder;
    if(UsbFilesFolder(upload.app, &folder))
        return 0x2002;
    for(u16 i = 0; i < folder.count; i++) {
        struct UsbFilesFile f;
        if(UsbFilesFile(upload.app, i, &f))
            return 0x2002;
        if(f.id == (u16)id) {
            upload.index = i;
            for(u16 h = 0; h < handle_count; h++)
                if(handles[h].app == upload.app && handles[h].index >= i)
                    handles[h].index++;
            if(upload.converted && UsbTextBeginWrite(upload.id))
                return 0x2002;
            return OK;
        }
    }
    return 0x2002;
}
static u16 CommitUpload(void) {
    int error = FlushWrite();
    if(error)
        return error == -2 ? 0xa806 : 0x200c;
    struct UsbFilesFile file;
    if(UsbFilesFile(upload.app, upload.index, &file) || file.id != upload.id)
        return 0x2002;
    u32 length = file.length;
    bool markdown = false;
    if(upload.converted) {
        error = UsbTextFinishWrite(upload.app, &file);
        if(error)
            return error == -2 ? 0xa806 : 0x2002;
        if(UsbFilesFile(upload.app, upload.index, &file) ||
           UsbTextMeasure(upload.app, &file, &length, &markdown))
            return 0x2002;
    } else if(file.length != upload.size)
        return 0x2002;
    handles[upload.handle - 1].app = upload.app;
    handles[upload.handle - 1].index = upload.index;
    handles[upload.handle - 1].kind = upload.converted ? TEXT_VIEW : NATIVE_VIEW;
    handles[upload.handle - 1].length = length;
    handles[upload.handle - 1].markdown = markdown;
    if(upload.rawHandle) {
        handles[upload.rawHandle - 1].app = upload.app;
        handles[upload.rawHandle - 1].index = upload.index;
        handles[upload.rawHandle - 1].kind = RAW_VIEW;
        handles[upload.rawHandle - 1].length = file.length;
        handles[upload.rawHandle - 1].markdown = false;
    }
    QueueEvent(0x4002, upload.handle);
    upload.created = upload.valid = 0;
    return OK;
}
#endif
void MtpReset(void) {
#if WRITABLE
    DiscardUpload();
    event_left = event_zlp = 0;
#endif
    UsbTextReset();
    used = 0;
    phase = COMMAND;
    session = 0;
    remaining = 0;
    txsize = 0;
}
int MtpInit(void) {
    MtpReset();
#if WRITABLE
    return Rebuild();
#else
    return UsbFilesMetadataHash() ? 0 : -1;
#endif
}
static void ObjectInfo(u32 h) {
    struct UsbFilesFile f;
    u16 a, i;
    struct UsbFilesFolder folder;
    int isfolder = !FolderHandle(h, &a);
    if(!isfolder && FileHandle(h, &a, &i, &f)) {
        Reply(0x2009);
        return;
    }
    if(isfolder)
        UsbFilesFolder(a, &folder);
    built = 0;
    B32(STORAGE);
    B16(isfolder ? 0x3001 : Format(h, &f));
    B16(!UsbWritable() || isfolder || handles[h - 1].kind == RAW_VIEW || (f.flags & MutationMask(h))
            ? 1
            : 0);
    B32(isfolder ? 0 : handles[h - 1].length);
    B16(0);
    for(u8 j = 0; j < 6; j++)
        B32(0);
    B32(isfolder ? 0 : FOLDER(a));
    B16(isfolder ? 1 : 0);
    B32(0);
    B32(0);
    if(isfolder)
        Name(&folder.name);
    else {
        char name[24] __attribute__((aligned(2)));
        ExportName(&f, handles[h - 1].kind, handles[h - 1].markdown, name);
        Str(name);
    }
    B8(0);
    B8(0);
    B8(0);
    DataStart(BUFFER, built);
}
static void Command(void) {
    opcode = Get16(header + 6);
    transaction = Get32(header + 8);
    u16 n = (used - 12) / 4;
    for(u8 i = 0; i < 5; i++)
        params[i] = i < n ? Get32(header + 12 + 4 * i) : 0;
    if(!UsbWritable() && (opcode == 0x100b || opcode == 0x100c || opcode == 0x100d)) {
        Reply(0x2005);
        return;
    }
    if(opcode != 0x1001 && opcode != 0x1002 && !session) {
        Reply(0x2003);
        return;
    }
#if WRITABLE
    if(upload.valid && opcode != 0x100d)
        DiscardUpload();
#endif
    built = 0;
    switch(opcode) {
    case 0x1001: {
        const u16 ops[] = {
            0x1001,
            0x1002,
            0x1003,
            0x1004,
            0x1005,
            0x1006,
            0x1007,
            0x1008,
            0x1009,
#if WRITABLE
            0x100b,
            0x100c,
            0x100d,
#endif
        };
        B16(100);
        B32(PLAIN_PTP ? 0 : 6);
        B16(PLAIN_PTP ? 0 : 100);
        if(PLAIN_PTP)
            B8(0);
        else
            Str("microsoft.com: 1.0;");
        B16(0);
        u16 opcount = UsbWritable() ? sizeof ops / sizeof ops[0] : 9;
        B32(opcount);
        for(u16 i = 0; i < opcount; i++)
            B16(ops[i]);
        B32(UsbWritable() ? 2 : 0);
        if(UsbWritable()) {
            B16(0x4002);
            B16(0x4003);
        }
        B32(0);
        B32(0);
        B32(3);
        B16(0x3000);
        B16(0x3001);
        B16(0x3004);
        Str("AlphaSmart");
        Str("AlphaSmart Files");
        Str("0.1");
        Str(PLAIN_PTP ? "AS3KPTP1" : "AS3KMTP1");
        DataStart(BUFFER, built);
        break;
    }
    case 0x1002:
        if(session)
            Reply(0x201e);
        else if(!params[0])
            Reply(0x201d);
        else {
#if WRITABLE
            if(Rebuild()) {
                Reply(0x200c);
                break;
            }
#endif
            session = params[0];
            Reply(OK);
        }
        break;
    case 0x1003:
        MtpReset();
        Reply(OK);
        break;
    case 0x1004:
        B32(1);
        B32(STORAGE);
        DataStart(BUFFER, built);
        break;
    case 0x1005:
        if(params[0] != STORAGE) {
            Reply(0x2008);
            break;
        }
        B16(3);
        B16(2);
        B16(UsbWritable() ? 0 : 1);
        B64(UsbFilesTotalSpace());
#if WRITABLE
        B64(UsbWritable() ? FileGetFreeSpace() : 0);
#else
        B64(0);
#endif
#if WRITABLE
        {
            u32 slots = UsbWritable() ? UsbFilesFreeSlots() : 0;
            u32 ids = MAX_HANDLES - handle_count;
            B32(slots < ids ? slots : ids);
        }
#else
        B32(0);
#endif
        Str("AlphaSmart Files");
        Str("AS3KRAM");
        DataStart(BUFFER, built);
        break;
    case 0x1006:
    case 0x1007:
        if(params[0] != STORAGE && params[0] != 0xffffffffu) {
            Reply(0x2008);
            break;
        }
        filter_format = params[1];
        filter_parent = params[2];
        if(filter_parent && filter_parent != 0xffffffffu) {
            u16 a;
            if(FolderHandle(filter_parent, &a)) {
                Reply(0x201a);
                break;
            }
        }
        if(opcode == 0x1006) {
            u32 count = MatchingCount();
            Reply(OK);
            MakeResponse(OK, &count, 1);
        } else
            DataStart(HANDLES, 4 + MatchingCount() * 4);
        break;
    case 0x1008:
        ObjectInfo(params[0]);
        break;
    case 0x1009: {
        u16 a, i;
        struct UsbFilesFile f;
        if(FileHandle(params[0], &a, &i, &f)) {
            Reply(0x2009);
            break;
        }
        if(handles[params[0] - 1].kind == TEXT_VIEW) {
            if(UsbTextOpen(a, &f)) {
                Reply(0x2002);
                break;
            }
            DataStart(TEXT_BYTES, handles[params[0] - 1].length);
        } else {
            file_address = f.address;
            DataStart(FILE_BYTES, f.length);
        }
        break;
    }
#if WRITABLE
    case 0x100b: {
        u16 a, i;
        struct UsbFilesFile f;
        if(FileHandle(params[0], &a, &i, &f) || !a) {
            Reply(0x2009);
            break;
        }
        if(handles[params[0] - 1].kind == RAW_VIEW) {
            Reply(0x200f);
            break;
        }
        if(SelectFolder(a)) {
            Reply(0x201a);
            break;
        }
        if(FileTestFlags(f.id, MutationMask(params[0])) != 0) {
            Reply(0x200f);
            break;
        }
        if(FileDelete(f.id)) {
            Reply(0x2002);
            break;
        }
        IndicesDeleted(a, i);
        QueueEvent(0x4003, params[0]);
        Reply(OK);
        break;
    }
    case 0x100c:
        DiscardUpload();
        phase = INPUT;
        rxkind = 1;
        used = 0;
        remaining = 0;
        break;
    case 0x100d:
        if(!upload.valid) {
            Reply(0x2015);
            break;
        }
        phase = INPUT;
        rxkind = 2;
        used = 0;
        remaining = 0;
        write_used = 0;
        break;
#endif
    default:
        Reply(0x2005);
        break;
    }
}
int MtpCanReceive(void) {
    return phase != OUTPUT;
}
void MtpReceive(const u8* p, u8 n) {
    if(n > UsbPacketSize()) {
        MtpReset();
        return;
    }
    if(phase == COMMAND) {
        if(used + n > sizeof header) {
            MtpReset();
            return;
        }
        for(u8 i = 0; i < n; i++)
            header[used++] = p[i];
        if(used >= 4) {
            u32 len = Get32(header);
            if(len < 12 || len > 32 || (len & 3)) {
                MtpReset();
                return;
            }
            if(used == len) {
                if(Get16(header + 4) != 1) {
                    MtpReset();
                    return;
                }
                Command();
                if(phase == OUTPUT)
                    used = 0;
            } else if(used > len || n < UsbPacketSize())
                MtpReset();
        }
        return;
    }
#if WRITABLE
    if(phase != INPUT)
        return;
    for(u8 i = 0; i < n; i++) {
        if(rxkind <= 2) {
            header[used++] = p[i];
            if(used == 12) {
                u32 len = Get32(header);
                if(len < 12 || Get16(header + 4) != 2 || Get16(header + 6) != opcode ||
                   Get32(header + 8) != transaction) {
                    DiscardUpload();
                    Reply(0xa806);
                    return;
                }
                remaining = len - 12;
                result = OK;
                if(rxkind == 1) {
                    used = 0;
                    rxkind = 3;
                    if(remaining > sizeof dataset)
                        result = 0xa806;
                } else {
                    rxkind = 4;
                    if(remaining != upload.size)
                        result = 0x2007;
                    else
                        result = upload.valid == 2 ? OK : CreateUpload();
                }
                if(!remaining)
                    goto finish;
            }
            continue;
        }
        /* INPUT body states use header completion sentinel, not a packet boundary. */
        if(rxkind == 3) {
            if(used < sizeof dataset)
                dataset[used++] = p[i];
        } else if(result == OK) {
            write_buffer[write_used++] = p[i];
            if(write_used == sizeof write_buffer) {
                int error = FlushWrite();
                if(error)
                    result = error == -2 ? 0xa806 : 0x200c;
            }
        }
        if(remaining)
            remaining--;
        if(!remaining) {
        finish:
            if(rxkind == 3) {
                if(result == OK)
                    result = UploadInfo();
                if(result == OK) {
                    u32 q[] = {STORAGE, FOLDER(upload.app), upload.handle};
                    Reply(OK);
                    MakeResponse(OK, q, 3);
                    if(upload.size == 0) {
                        u16 r = CreateUpload();
                        if(r == OK)
                            r = CommitUpload();
                        if(r != OK) {
                            DiscardUpload();
                            Reply(r);
                        } else
                            upload.valid = 2;
                    }
                } else
                    Reply(result);
            } else {
                if(result == OK) {
                    if(upload.valid == 2)
                        upload.valid = 0;
                    else
                        result = CommitUpload();
                }
                if(result != OK)
                    DiscardUpload();
                Reply(result);
            }
            return;
        }
    }
    if(rxkind >= 3)
        used = rxkind == 3 ? used : 12;
#else
    (void)p;
    (void)n;
#endif
}
/* Return one USB packet, -1 when idle. The data and response phases are separate
 * USB transfers; a multiple-of-eight data transfer ends with an explicit ZLP. */
int MtpTransmit(u8* p) {
    if(phase != OUTPUT)
        return -1;
    if(txoff < txsize) {
        u8 n = txsize - txoff > UsbPacketSize() ? UsbPacketSize() : txsize - txoff;
        for(u8 j = 0; j < n; j++) {
            u32 o = txoff + j;
            if(o < 12) {
                u8 h[12];
                Put32(h, txsize);
                Put16(h + 4, 2);
                Put16(h + 6, opcode);
                Put32(h + 8, transaction);
                p[j] = h[o];
            } else {
                o -= 12;
                if(source == BUFFER)
                    p[j] = dataset[o];
                else if(source == FILE_BYTES)
                    p[j] = UsbFilesMemoryByte(file_address + o);
                else if(source == TEXT_BYTES) {
                    if(UsbTextRead(p + j, 1) != 1) {
                        Reply(0x2002);
                        return -1;
                    }
                } else {
                    u32 v = o < 4 ? (txsize - 16) / 4 : MatchingHandle((o - 4) / 4);
                    p[j] = v >> ((o & 3) * 8);
                }
            }
        }
        txoff += n;
        return n;
    }
    if(need_zlp) {
        need_zlp = 0;
        return 0;
    }
    if(response_off < response_len) {
        u8 n = response_len - response_off;
        if(n > UsbPacketSize())
            n = UsbPacketSize();
        for(u8 j = 0; j < n; j++)
            p[j] = response[response_off++];
        if(response_off == response_len && !response_zlp) {
            phase = COMMAND;
            used = 0;
        }
        return n;
    }
    if(response_zlp) {
        response_zlp = 0;
        phase = COMMAND;
        used = 0;
        return 0;
    }
    return -1;
}
int MtpEvent(u8* p) {
#if WRITABLE
    if(event_left) {
        u8 n = event_left > UsbPacketSize() ? UsbPacketSize() : event_left;
        for(u8 i = 0; i < n; i++)
            p[i] = event_bytes[event_used++];
        event_left -= n;
        return n;
    }
    if(event_zlp) {
        event_zlp = 0;
        return 0;
    }
#else
    (void)p;
#endif
    return -1;
}
unsigned MtpPhase(void) {
    return phase;
}

int MtpHasOutput(void) {
    return phase == OUTPUT;
}
int MtpHasEvent(void) {
#if WRITABLE
    return event_left || event_zlp;
#else
    return 0;
#endif
}
