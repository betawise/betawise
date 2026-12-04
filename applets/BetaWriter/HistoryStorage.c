#include "HistoryInternal.h"
#include <string.h>

/* Journal offsets always refer to real source, never a prospective edit. */
static int OpenRaw(TextView* view) {
    TextEditor_t* editor = g_editor.native;
    int32_t length = FileQuerySize(editor->file_id);
    view->data = FileBindState(editor->file_id, NULL, NULL, NULL, NULL);
    if(length < 0 || !view->data || editor->gap_start > editor->gap_end ||
       editor->gap_end > (uint32_t)length)
        return TEXT_ERROR_FILE;
    view->gap_start = editor->gap_start;
    view->gap_size = editor->gap_end - editor->gap_start;
    view->length = length - view->gap_size;
    return 0;
}

static uint32_t Checksum(const uint8_t* bytes, uint32_t length) {
    uint32_t hash = UINT32_C(2166136261);
    while(length--)
        hash = (hash ^ *bytes++) * UINT32_C(16777619);
    return hash;
}

static uint32_t ReadNumber(const volatile uint8_t* bytes) {
    return ((uint32_t)bytes[0] << 24) | ((uint32_t)bytes[1] << 16) | ((uint32_t)bytes[2] << 8) |
           bytes[3];
}

static void WriteNumber(volatile uint8_t* bytes, uint32_t value) {
    bytes[0] = value >> 24;
    bytes[1] = value >> 16;
    bytes[2] = value >> 8;
    bytes[3] = value;
}

static bool ValidPacket(const uint8_t* bytes, uint32_t available, uint32_t* length) {
    uint32_t size;
    if(available < 9 || bytes[0] != 0xbf) return false;
    size = bytes[1];
    if(size < 9 || size > HISTORY_PACKET_MAX || size > available || bytes[size - 2] != size ||
       bytes[size - 1] != 0xbf || ReadNumber(bytes + size - 6) != Checksum(bytes + 2, size - 8))
        return false;
    *length = size;
    return true;
}

static bool ValidChange(const HistoryOperation* operation, uint32_t* total, bool redo) {
    uint32_t removed = redo ? operation->removed : operation->added;
    uint32_t added = redo ? operation->added : operation->removed;
    if(operation->position > *total || removed > *total - operation->position ||
       added > UINT32_MAX - (*total - removed))
        return false;
    *total = *total - removed + added;
    return true;
}

static bool ValidCoordinates(const uint8_t* bytes, uint32_t begin, uint32_t used,
                             const HistoryRoot* root) {
    uint32_t applied_end = 0, total = root->source_count, offset;
    HistoryTransaction transaction;
    HistoryOperation operation;
    if(root->applied_transaction) {
        TextCopyBytes(&transaction, bytes + begin + root->transaction_offset + 3,
                      sizeof(transaction));
        applied_end = transaction.next ? root->transaction_offset + transaction.next : used;
    }
    offset = applied_end;
    while(offset) {
        uint32_t length = bytes[begin + offset - 2];
        if(length > offset || length < 9) return false;
        offset -= length;
        if(bytes[begin + offset + 2] == 'O') {
            TextCopyBytes(&operation, bytes + begin + offset + 3, sizeof(operation));
            if(!ValidChange(&operation, &total, false)) return false;
        }
    }
    offset = 0;
    bool have_transaction = false;
    while(offset < used) {
        uint32_t length = bytes[begin + offset + 1];
        if(bytes[begin + offset + 2] == 'T') {
            if(have_transaction &&
               (transaction.after_caret > total || transaction.after_anchor > total ||
                transaction.after_viewport > total))
                return false;
            TextCopyBytes(&transaction, bytes + begin + offset + 3, sizeof(transaction));
            if(transaction.before_caret > total || transaction.before_anchor > total ||
               transaction.before_viewport > total)
                return false;
            have_transaction = true;
        } else if(bytes[begin + offset + 2] == 'O') {
            TextCopyBytes(&operation, bytes + begin + offset + 3, sizeof(operation));
            if(!ValidChange(&operation, &total, true)) return false;
        }
        offset += length;
        if(offset == applied_end && total != root->source_count) return false;
    }
    return !have_transaction ||
           (transaction.after_caret <= total && transaction.after_anchor <= total &&
            transaction.after_viewport <= total);
}

