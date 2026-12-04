#include "HistoryInternal.h"
#include "EditorFeatures.h"
#include <string.h>

HistoryDiagnostics g_history;
static bool active, changed, created, replaying, replacing;
static int Sanitize(void);
static uint32_t replacement_total, replacement_old_bytes;
static int32_t command_length, command_saved_length;

void HistoryReset(void) {
    active = changed = created = replaying = replacing = false;
}

static uint32_t SourceIndex(uint32_t raw) {
    TextView view;
    HistoryRoot root;
    uint32_t target = TextSourceLogicalOffset(raw);
    if(!target || TextSourceOpen(&view)) return 0;
    if(target > view.length) target = view.length;
    if(HistoryReadRoot(&root) == 1) {
        uint32_t position = view.length, count = root.source_count, steps = 0;
        uint8_t character;
        while(position > target && steps++ < 256) {
            if(TextSourcePrevious(&view, &position, &character) <= 0 || !count) break;
            --count;
        }
        if(position == target) return count;
    }
    return TextSourceCharacterIndex(&view, target);
}
static uint32_t Caret(void) {
    /* Prospective style edits can reuse an old raw offset for a different
     * source character. Only source ordinals, never raw caret caches, are safe
     * transaction coordinates across formatting changes. */
    return SourceIndex(g_editor.native->caret_offset);
}
static uint32_t Anchor(void) {
    return g_editor.native->selection_state ? SourceIndex(g_editor.native->selection_anchor)
                                            : Caret();
}

