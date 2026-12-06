#include "os3k.h"
#include "UsbText.h"

/* The writer's byte charset is Windows-1252 (including its 91..97 smart
 * punctuation). Undefined slots fail conversion instead of inventing Unicode.
 * Native scanner/inserter own encoded tokens, gaps and opaque history records. */
static const uint16_t g_extended[32] = {
    0x20AC, 0,      0x201A, 0x0192, 0x201E, 0x2026, 0x2020, 0x2021, 0x02C6, 0x2030, 0x0160,
    0x2039, 0x0152, 0,      0x017D, 0,      0,      0x2018, 0x2019, 0x201C, 0x201D, 0x2022,
    0x2013, 0x2014, 0x02DC, 0x2122, 0x0161, 0x203A, 0x0153, 0,      0x017E, 0x0178};

static struct {
    TextEditor_t editor;
    TextScan_t scan;
    uint32_t address, left;
    uint8_t plain, previousCR, used, next;
    uint8_t buffer[64] __attribute__((aligned(2)));
    uint8_t pending[3], pendingCount, pendingNext;
} g_read;

static struct {
    TextEditor_t editor;
    uint32_t code, minimum, hash, length;
    uint8_t remaining, first, previousCR;
    uint8_t bytes[128] __attribute__((aligned(2)));
    uint16_t used;
} g_write;

static uint32_t HashByte(uint32_t hash, uint8_t byte) {
    return (hash ^ byte) * UINT32_C(16777619);
}

static uint8_t EncodeUtf8(uint16_t code, uint8_t* bytes) {
    if(code < 0x80) {
        bytes[0] = code;
        return 1;
    }
    if(code < 0x800) {
        bytes[0] = 0xC0 | (code >> 6);
        bytes[1] = 0x80 | (code & 63);
        return 2;
    }
    bytes[0] = 0xE0 | (code >> 12);
    bytes[1] = 0x80 | ((code >> 6) & 63);
    bytes[2] = 0x80 | (code & 63);
    return 3;
}

bool UsbTextOwner(uint16_t app) {
    struct UsbFilesFolder folder;
    return !UsbFilesFolder(app, &folder) && (folder.app_id == 0xA000 || folder.app_id == 0xFF60);
}

void UsbTextReset(void) {
    g_read.left = g_read.used = g_read.next = 0;
    g_read.pendingCount = g_read.pendingNext = 0;
    g_write.remaining = 0;
}

static bool ValidEncoded(const struct UsbFilesFile* file) {
    uint32_t offset = 0;
    while(offset < file->length) {
        uint8_t c = UsbFilesMemoryByte(file->address + offset);
        uint32_t n = 1;
        if(!c || c == 0xA8 || c == 0x9D)
            return false;
        if(c == 0xB0 || c == 0xB1 || c == 0xB2 || c == 0xB3 || c == 0xB4 || c == 0xB7) {
            n = 3;
            if(n > file->length - offset || UsbFilesMemoryByte(file->address + offset + 2) != c)
                return false;
        } else if((c >= 0xB8 && c <= 0xBB) || c == 0xBE || c == 0xBF) {
            if(file->length - offset < 4)
                return false;
            n = UsbFilesMemoryByte(file->address + offset + 1);
            if(n < 4 || n > file->length - offset ||
               UsbFilesMemoryByte(file->address + offset + n - 2) != n ||
               UsbFilesMemoryByte(file->address + offset + n - 1) != c)
                return false;
        }
        offset += n;
    }
    return true;
}

int UsbTextOpen(uint16_t app, const struct UsbFilesFile* file) {
    FileClose();
    if(FileSetFolder(app, NULL) < 0)
        return -1;
    g_read.previousCR = g_read.used = g_read.next = 0;
    g_read.pendingCount = g_read.pendingNext = 0;
    g_read.plain = !(file->flags & 4);
    g_read.address = file->address;
    g_read.left = file->length;
    if(!g_read.plain) {
        /* Bound record framing before entering ROM code. Forms need their own
         * conversion contract; advanced raw export remains available for them. */
        if(!ValidEncoded(file))
            return -1;
        if(TextEditorInit(&g_read.editor, file->id,
            TEXT_EDITOR_READ_ONLY | TEXT_EDITOR_DEFER_LAYOUT, 0, 0, 0, 40, 4) ||
           g_read.editor.file_id != file->id ||
           TextScanInit(&g_read.editor, &g_read.scan, TEXT_POSITION_START))
            return -1;
    }
    return 0;
}