int HistoryValidateExtent(uint16_t file, uint32_t length, uint32_t* body_end,
                          uint32_t* source_count) {
    const uint8_t* bytes = FileBindState(file, NULL, NULL, NULL, NULL);
    HistoryRoot root;
    HistoryTransaction transaction, previous;
    HistoryOperation operation;
    uint32_t size, offset, end, count = 0, previous_offset = 0, previous_id = 0;
    uint32_t removed = 0, added = 0;
    bool have_operation = false, have_current = false;
    *body_end = length;
    *source_count = UINT32_MAX;
    if(length < HISTORY_ROOT_SIZE || !bytes) return 0;
    offset = length - HISTORY_ROOT_SIZE;
    if(bytes[offset] != 0xbf || bytes[offset + 2] != 'R') return 0;
    if(!ValidPacket(bytes + offset, HISTORY_ROOT_SIZE, &size) || size != HISTORY_ROOT_SIZE)
        return TEXT_ERROR_INVALID_TEXT;
    TextCopyBytes(&root, bytes + offset + 3, sizeof(root));
    if(root.magic != HISTORY_MAGIC || root.reserved || root.trailer_bytes < HISTORY_ROOT_SIZE ||
       root.trailer_bytes > length || root.trailer_bytes > WRITER_HISTORY_BUDGET ||
       root.transaction_count > WRITER_HISTORY_LEVELS || !root.next_transaction ||
       root.applied_transaction >= root.next_transaction ||
       root.group_transaction >= root.next_transaction || root.group_kind > 4)
        return TEXT_ERROR_INVALID_TEXT;
    *body_end = length - root.trailer_bytes;
    *source_count = root.source_count;
    offset = *body_end;
    end = length - HISTORY_ROOT_SIZE;
    memset(&transaction, 0, sizeof(transaction));
    memset(&previous, 0, sizeof(previous));
    while(offset < end) {
        if(!ValidPacket(bytes + offset, end - offset, &size)) return TEXT_ERROR_INVALID_TEXT;
        switch(bytes[offset + 2]) {
        case 'T':
            if((have_operation && (removed != operation.removed || added != operation.added)) ||
               size != sizeof(transaction) + 9)
                return TEXT_ERROR_INVALID_TEXT;
            TextCopyBytes(&transaction, bytes + offset + 3, sizeof(transaction));
            if(!transaction.id || transaction.id <= previous_id ||
               transaction.id >= root.next_transaction || transaction.before_selected > 1 ||
               transaction.after_selected > 1 ||
               transaction.previous != (count ? offset - previous_offset : 0) ||
               (count && previous.next != offset - previous_offset))
                return TEXT_ERROR_INVALID_TEXT;
            if(transaction.id == root.applied_transaction) {
                if(root.transaction_offset != offset - *body_end) return TEXT_ERROR_INVALID_TEXT;
                have_current = true;
            }
            previous = transaction;
            previous_offset = offset;
            previous_id = transaction.id;
            have_operation = false;
            ++count;
            break;
        case 'O':
            if(!count || size != sizeof(operation) + 9 ||
               (have_operation && (removed != operation.removed || added != operation.added)))
                return TEXT_ERROR_INVALID_TEXT;
            TextCopyBytes(&operation, bytes + offset + 3, sizeof(operation));
            if(operation.id != transaction.id || operation.removed > UINT32_MAX - operation.added)
                return TEXT_ERROR_INVALID_TEXT;
            removed = added = 0;
            have_operation = true;
            break;
        case 'B':
        case 'A':
            if(!have_operation || (bytes[offset + 2] == 'B' && added))
                return TEXT_ERROR_INVALID_TEXT;
            for(uint32_t index = 3; index < size - 6; ++index)
                if((bytes[offset + index] < 32 && bytes[offset + index] != 9 &&
                    bytes[offset + index] != 10 && bytes[offset + index] != 13) ||
                   bytes[offset + index] == 127)
                    return TEXT_ERROR_INVALID_TEXT;
            if(bytes[offset + 2] == 'B')
                removed += size - 9;
            else
                added += size - 9;
            if(removed > operation.removed || added > operation.added)
                return TEXT_ERROR_INVALID_TEXT;
            break;
        default:
            return TEXT_ERROR_INVALID_TEXT;
        }
        offset += size;
    }
    if(offset != end || count != root.transaction_count || (count && previous.next) ||
       (root.applied_transaction && !have_current) ||
       (have_operation && (removed != operation.removed || added != operation.added)))
        return TEXT_ERROR_INVALID_TEXT;
    if((root.group_transaction && root.group_transaction != root.applied_transaction) ||
       (!root.applied_transaction && root.transaction_offset) ||
       !ValidCoordinates(bytes, *body_end, root.trailer_bytes - HISTORY_ROOT_SIZE, &root))
        return TEXT_ERROR_INVALID_TEXT;
    return 0;
}