static int SaveTransaction(const HistoryRoot* root, uint32_t offset,
                           const HistoryTransaction* transaction) {
    return HistoryPacket(HistoryHead(root) + offset, 'T', transaction, sizeof(*transaction), false);
}
static int ReadTransaction(const HistoryRoot* root, uint32_t offset,
                           HistoryTransaction* transaction) {
    uint8_t type;
    uint32_t size;
    int error = HistoryRecord(HistoryHead(root) + offset, &type, &size);
    if(error || type != 'T' || size != sizeof(*transaction) + 9) return TEXT_ERROR_INVALID_TEXT;
    return HistoryRead(HistoryHead(root) + offset + 3, transaction, sizeof(*transaction));
}
static int Trim(HistoryRoot* root, uint32_t begin, uint32_t end) {
    int error;
    if(end <= begin) return 0;
    if((error = HistoryDelete(HistoryHead(root) + begin, end - begin))) return error;
    root->trailer_bytes -= end - begin;
    if(root->transaction_offset >= end) root->transaction_offset -= end - begin;
    return HistorySaveRoot(root);
}
static int DropRedo(HistoryRoot* root) {
    uint32_t offset = 0, size, count = 0, last_offset = 0;
    uint8_t type;
    HistoryTransaction transaction;
    int error;
    while(offset < HistoryUsed(root)) {
        if((error = HistoryRecord(HistoryHead(root) + offset, &type, &size))) return error;
        if(type == 'T') {
            if((error = ReadTransaction(root, offset, &transaction))) return error;
            if(transaction.id > root->applied_transaction) break;
            ++count;
            last_offset = offset;
        }
        offset += size;
    }
    if(offset == HistoryUsed(root)) return 0;
    if((error = Trim(root, offset, HistoryUsed(root)))) return error;
    root->transaction_count = count;
    root->group_transaction = root->group_kind = 0;
    if(count) {
        if((error = ReadTransaction(root, last_offset, &transaction))) return error;
        transaction.next = 0;
        if((error = SaveTransaction(root, last_offset, &transaction))) return error;
    }
    return HistorySaveRoot(root);
}
static int Retire(HistoryRoot* root) {
    HistoryTransaction first, next;
    uint32_t end;
    int error;
    if(!root->transaction_count || (error = ReadTransaction(root, 0, &first)))
        return TEXT_ERROR_NO_SPACE;
    /* Never retire an in-progress command: its earlier operations must remain
     * replayable together, even if a later automatic edit cannot be recorded. */
    if(active && first.id == root->group_transaction) return TEXT_ERROR_NO_SPACE;
    if(first.id > root->applied_transaction) return TEXT_ERROR_NO_SPACE;
    end = first.next ? first.next : HistoryUsed(root);
    if((error = Trim(root, 0, end))) return error;
    --root->transaction_count;
    if(root->group_transaction == first.id) root->group_transaction = root->group_kind = 0;
    if(root->applied_transaction == first.id)
        root->applied_transaction = root->transaction_offset = 0;
    if(root->transaction_count) {
        if((error = ReadTransaction(root, 0, &next))) return error;
        next.previous = 0;
        if((error = SaveTransaction(root, 0, &next))) return error;
    }
    ++g_history.retired;
    return HistorySaveRoot(root);
}
static int Room(HistoryRoot* root, uint32_t need) {
    int error;
    if(need > WRITER_HISTORY_BUDGET - HISTORY_ROOT_SIZE) return TEXT_ERROR_NO_SPACE;
    while(root->trailer_bytes + need > WRITER_HISTORY_BUDGET ||
          (FileGetUnusedCapacity(g_editor.native->file_id) < need &&
           FileGetFreeSpace() < WRITER_CREATE_HEADROOM + need)) {
        if(!root->transaction_count || (error = Retire(root))) return TEXT_ERROR_NO_SPACE;
    }
    return HistoryReserve(need);
}
static int Initialize(HistoryRoot* root) {
    int found = HistoryReadRoot(root), error;
    TextView view;
    if(found < 0) return TEXT_ERROR_INVALID_TEXT;
    if(found) return 0;
    if(TextSourceOpen(&view)) return TEXT_ERROR_FILE;
    memset(root, 0, sizeof(*root));
    root->magic = HISTORY_MAGIC;
    root->trailer_bytes = HISTORY_ROOT_SIZE;
    root->next_transaction = 1;
    root->source_count = TextSourceCharacterIndex(&view, view.length);
    root->last_raw_caret = TextSourceLogicalOffset(g_editor.native->caret_offset);
    root->last_source_caret = TextSourceCharacterIndex(&view, root->last_raw_caret);
    if((error = HistoryReserve(HISTORY_ROOT_SIZE))) return error;
    return HistoryPacket(view.length, 'R', root, sizeof(*root), true);
}
static int Begin(uint32_t kind, uint32_t reserve) {
    HistoryRoot root;
    HistoryTransaction transaction, prior;
    uint32_t caret, offset;
    int error;
    active = changed = created = false;
    command_length = FileQuerySize(g_editor.native->file_id);
    command_saved_length = FileQuerySize(FILE_SIZE_SAVED_CURRENT);
    if((error = Initialize(&root)) || (error = DropRedo(&root))) return error;
    caret = Caret();
    if((error = Room(&root, reserve + sizeof(transaction) + 9))) return error;
    if(!(root.group_transaction && root.group_kind == kind && root.last_source_caret == caret &&
         kind && kind < 4 && !g_editor.native->selection_state &&
         (uint32_t)(GetUptimeMilliseconds() - root.last_edit_time) < 1500)) {
        while(root.transaction_count >= WRITER_HISTORY_LEVELS)
            if((error = Retire(&root))) return error;
        memset(&transaction, 0, sizeof(transaction));
        transaction.id = root.next_transaction++;
        transaction.before_caret = transaction.after_caret = caret;
        transaction.before_anchor = transaction.after_anchor = Anchor();
        transaction.before_selected = transaction.after_selected = g_editor.native->selection_state;
        transaction.before_viewport = transaction.after_viewport =
            SourceIndex(g_editor.native->viewport_offset);
        transaction.minimum_position = caret;
        if(root.applied_transaction && root.transaction_count) {
            offset = root.transaction_offset;
            if((error = ReadTransaction(&root, offset, &prior))) return error;
            transaction.previous = HistoryUsed(&root) - offset;
            prior.next = transaction.previous;
            if((error = SaveTransaction(&root, offset, &prior))) return error;
        }
        root.group_transaction = root.applied_transaction = transaction.id;
        root.group_kind = kind;
        ++root.transaction_count;
        root.transaction_offset = HistoryUsed(&root);
        if((error = HistoryAppend(&root, 'T', &transaction, sizeof(transaction)))) return error;
        created = true;
    }
    active = true;
    return 0;
}