static int NextNative(void) {
    if(g_read.plain) {
        if(!g_read.left)
            return -1;
        --g_read.left;
        uint8_t c = UsbFilesMemoryByte(g_read.address++);
        /* An uninitialized/plain file cannot safely be interpreted as an
         * encoded document. Require an actual editor flag for reserved bytes. */
        if(c == 0x8F || (c >= 0xA1 && c <= 0xBF))
            return -2;
        return c;
    }
    if(g_read.next == g_read.used) {
        uint32_t n = TextScanRead(&g_read.scan, sizeof g_read.buffer, g_read.buffer, false,
                                  TEXT_BYTES_PLAIN, true, false, true, true, NULL);
        if(n > sizeof g_read.buffer)
            return -2;
        g_read.used = n;
        g_read.next = 0;
        if(!g_read.used)
            return -1;
    }
    return g_read.buffer[g_read.next++];
}

int UsbTextRead(uint8_t* bytes, uint16_t count) {
    uint16_t used = 0;
    while(used < count) {
        if(g_read.pendingNext < g_read.pendingCount) {
            bytes[used++] = g_read.pending[g_read.pendingNext++];
            continue;
        }
        int next = NextNative();
        if(next == -1)
            break;
        if(next < 0)
            return -1;
        uint8_t c = next;
        if(c == '\n' && g_read.previousCR) {
            g_read.previousCR = 0;
            continue;
        }
        g_read.previousCR = c == '\r';
        if(c == '\r')
            c = '\n';
        if((c < 32 && c != '\n' && c != '\t') || c == 127)
            return -1;
        uint16_t code = c >= 0x80 && c < 0xA0 ? g_extended[c - 0x80] : c;
        if(!code)
            return -1;
        g_read.pendingCount = EncodeUtf8(code, g_read.pending);
        g_read.pendingNext = 0;
    }
    return used;
}

/* Deliberately a content heuristic, not a Markdown parser. Preserve source.
 * State survives scanner blocks, including split delimiters and line starts. */
typedef struct {
    uint8_t previous, run, lineStart, prefix, spaces;
    bool found;
} MarkdownScan;

static void DetectMarkdown(MarkdownScan* scan, uint8_t c) {
    if(c == '*' || c == '_' || c == '`' || c == '~') {
        scan->run = scan->previous == c ? scan->run + (scan->run < 3) : 1;
        if((scan->run >= 2 && (c == '*' || c == '_')) || scan->run >= 3)
            scan->found = true;
    } else
        scan->run = 0;
    if(scan->lineStart) {
        if(!scan->prefix && c == ' ' && scan->spaces < 3)
            ++scan->spaces;
        else if(c == '#' && (!scan->prefix || scan->prefix == '#'))
            scan->prefix = '#';
        else if(!scan->prefix && (c == '>' || c == '-' || c == '+' || c == '*'))
            scan->prefix = c;
        else {
            if(scan->prefix && (c == ' ' || c == '\t'))
                scan->found = true;
            scan->lineStart = 0;
        }
    }
    if(c == '\n') {
        scan->lineStart = 1;
        scan->spaces = scan->prefix = 0;
    }
    scan->previous = c;
}

static int Inspect(uint16_t app, const struct UsbFilesFile* file, uint32_t* length, bool* markdown,
                   uint32_t* hash) {
    uint8_t bytes[64];
    MarkdownScan scan = {0};
    scan.lineStart = 1;
    *length = 0;
    *hash = UINT32_C(2166136261);
    if(UsbTextOpen(app, file))
        return -1;
    int count;
    while((count = UsbTextRead(bytes, sizeof bytes)) > 0) {
        *length += count;
        for(int i = 0; i < count; ++i) {
            *hash = HashByte(*hash, bytes[i]);
            DetectMarkdown(&scan, bytes[i]);
        }
    }
    *markdown = scan.found;
    return count < 0 ? -1 : 0;
}

int UsbTextMeasure(uint16_t app, const struct UsbFilesFile* file, uint32_t* length,
                   bool* markdown) {
    uint32_t hash;
    return Inspect(app, file, length, markdown, &hash);
}