int HistoryRead(uint32_t offset, void* bytes, uint32_t length) {
    TextView view;
    if(OpenRaw(&view) || offset > view.length || length > view.length - offset)
        return TEXT_ERROR_FILE;
    for(uint32_t index = 0; index < length; ++index)
        ((uint8_t*)bytes)[index] = view.data[TextSourcePhysicalOffset(offset + index)];
    return 0;
}

static int ReadEditorRoot(TextEditor_t* editor, HistoryRoot* root) {
    int32_t length = FileQuerySize(editor->file_id);
    const uint8_t* data = FileBindState(editor->file_id, NULL, NULL, NULL, NULL);
    uint8_t bytes[HISTORY_ROOT_SIZE] __attribute__((aligned(2)));
    uint32_t size, logical_length, gap;
    if(length < 0 || !data || editor->gap_start > editor->gap_end ||
       editor->gap_end > (uint32_t)length)
        return -1;
    gap = editor->gap_end - editor->gap_start;
    logical_length = length - gap;
    if(logical_length < HISTORY_ROOT_SIZE) return 0;
    for(uint32_t index = 0; index < sizeof(bytes); ++index) {
        uint32_t offset = logical_length - sizeof(bytes) + index;
        bytes[index] = data[offset < editor->gap_start ? offset : offset + gap];
    }
    if(bytes[0] != 0xbf || bytes[2] != 'R') return 0;
    if(!ValidPacket(bytes, sizeof(bytes), &size) || size != HISTORY_ROOT_SIZE) return -1;
    TextCopyBytes(root, bytes + 3, sizeof(*root));
    if(root->magic != HISTORY_MAGIC || root->trailer_bytes < HISTORY_ROOT_SIZE ||
       root->trailer_bytes > logical_length || root->trailer_bytes > WRITER_HISTORY_BUDGET ||
       root->transaction_count > WRITER_HISTORY_LEVELS || root->reserved)
        return -1;
    return 1;
}

int HistoryReadRoot(HistoryRoot* root) {
    return ReadEditorRoot(g_editor.native, root);
}

uint32_t HistoryEditorContentLength(TextEditor_t* editor) {
    int32_t length = FileQuerySize(editor->file_id);
    uint32_t gap = editor->gap_end - editor->gap_start;
    HistoryRoot root;
    uint32_t content = length > 0 && (uint32_t)length >= gap ? length - gap : 0;
    return ReadEditorRoot(editor, &root) == 1 ? content - root.trailer_bytes : content;
}

uint32_t HistorySourceLength(uint32_t raw_length) {
    HistoryRoot root;
    return HistoryReadRoot(&root) == 1 ? raw_length - root.trailer_bytes : raw_length;
}