void HistoryBreakGroup(void) {
    HistoryRoot root;
    if(active || !g_ready) return;
    g_editor.native = DocumentsEditor();
    if(HistoryReadRoot(&root) == 1 && (root.group_transaction || root.group_kind)) {
        root.group_transaction = root.group_kind = 0;
        HistorySaveRoot(&root);
    }
}
int HistoryFinish(void) {
    HistoryRoot root;
    HistoryTransaction transaction, previous;
    int error;
    if(!active) return 0;
    active = false;
    if(HistoryReadRoot(&root) != 1) return TEXT_ERROR_INVALID_TEXT;
    if((error = ReadTransaction(&root, root.transaction_offset, &transaction))) return error;
    if(created && !changed) {
        uint32_t previous_offset =
            transaction.previous ? root.transaction_offset - transaction.previous : 0;
        uint32_t previous_id = 0;
        if(transaction.previous) {
            if((error = ReadTransaction(&root, previous_offset, &previous))) return error;
            previous.next = 0;
            previous_id = previous.id;
            if((error = SaveTransaction(&root, previous_offset, &previous))) return error;
        }
        if((error = Trim(&root, root.transaction_offset, HistoryUsed(&root)))) return error;
        --root.transaction_count;
        root.applied_transaction = previous_id;
        root.transaction_offset = previous_offset;
        root.group_transaction = root.group_kind = 0;
        if((error = HistorySaveRoot(&root))) return error;
        /* Appending then removing an empty transaction can enlarge the native
         * saved extent. Restore it only when there was no recoverable tail and
         * the complete original logical extent is still present. This touches
         * the current file only, never other files or clipboard recovery. */
        if(command_length >= 0 && command_saved_length == command_length &&
           FileQuerySize(g_editor.native->file_id) == command_length &&
           FileQuerySize(FILE_SIZE_SAVED_CURRENT) > command_saved_length &&
           FileSetCurrentLength(FILE_LENGTH_SAVE_CURRENT) < 0)
            return TEXT_ERROR_FILE;
        return 0;
    }
    transaction.after_caret = Caret();
    transaction.after_anchor = Anchor();
    transaction.after_selected = g_editor.native->selection_state;
    transaction.after_viewport = SourceIndex(g_editor.native->viewport_offset);
    root.last_source_caret = transaction.after_caret;
    root.last_raw_caret = TextSourceLogicalOffset(g_editor.native->caret_offset);
    root.last_edit_time = GetUptimeMilliseconds();
    if(root.group_kind >= 4) root.group_kind = 0;
    if((error = SaveTransaction(&root, root.transaction_offset, &transaction))) return error;
    return HistorySaveRoot(&root);
}
static uint32_t EventKind(uint32_t message, uint32_t parameter) {
    if(message == MSG_CHAR) {
        if((parameter >= 32 && parameter <= 255) || parameter == 9 || parameter == 13)
            return parameter == 9 || parameter == 13 ? 4 : 1;
        if(parameter == 8) return 2;
        if(parameter == 127) return 3;
        if(parameter == 22 || parameter == 24) return 4;
    } else if(message == MSG_KEY) {
        parameter &= ~KEY_MOD_CAPS_LOCK;
        if(parameter == KEY_BACKSPACE) return 2;
        if(parameter == KEY_DELETE || parameter == (KEY_MOD_CTRL | KEY_DELETE) ||
           parameter == (KEY_MOD_CTRL | KEY_BACKSPACE))
            return 3;
        if(parameter == (KEY_MOD_CTRL | KEY_V) || parameter == (KEY_MOD_CTRL | KEY_X)) return 4;
    }
    return 0;
}
int HistoryBeginEvent(uint32_t message, uint32_t parameter) {
    uint32_t kind = EventKind(message, parameter);
    int error;
    g_editor.native = DocumentsEditor();
    if(!kind && message == MSG_KEY && !(parameter & KEY_MOD_KEY_UP) &&
       ((parameter & 127) == KEY_BACKSPACE || (parameter & 127) == KEY_DELETE)) {
        /* Do not let an unclassified native deletion bypass transaction
         * capture. Its modifier semantics need an explicit range policy. */
        HistoryBreakGroup();
        ++g_history.rejected;
        return TEXT_ERROR_INVALID_TEXT;
    }
    if(!kind) {
        if(message == MSG_KEY && !(parameter & KEY_MOD_KEY_UP)) {
            uint32_t key = parameter & 127;
            if(key == KEY_LEFT || key == KEY_RIGHT || key == KEY_UP || key == KEY_DOWN ||
               key == KEY_HOME || key == KEY_END)
                HistoryBreakGroup();
        }
        return 0;
    }
    error = Sanitize();
    if(!error && message == MSG_CHAR && kind == 1 && !g_editor.native->selection_state &&
       g_editor.native->max_length) {
        TextView view;
        error = TextSourceOpen(&view);
        if(!error && view.length >= g_editor.native->max_length) error = TEXT_ERROR_NO_SPACE;
    }
    if(!error) error = Begin(kind, parameter == 13 ? 2048 : 256);
    if(error) {
        ++g_history.rejected;
        HistoryReset();
    }
    return error;
}