int UsbTextBeginWrite(uint16_t file) {
    g_write.remaining = g_write.previousCR = 0;
    g_write.first = 1;
    g_write.hash = UINT32_C(2166136261);
    g_write.length = g_write.used = 0;
    return TextEditorInit(&g_write.editor, file, TEXT_EDITOR_EDITABLE, 0, 0, 0, 40, 4) ? -1 : 0;
}

static int InsertCode(uint32_t code) {
    if(g_write.first && code == 0xFEFF) {
        g_write.first = 0;
        return 0;
    }
    g_write.first = 0;
    if(code == '\n' && g_write.previousCR) {
        g_write.previousCR = 0;
        return 0;
    }
    g_write.previousCR = code == '\r';
    if(code == '\r')
        code = '\n';
    if((code < 32 && code != '\n' && code != '\t') || code == 127)
        return -2;
    uint8_t native;
    if(code < 0x80 || (code >= 0xA0 && code <= 0xFF))
        native = code;
    else {
        unsigned i;
        for(i = 0; i < 32; ++i)
            if(g_extended[i] && g_extended[i] == code)
                break;
        if(i == 32)
            return -2;
        native = 0x80 + i;
    }
    uint8_t utf8[4] __attribute__((aligned(2)));
    uint8_t n = EncodeUtf8(code, utf8);
    for(uint8_t i = 0; i < n; ++i)
        g_write.hash = HashByte(g_write.hash, utf8[i]);
    g_write.length += n;
    if(native == '\n')
        native = '\r';
    if(g_write.used == sizeof g_write.bytes)
        return -1;
    g_write.bytes[g_write.used++] = native;
    return 0;
}

static int FlushNative(void) {
    if(!g_write.used)
        return 0;
    TextScan_t scan;
    if(TextScanInit(&g_write.editor, &scan, TEXT_POSITION_START))
        return -1;
    int32_t length = FileQuerySize(g_write.editor.file_id);
    if(length < 0)
        return -1;
    scan.offset = length;
    if(TextScanInsert(&scan, g_write.bytes, g_write.used, TEXT_BYTES_PLAIN))
        return -1;
    g_write.used = 0;
    return 0;
}

int UsbTextWrite(const uint8_t* bytes, uint16_t count) {
    if(FileOpen(g_write.editor.file_id, FILE_OPEN_KEEP_POSITION) < 0)
        return -1;
    for(uint16_t i = 0; i < count; ++i) {
        if(g_write.used == sizeof g_write.bytes && FlushNative())
            return -1;
        uint8_t c = bytes[i];
        if(g_write.remaining) {
            if((c & 0xC0) != 0x80)
                return -2;
            g_write.code = (g_write.code << 6) | (c & 63);
            if(--g_write.remaining)
                continue;
            if(g_write.code < g_write.minimum || g_write.code > 0x10FFFF ||
               (g_write.code >= 0xD800 && g_write.code <= 0xDFFF))
                return -2;
            int error = InsertCode(g_write.code);
            if(error)
                return error;
        } else if(c < 0x80) {
            int error = InsertCode(c);
            if(error)
                return error;
        } else if(c >= 0xC2 && c <= 0xDF) {
            g_write.remaining = 1;
            g_write.minimum = 0x80;
            g_write.code = c & 31;
        } else if(c >= 0xE0 && c <= 0xEF) {
            g_write.remaining = 2;
            g_write.minimum = 0x800;
            g_write.code = c & 15;
        } else if(c >= 0xF0 && c <= 0xF4) {
            g_write.remaining = 3;
            g_write.minimum = 0x10000;
            g_write.code = c & 7;
        } else
            return -2;
    }
    return FlushNative();
}

int UsbTextFinishWrite(uint16_t app, const struct UsbFilesFile* file) {
    uint32_t length, hash;
    bool markdown;
    if(g_write.remaining)
        return -2;
    if(TextEditorSavePosition(&g_write.editor) || FileAccessTag(file->id, 0xFF, NULL) < 0)
        return -1;
    if(Inspect(app, file, &length, &markdown, &hash))
        return -1;
    return length == g_write.length && hash == g_write.hash ? 0 : -1;
}