uint32_t HistoryHead(const HistoryRoot* root) {
    TextView view;
    return OpenRaw(&view) ? 0 : view.length - root->trailer_bytes;
}
uint32_t HistoryUsed(const HistoryRoot* root) {
    return root->trailer_bytes - HISTORY_ROOT_SIZE;
}

int HistoryReserve(uint32_t length) {
    uint8_t padding[64] = {0};
    uint16_t file = g_editor.native->file_id;
    uint32_t capacity = FileGetUnusedCapacity(file), written = 0;
    int32_t original_length = FileQuerySize(file);
    if(capacity >= length) return 0;
    if(FileGetFreeSpace() < WRITER_CREATE_HEADROOM + length - capacity) return TEXT_ERROR_NO_SPACE;
    while(written < length) {
        uint32_t chunk = length - written;
        if(chunk > sizeof(padding)) chunk = sizeof(padding);
        if(FileWriteBuffer(file, padding, chunk, FILE_WRITE_APPEND) != (int32_t)chunk) break;
        written += chunk;
    }
    TextSourceInvalidate();
    if(FileSeek(file, original_length, FILE_SEEK_START) < 0 ||
       FileDeleteAtPosition(written) != (int32_t)written)
        return TEXT_ERROR_FILE;
    return written == length ? 0 : TEXT_ERROR_NO_SPACE;
}

int HistoryInsertSpace(uint32_t offset, uint32_t length) {
    TextEditor_t* editor = g_editor.native;
    uint32_t original = FileQuerySize(editor->file_id), raw = TextSourcePhysicalOffset(offset);
    uint32_t written = 0;
    uint8_t padding[64] = {0};
    int error = HistoryReserve(length);
    if(error) return error;
    if(raw > original) return TEXT_ERROR_INVALID_TEXT;
    while(written < length) {
        uint32_t chunk = length - written;
        if(chunk > sizeof(padding)) chunk = sizeof(padding);
        if(FileWriteBuffer(editor->file_id, padding, chunk, FILE_WRITE_APPEND) != (int32_t)chunk) {
            FileSeek(editor->file_id, original, FILE_SEEK_START);
            FileDeleteAtPosition(written);
            TextSourceInvalidate();
            return TEXT_ERROR_NO_SPACE;
        }
        written += chunk;
    }
    /* Bind only after growth. Moving the suffix once avoids one whole-trailer
     * shift for each data packet when replaying a large selection. */
    uint8_t* bytes = FileBindState(editor->file_id, NULL, NULL, NULL, NULL);
    if(!bytes) return TEXT_ERROR_FILE;
    TextMoveBytes(bytes + raw + length, bytes + raw, original - raw);
    if(raw < editor->gap_start) {
        editor->gap_start += length;
        editor->gap_end += length;
    }
    g_history.shifted += original - raw;
    TextSourceInvalidate();
    return 0;
}

int HistoryInsert(uint32_t offset, const void* bytes, uint32_t length) {
    TextEditor_t* editor = g_editor.native;
    uint32_t raw = TextSourcePhysicalOffset(offset);
    bool before_gap = raw < editor->gap_start;
    TextSourceInvalidate();
    if(FileSeek(editor->file_id, raw, FILE_SEEK_START) < 0 ||
       FileWriteBuffer(editor->file_id, (void*)bytes, length, FILE_WRITE_INSERT) != (int32_t)length)
        return TEXT_ERROR_NO_SPACE;
    if(before_gap) {
        editor->gap_start += length;
        editor->gap_end += length;
    }
    TextSourceInvalidate();
    g_history.writes += length;
    return 0;
}