static int CaptureSource(HistoryRoot* root, uint8_t type, uint32_t position, uint32_t count) {
    uint8_t bytes[HISTORY_DATA_MAX] __attribute__((aligned(2)));
    TextView view;
    TextReader reader;
    TextAtom atom;
    uint32_t done = 0;
    if(!count) return 0;
    if(TextSourceOpen(&view)) return TEXT_ERROR_FILE;
    uint32_t caret = Caret();
    reader.offset = TextSourceLogicalOffset(g_editor.native->caret_offset);
    if(position != caret) {
        if(count <= 64 && position + count == caret) {
            uint8_t character;
            for(uint32_t left = count; left; --left)
                if(TextSourcePrevious(&view, &reader.offset, &character) <= 0)
                    return TEXT_ERROR_INVALID_TEXT;
        } else
            reader.offset = TextSourcePosition(&view, position);
    }
    /* Supported source has font flags only. Plain capture does not need the
     * preceding font state, so nearby backspaces avoid scanning the prefix. */
    reader.flags = 0;
    while(done < count) {
        uint32_t length = 0;
        if(TextSourceOpen(&view)) return TEXT_ERROR_FILE;
        while(length < sizeof(bytes) && done + length < count) {
            if(TextSourceNext(&view, &reader, &atom) <= 0) return TEXT_ERROR_INVALID_TEXT;
            bytes[length++] = atom.character;
        }
        int error = HistoryAppend(root, type, bytes, length);
        if(error) return error;
        done += length;
    }
    return 0;
}
static int CaptureBytes(HistoryRoot* root, const uint8_t* bytes, uint32_t count) {
    while(count) {
        uint32_t length = count > HISTORY_DATA_MAX ? HISTORY_DATA_MAX : count;
        int error = HistoryAppend(root, 'A', bytes, length);
        if(error) return error;
        bytes += length;
        count -= length;
    }
    return 0;
}
static int CaptureClipboard(HistoryRoot* root, uint32_t* count) {
    uint8_t bytes[HISTORY_DATA_MAX] __attribute__((aligned(2)));
    const uint8_t* data = ClipboardGetData();
    uint32_t length = ClipboardGetLength(CLIPBOARD_TEXT_RAW), offset = 0, used = 0;
    /* The ordinary clipboard is plain. Only our staged paste preview is encoded. */
    bool encoded = g_editor.preview.clipboard != 0;
    *count = 0;
    while(offset < length) {
        uint8_t character = data[offset++];
        if(encoded && (character == 0xb0 || character == 0xb1 || character == 0xb2)) {
            if(offset + 1 >= length || data[offset + 1] != character)
                return TEXT_ERROR_INVALID_TEXT;
            uint8_t payload = data[offset];
            offset += 2;
            if(character != 0xb0) continue;
            character = payload;
        } else if(encoded && character == 0x8f)
            continue;
        bytes[used++] = character;
        ++*count;
        if(used == sizeof(bytes) || offset == length) {
            int error = HistoryAppend(root, 'A', bytes, used);
            if(error) return error;
            /* Allocation can relocate the clipboard too. */
            data = ClipboardGetData();
            used = 0;
        }
    }
    if(used) return HistoryAppend(root, 'A', bytes, used);
    return 0;
}
static uint32_t ClipboardSourceCount(void) {
    const uint8_t* bytes = ClipboardGetData();
    uint32_t length = ClipboardGetLength(CLIPBOARD_TEXT_RAW), count = 0;
    if(!g_editor.preview.clipboard) return length;
    for(uint32_t offset = 0; offset < length;) {
        uint8_t character = bytes[offset++];
        if(character == 0xb0 || character == 0xb1 || character == 0xb2) {
            if(offset + 1 >= length || bytes[offset + 1] != character) return UINT32_MAX;
            offset += 2;
            if(character != 0xb0) continue;
        } else if(character == 0x8f)
            continue;
        ++count;
    }
    return count;
}
static int Range(uint32_t message, uint32_t parameter, HistoryOperation* operation,
                 uint32_t* expected) {
    TextView view;
    uint32_t caret = Caret(), anchor = Anchor(), total;
    bool paste = (message == MSG_CHAR && parameter == 22) ||
                 (message == MSG_KEY && parameter == (KEY_MOD_CTRL | KEY_V));
    bool insert = message == MSG_CHAR &&
                  ((parameter >= 32 && parameter <= 255) || parameter == 9 || parameter == 13);
    uint32_t kind = EventKind(message, parameter);
    if(!kind) return 0;
    if(TextSourceOpen(&view)) return -TEXT_ERROR_FILE;
    HistoryRoot root;
    total = HistoryReadRoot(&root) == 1 ? root.source_count
                                        : TextSourceCharacterIndex(&view, view.length);
    operation->position = caret;
    operation->removed = 0;
    *expected = insert ? 1 : paste ? ClipboardSourceCount() : 0;
    if(*expected == UINT32_MAX) return -TEXT_ERROR_INVALID_TEXT;
    if(g_editor.native->selection_state) {
        operation->position = caret < anchor ? caret : anchor;
        operation->removed = caret > anchor ? caret - anchor : anchor - caret;
    } else if(kind == 2 && caret) {
        operation->position = caret - 1;
        operation->removed = 1;
    } else if(kind == 3 && caret < total)
        operation->removed = 1;
    return 1;
}
static int RawNative(TextEditor_t* editor, uint32_t message, uint32_t parameter, uint32_t context,
                     int32_t* status) {
    HistoryRoot root;
    uint32_t limit = editor->max_length;
    if(limit && HistoryReadRoot(&root) == 1 && limit <= UINT32_MAX - root.trailer_bytes)
        editor->max_length += root.trailer_bytes;
    TextSourceInvalidate();
    int handled = TextEditorHandleMessage(editor, (Message_e)message, parameter, context, status);
    editor->max_length = limit;
    TextSourceInvalidate();
    return handled;
}
static int Sanitize(void) {
    TextView view;
    if(TextSourceOpen(&view)) return TEXT_ERROR_FILE;
    /* Native End/Ctrl-A can walk past the opaque trailer. These records have
     * zero width and change no font/line state, so their live-boundary bookmark
     * has the same cursor geometry. Seeking it would unnecessarily reflow the
     * paragraph. Normalize only offsets within this validated journal tail. */
    if(TextSourceLogicalOffset(g_editor.native->caret_offset) > view.length)
        g_editor.native->caret_offset = TextSourcePhysicalOffset(view.length);
    if(TextSourceLogicalOffset(g_editor.native->selection_anchor) > view.length)
        g_editor.native->selection_anchor = TextSourcePhysicalOffset(view.length);
    if(TextSourceLogicalOffset(g_editor.native->viewport_offset) > view.length)
        g_editor.native->viewport_offset = TextSourcePhysicalOffset(view.length);
    return 0;
}