int HistoryDelete(uint32_t offset, uint32_t length) {
    TextEditor_t* editor = g_editor.native;
    uint32_t part;
    TextSourceInvalidate();
    if(offset < editor->gap_start && offset + length > editor->gap_start) {
        part = offset + length - editor->gap_start;
        if(FileSeek(editor->file_id, editor->gap_end, FILE_SEEK_START) < 0 ||
           FileDeleteAtPosition(part) != (int32_t)part)
            return TEXT_ERROR_FILE;
        length -= part;
    }
    if(length) {
        uint32_t raw = TextSourcePhysicalOffset(offset);
        bool before_gap = raw < editor->gap_start;
        if(FileSeek(editor->file_id, raw, FILE_SEEK_START) < 0 ||
           FileDeleteAtPosition(length) != (int32_t)length)
            return TEXT_ERROR_FILE;
        if(before_gap) {
            editor->gap_start -= length;
            editor->gap_end -= length;
        }
    }
    TextSourceInvalidate();
    return 0;
}

int HistoryOverwrite(uint32_t offset, const void* bytes, uint32_t length) {
    TextView view;
    if(OpenRaw(&view) || offset > view.length || length > view.length - offset)
        return TEXT_ERROR_FILE;
    for(uint32_t index = 0; index < length; ++index)
        ((volatile uint8_t*)view.data)[TextSourcePhysicalOffset(offset + index)] =
            ((const uint8_t*)bytes)[index];
    return 0;
}

int HistoryPacket(uint32_t offset, uint8_t type, const void* bytes, uint32_t length, bool insert) {
    uint8_t packet[HISTORY_PACKET_MAX] __attribute__((aligned(2)));
    uint32_t size = length + 9;
    if(size > sizeof(packet)) return TEXT_ERROR_INVALID_TEXT;
    packet[0] = packet[size - 1] = 0xbf;
    packet[1] = packet[size - 2] = size;
    packet[2] = type;
    TextCopyBytes(packet + 3, bytes, length);
    WriteNumber(packet + size - 6, Checksum(packet + 2, length + 1));
    return insert ? HistoryInsert(offset, packet, size) : HistoryOverwrite(offset, packet, size);
}
int HistoryRecord(uint32_t offset, uint8_t* type, uint32_t* length) {
    TextView view;
    uint8_t packet[HISTORY_PACKET_MAX] __attribute__((aligned(2)));
    uint32_t size;
    if(OpenRaw(&view) || offset >= view.length || HistoryRead(offset, packet, 2))
        return TEXT_ERROR_INVALID_TEXT;
    size = packet[1];
    if(size > sizeof(packet) || size < 9 || size > view.length - offset ||
       HistoryRead(offset, packet, size) || !ValidPacket(packet, size, length))
        return TEXT_ERROR_INVALID_TEXT;
    *type = packet[2];
    return 0;
}
int HistorySaveRoot(const HistoryRoot* root) {
    TextView view;
    if(OpenRaw(&view)) return TEXT_ERROR_FILE;
    return HistoryPacket(view.length - HISTORY_ROOT_SIZE, 'R', root, sizeof(*root), false);
}
int HistoryAppend(HistoryRoot* root, uint8_t type, const void* bytes, uint32_t length) {
    TextView view;
    int error;
    if(OpenRaw(&view)) return TEXT_ERROR_FILE;
    if((error = HistoryPacket(view.length - HISTORY_ROOT_SIZE, type, bytes, length, true)))
        return error;
    root->trailer_bytes += length + 9;
    return HistorySaveRoot(root);
}

int HistoryDiscardExternal(uint16_t file) {
    uint32_t body, count;
    int32_t length = FileQuerySize(file);
    int error;
    if(length < 0) return TEXT_ERROR_FILE;
    if((error = HistoryValidateExtent(file, length, &body, &count))) return error;
    if(body == (uint32_t)length) return 0;
    if(FileGetCurrentId() != file) return TEXT_ERROR_CURRENT_FILE;
    if(FileSeek(file, body, FILE_SEEK_START) < 0 ||
       FileDeleteAtPosition(length - body) != (int32_t)(length - body))
        return TEXT_ERROR_FILE;
    ++g_history.barriers;
    TextSourceInvalidate();
    return 0;
}