int HistoryNative(TextEditor_t* editor, uint32_t message, uint32_t parameter, uint32_t context,
                  int32_t* status) {
    HistoryRoot root;
    HistoryOperation operation;
    uint32_t expected, old_bytes, offset, need;
    int error, handled;
    if(!replaying && message == MSG_KEY && parameter == (KEY_MOD_CTRL | KEY_C)) {
        int sanitize_error = Sanitize();
        if(sanitize_error) {
            *status = sanitize_error;
            return 1;
        }
    }
    if(replaying || replacing || !active)
        return RawNative(editor, message, parameter, context, status);
    if((error = Sanitize())) goto fail;
    handled = Range(message, parameter, &operation, &expected);
    if(!handled) return RawNative(editor, message, parameter, context, status);
    if(handled < 0) {
        error = -handled;
        goto fail;
    }
    if(HistoryReadRoot(&root) != 1) {
        error = TEXT_ERROR_INVALID_TEXT;
        goto fail;
    }
    need = sizeof(operation) + 9 + operation.removed +
           (operation.removed / HISTORY_DATA_MAX + 1) * 9 + expected +
           (expected / HISTORY_DATA_MAX + 1) * 9;
    if((error = Room(&root, need))) goto fail;
    /* Metadata and the native gap share an allocation. Reserve both before
     * invoking an edit so the ROM never enters its destructive low-RAM path. */
    uint32_t gap = editor->gap_end - editor->gap_start;
    uint32_t source_room = expected * (WRITER_AS3000 ? 3 : 15) + 512;
    if(source_room > gap && (error = HistoryReserve(need + source_room - gap))) goto fail;
    operation.id = root.group_transaction;
    operation.added = expected;
    old_bytes = root.trailer_bytes;
    offset = HistoryUsed(&root);
    if((error = HistoryAppend(&root, 'O', &operation, sizeof(operation))) ||
       (error = CaptureSource(&root, 'B', operation.position, operation.removed)))
        goto rollback;
    if((message == MSG_CHAR && parameter == 22) ||
       (message == MSG_KEY && parameter == (KEY_MOD_CTRL | KEY_V)))
        error = CaptureClipboard(&root, &operation.added);
    else if(expected) {
        uint8_t character = parameter;
        error = CaptureBytes(&root, &character, 1);
    }
    if(error) goto rollback;
    if(operation.added != expected && (error = HistoryPacket(HistoryHead(&root) + offset, 'O',
                                                             &operation, sizeof(operation), false)))
        goto rollback;
    handled = RawNative(editor, message, parameter, context, status);
    if(handled != 1 || *status) {
        error = *status ? *status : TEXT_ERROR_INVALID_TEXT;
        goto rollback;
    }
    root.source_count = root.source_count - operation.removed + operation.added;
    root.last_source_caret = operation.position + operation.added;
    root.last_raw_caret = TextSourceLogicalOffset(editor->caret_offset);
    if((error = HistorySaveRoot(&root))) goto fail;
    changed = true;
    return handled;
rollback:
    Trim(&root, old_bytes - HISTORY_ROOT_SIZE, HistoryUsed(&root));
fail:
    ++g_history.errors;
    if(error == TEXT_ERROR_NO_SPACE) ++g_history.rejected;
    *status = error;
    return 1;
}

int HistoryPrepareReplacement(const uint8_t* bytes, uint32_t length) {
    HistoryRoot root;
    HistoryOperation operation;
    uint32_t caret, anchor, need;
    int error;
    g_editor.native = DocumentsEditor();
    caret = Caret();
    anchor = Anchor();
    operation.position = caret < anchor ? caret : anchor;
    operation.removed = caret > anchor ? caret - anchor : anchor - caret;
    operation.added = length;
    need = sizeof(operation) + 9 + operation.removed +
           (operation.removed / HISTORY_DATA_MAX + 1) * 9 + length +
           (length / HISTORY_DATA_MAX + 1) * 9;
    if((error = Begin(4, need))) return error;
    if(HistoryReadRoot(&root) != 1) return TEXT_ERROR_INVALID_TEXT;
    operation.id = root.group_transaction;
    replacement_total = root.source_count - operation.removed + length;
    replacement_old_bytes = root.trailer_bytes;
    if((error = HistoryAppend(&root, 'O', &operation, sizeof(operation))) ||
       (error = CaptureSource(&root, 'B', operation.position, operation.removed)) ||
       (error = CaptureBytes(&root, bytes, length))) {
        Trim(&root, replacement_old_bytes - HISTORY_ROOT_SIZE, HistoryUsed(&root));
        HistoryFinish();
        return error;
    }
    replacing = true;
    return 0;
}
int HistoryFinishReplacement(int result) {
    HistoryRoot root;
    replacing = false;
    if(HistoryReadRoot(&root) != 1) return TEXT_ERROR_INVALID_TEXT;
    if(result) {
        int error = Trim(&root, replacement_old_bytes - HISTORY_ROOT_SIZE, HistoryUsed(&root));
        if(error) return error;
    } else {
        root.source_count = replacement_total;
        root.last_raw_caret = UINT32_MAX;
        int error = HistorySaveRoot(&root);
        if(error) return error;
        changed = true;
    }
    int error = HistoryFinish();
    return result ? result : error;
}

static int Restore(uint32_t caret, uint32_t anchor, uint32_t selected, uint32_t viewport) {
    TextView view;
    TextScan_t scan;
    int32_t status;
    if(TextSourceOpen(&view)) return TEXT_ERROR_FILE;
    uint32_t raw_caret = TextSourcePosition(&view, caret),
             raw_anchor = TextSourcePosition(&view, anchor);
    uint32_t raw_viewport = TextSourcePosition(&view, viewport);
    g_editor.native->viewport_offset = TextSourcePhysicalOffset(raw_viewport);
    g_editor.native->viewport_scan_flags = TextSourceFlagsAt(&view, raw_viewport);
    g_editor.native->viewport_scan_line = 0;
    g_editor.native->selection_anchor = TextSourcePhysicalOffset(raw_anchor);
    g_editor.native->selection_flags = TextSourceFlagsAt(&view, raw_anchor);
    g_editor.native->selection_state = selected;
    TextScanInit(g_editor.native, &scan, TEXT_POSITION_START);
    scan.offset = TextSourcePhysicalOffset(raw_caret);
    TextSourceInvalidate();
    status = TextEditorSetScanPosition(&scan, true);
    TextSourceInvalidate();
    return status;
}
static int ReplayData(HistoryRoot* root, uint32_t offset, uint8_t wanted, uint32_t count,
                      uint32_t position) {
    uint8_t bytes[HISTORY_DATA_MAX] __attribute__((aligned(2))),
        encoded[HISTORY_DATA_MAX * 3] __attribute__((aligned(2)));
    uint32_t done = 0, size;
    uint8_t type;
    int error;
    bool bulk = count >= HISTORY_DATA_MAX;
    if(bulk) {
        uint32_t scan = offset, seen = 0, encoded_length = 0;
        while(scan < HistoryUsed(root) && seen < count) {
            if((error = HistoryRecord(HistoryHead(root) + scan, &type, &size))) return error;
            if(type == wanted) {
                if((error = HistoryRead(HistoryHead(root) + scan + 3, bytes, size - 9)))
                    return error;
                for(uint32_t index = 0; index < size - 9 && seen < count; ++index) {
                    uint8_t character = bytes[index];
                    encoded_length +=
                        ((character >= 0xa1 && character <= 0xbf) || character == 0x8f) ? 3 : 1;
                    ++seen;
                }
            } else if(type == 'T' || type == 'O')
                break;
            scan += size;
        }
        if(seen != count) return TEXT_ERROR_INVALID_TEXT;
        if((error = HistoryInsertSpace(position, encoded_length))) return error;
    }
    while(offset < HistoryUsed(root) && done < count) {
        if((error = HistoryRecord(HistoryHead(root) + offset, &type, &size))) return error;
        if(type == wanted) {
            if((error = HistoryRead(HistoryHead(root) + offset + 3, bytes, size - 9))) return error;
            uint32_t used = 0;
            for(uint32_t index = 0; index < size - 9 && done < count; ++index) {
                uint8_t character = bytes[index];
                if((character >= 0xa1 && character <= 0xbf) || character == 0x8f) {
                    encoded[used++] = 0xb0;
                    encoded[used++] = character;
                    encoded[used++] = 0xb0;
                } else
                    encoded[used++] = character;
                ++done;
            }
            if((error = bulk ? HistoryOverwrite(position, encoded, used)
                             : HistoryInsert(position, encoded, used)))
                return error;
            position += used;
        } else if(type == 'T' || type == 'O')
            break;
        offset += size;
    }
    return done == count ? 0 : TEXT_ERROR_INVALID_TEXT;
}
static int ApplyOperation(HistoryRoot* root, uint32_t offset, bool redo) {
    HistoryOperation operation;
    TextView view;
    int error;
    if((error = HistoryRead(HistoryHead(root) + offset + 3, &operation, sizeof(operation))))
        return error;
    uint32_t remove = redo ? operation.removed : operation.added,
             add = redo ? operation.added : operation.removed;
    if(operation.position > root->source_count || remove > root->source_count - operation.position)
        return TEXT_ERROR_INVALID_TEXT;
    if(TextSourceOpen(&view)) return TEXT_ERROR_FILE;
    uint32_t start = TextSourcePosition(&view, operation.position),
             end = TextSourcePosition(&view, operation.position + remove);
    if(end > start && (error = HistoryDelete(start, end - start))) return error;
    if((error = ReplayData(root, offset + sizeof(operation) + 9, redo ? 'A' : 'B', add, start)))
        return error;
    root->source_count = root->source_count - remove + add;
    root->last_raw_caret = UINT32_MAX;
    return HistorySaveRoot(root);
}
static int Move(bool redo) {
    HistoryRoot root;
    HistoryTransaction transaction, previous;
    uint32_t offset, end, size, position, previous_id = 0, previous_offset = 0, added = 0;
    uint8_t type;
    int error;
    g_editor.native = DocumentsEditor();
    if(HistoryReadRoot(&root) != 1 || !root.transaction_count) return 0;
    TextView live;
    if(TextSourceOpen(&live) || TextSourceCharacterIndex(&live, live.length) != root.source_count)
        return TEXT_ERROR_INVALID_TEXT;
    offset = root.applied_transaction ? root.transaction_offset : 0;
    if(root.applied_transaction) {
        if((error = ReadTransaction(&root, offset, &transaction))) return error;
        if(redo) {
            if(!transaction.next) return 0;
            offset += transaction.next;
        }
    } else if(!redo)
        return 0;
    if((error = ReadTransaction(&root, offset, &transaction))) return error;
    end = transaction.next ? offset + transaction.next : HistoryUsed(&root);
    if(transaction.previous) {
        previous_offset = offset - transaction.previous;
        if((error = ReadTransaction(&root, previous_offset, &previous))) return error;
        previous_id = previous.id;
    }
    /* Reserve for every restored byte and worst-case derived face controls
     * before the first deletion. Rejection leaves source and journal unchanged. */
    position = offset + sizeof(transaction) + 9;
    while(position < end) {
        if((error = HistoryRecord(HistoryHead(&root) + position, &type, &size))) return error;
        if(type == 'O') {
            HistoryOperation operation;
            if((error =
                    HistoryRead(HistoryHead(&root) + position + 3, &operation, sizeof(operation))))
                return error;
            uint32_t count = redo ? operation.added : operation.removed;
            if(count > (UINT32_MAX - added) / 15) return TEXT_ERROR_NO_SPACE;
            added += count * 15;
        }
        position += size;
    }
    if((error = HistoryReserve(added + 2048))) {
        ++g_history.rejected;
        return error;
    }
    uint32_t editor_limit = g_editor.native->max_length;
    /* A lower size preference must not prevent restoring previously accepted
     * source. The current limit applies again to subsequent new edits. */
    g_editor.native->max_length = 0;
    replaying = true;
    if(redo) {
        position = offset + sizeof(transaction) + 9;
        while(position < end) {
            if((error = HistoryRecord(HistoryHead(&root) + position, &type, &size))) break;
            if(type == 'O' && (error = ApplyOperation(&root, position, true))) break;
            position += size;
        }
    } else {
        position = end;
        while(position > offset + sizeof(transaction) + 9) {
            uint8_t length;
            if((error = HistoryRead(HistoryHead(&root) + position - 2, &length, 1))) break;
            if(length > position || length < 9) {
                error = TEXT_ERROR_INVALID_TEXT;
                break;
            }
            position -= length;
            if((error = HistoryRecord(HistoryHead(&root) + position, &type, &size))) break;
            if(type == 'O' && (error = ApplyOperation(&root, position, false))) break;
        }
    }
    if(!error) {
        root.applied_transaction = redo ? transaction.id : previous_id;
        root.transaction_offset = redo ? offset : previous_offset;
        root.group_transaction = root.group_kind = 0;
        error = HistorySaveRoot(&root);
    }
    if(!error) {
        /* Public layout only: derived style controls are rebuilt from live
         * source, never stored as user edits in the journal. */
        g_editor.native->selection_state = 0;
        g_editor.native->caret_offset = TextSourcePhysicalOffset(0);
        g_editor.native->viewport_offset = TextSourcePhysicalOffset(0);
        error = EditorFeaturesRestyle();
    }
    if(!error)
        error = Restore(redo ? transaction.after_caret : transaction.before_caret,
                        redo ? transaction.after_anchor : transaction.before_anchor,
                        redo ? transaction.after_selected : transaction.before_selected,
                        redo ? transaction.after_viewport : transaction.before_viewport);
    if(!error) {
        root.last_raw_caret = TextSourceLogicalOffset(g_editor.native->caret_offset);
        root.last_source_caret = redo ? transaction.after_caret : transaction.before_caret;
        error = HistorySaveRoot(&root);
    }
    replaying = false;
    g_editor.native->max_length = editor_limit;
    if(error)
        ++g_history.errors;
    else if(redo)
        ++g_history.redos;
    else
        ++g_history.undos;
    return error;
}
bool HistoryHandleShortcut(uint32_t message, uint32_t parameter, int32_t* result) {
    uint32_t key = parameter & ~KEY_MOD_CAPS_LOCK;
    bool undo = (message == MSG_KEY && key == (KEY_MOD_CTRL | KEY_Z)) ||
                (message == MSG_CHAR && parameter == 26);
    bool redo = (message == MSG_KEY && (key == (KEY_MOD_CTRL | KEY_Y) ||
                                        key == (KEY_MOD_CTRL | KEY_MOD_LEFTSHIFT | KEY_Z) ||
                                        key == (KEY_MOD_CTRL | KEY_MOD_RIGHTSHIFT | KEY_Z))) ||
                (message == MSG_CHAR && parameter == 25);
    if(!undo && !redo) return false;
    *result = Move(redo);
    return true;
}

int HistoryNormalizeSelection(void) {
    g_editor.native = DocumentsEditor();
    return Sanitize();
}

int HistoryInsertPlain(TextScan_t* scan, const uint8_t* bytes, uint32_t length) {
    HistoryRoot root;
    TextEditor_t* editor = g_editor.native;
    uint32_t limit = editor->max_length;
    if(limit && HistoryReadRoot(&root) == 1 && limit <= UINT32_MAX - root.trailer_bytes)
        editor->max_length += root.trailer_bytes;
    TextSourceInvalidate();
    int error = TextScanInsert(scan, (void*)bytes, length, TEXT_BYTES_PLAIN);
    editor->max_length = limit;
    TextSourceInvalidate();
    return error;
}
