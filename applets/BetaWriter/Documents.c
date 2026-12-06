#include "Documents.h"
#include "FontMenu.h"
#include "EditorFeatures.h"
#include "History.h"
#include "NativeEditor.h"
#include <string.h>

Workspace g_workspaces[WRITER_SLOTS];
uint16_t g_active_slot, g_ready;
uint32_t g_max_length = WRITER_MAX_LENGTH;
static uint32_t fingerprints[WRITER_SLOTS];
static uint16_t checkpoint_ids[WRITER_SLOTS], checkpoint_valid;
static uint8_t external_change[WRITER_SLOTS];

static uint32_t Fingerprint(uint16_t id) {
    int32_t size = FileQuerySize(id);
    const uint8_t* bytes = FileBindState(id, NULL, NULL, NULL, NULL);
    uint32_t hash = 2166136261UL;
    if(size < 0 || size > FileGetCapacity(id) || (!bytes && size)) return 0;
    while(size--)
        hash = (hash ^ *bytes++) * 16777619UL;
    return hash;
}

/* The updater may replace/retag/renumber files without our editor callbacks.
 * Capture only at a quiescent boundary, then compare before saving or using
 * any old gap offsets. No file-buffer pointer survives this boundary. */
void DocumentsCheckpoint(void) {
    unsigned i;
    for(i = 0; i < WRITER_SLOTS; ++i) {
        int32_t id = FileFindByTag(g_slot_keys[i]);
        checkpoint_ids[i] = id > 0 ? id : 0;
        fingerprints[i] = checkpoint_ids[i] ? Fingerprint(checkpoint_ids[i]) : 0;
    }
    checkpoint_valid = 1;
}

bool DocumentsReconcile(void) {
    unsigned i;
    bool changed = false;
    if(!checkpoint_valid) return false;
    for(i = 0; i < WRITER_SLOTS; ++i) {
        int32_t id = FileFindByTag(g_slot_keys[i]);
        if(id != checkpoint_ids[i] || (id > 0 && Fingerprint(id) != fingerprints[i])) {
            changed = true;
            external_change[i] = 1;
        }
    }
    if(changed) {
        for(i = 0; i < WRITER_SLOTS; ++i)
            g_workspaces[i].loaded = 0;
        g_ready = 0;
        HistoryReset();
    }
    checkpoint_valid = 0;
    return changed;
}
const uint8_t g_slot_keys[WRITER_SLOTS] = {KEY_FILE_1, KEY_FILE_2, KEY_FILE_3, KEY_FILE_4,
                                           KEY_FILE_5, KEY_FILE_6, KEY_FILE_7, KEY_FILE_8};
_Static_assert(sizeof(TextEditor_t) == 94, "native editor ABI");
_Static_assert(sizeof(Workspace) == 96, "owned workspace layout");

TextEditor_t* DocumentsEditor(void) {
    return &g_workspaces[g_active_slot].editor;
}

void DocumentsDefaultName(unsigned slot, char name[16]) {
    memcpy(name, "File 1", 7);
    name[5] += slot;
}

static int32_t Create(const char* name) {
    int32_t previous, created;
    /* FileCreate rejects a full 127-entry global table before allocating.
     * Leave room for the record, 512-byte allocation and another allocation
     * unit: never deliberately invoke its clipboard/saved-length fallback. */
    if(FileGetFreeSpace() < WRITER_CREATE_HEADROOM) return TEXT_ERROR_NO_SPACE;
    previous = FileGetCurrentId();
    FileClose();
    created = FileCreate(0, name, 512, 512);
    if(previous > 0 && FileOpen(previous, FILE_OPEN_KEEP_POSITION) < 0) {
        if(created > 0 && created <= UINT16_MAX) FileDelete(created);
        return TEXT_ERROR_CURRENT_FILE;
    }
    return created;
}

static bool DefaultName(const char* name) {
    unsigned i;
    const char prefix[] = "file ";
    if(strlen(name) != 6 || name[5] < '1' || name[5] > '8') return false;
    for(i = 0; i < 5; ++i)
        if(tolower((uint8_t)name[i]) != prefix[i]) return false;
    return true;
}

int32_t DocumentsAuthorize(uint16_t id) {
    uint16_t resolved = 0;
    char password[8];
    int32_t result;
    if(!FileGetPasswordProtection()) return 0;
    result = FileAccessPassword(id, password, 1);
    if(result < 0) return result;
    if(!password[0]) return 0;
    return FilePromptPassword(id, 0, 1, 0, 0, &resolved) && resolved == id ? 0 : -1;
}

static int32_t ValidateExtent(uint16_t id, int32_t length) {
    const uint8_t* data;
    uint32_t i, body_end, journal_count, source_count = 0;
    if(length < 0) return length;
    if(length > FileGetCapacity(id)) return TEXT_ERROR_INVALID_TEXT;
    int history_error = HistoryValidateExtent(id, length, &body_end, &journal_count);
    if(history_error) return history_error;
    data = FileBindState(id, NULL, NULL, NULL, NULL);
    length = body_end;
    if(!data && length) return TEXT_ERROR_FILE;
    /* No allocation, editor initialization or file writes during inspection.
     * Escaped literal bytes are not interpreted as control records. Opaque
     * records (including every experimental history format) are deferred. */
    for(i = 0; i < (uint32_t)length; ++i) {
        uint8_t c = data[i];
        if(c >= 0xb0 && c <= 0xb2) {
            if(i + 2 >= (uint32_t)length || data[i + 2] != c) return TEXT_ERROR_INVALID_TEXT;
            if(c != 0xb0 && (data[i + 1] & 3)) return WRITER_ERROR_UNSUPPORTED;
            if(c == 0xb0) ++source_count;
            i += 2;
        } else if(c == 0xa8 || c == 0x9d || c == 0xb3 || c == 0xb4 || c == 0xb7 ||
                  (c >= 0xb8 && c <= 0xbb) || (c >= 0xbe && c <= 0xbf)) {
            return WRITER_ERROR_UNSUPPORTED;
        } else if(!c)
            return TEXT_ERROR_INVALID_TEXT;
        else if(c != 0xa7 && c != 0x8f)
            ++source_count;
    }
    if(journal_count != UINT32_MAX && journal_count != source_count) return TEXT_ERROR_INVALID_TEXT;
    return 0;
}

int32_t DocumentsValidate(uint16_t id) {
    return ValidateExtent(id, FileQuerySize(id));
}

static uint32_t SourceOffset(TextEditor_t* editor, uint32_t raw);
static int32_t RestoreSelection(TextEditor_t* editor, uint32_t anchor, uint32_t caret,
                                uint16_t selection);

int32_t DocumentsSave(void) {
    int32_t result;
    uint16_t selection;
    uint32_t anchor = 0, caret = 0;
    if(!g_ready || !g_workspaces[g_active_slot].loaded) return 0;
    if((result = DocumentsValidate(DocumentsEditor()->file_id))) {
        g_workspaces[g_active_slot].loaded = 0;
        g_ready = 0;
        return result;
    }
    if(DocumentsEditor()->gap_end - DocumentsEditor()->gap_start < 512 && FileGetFreeSpace() < 1024)
        return TEXT_ERROR_NO_SPACE;
    if((result = HistoryNormalizeSelection())) return result;
    selection = DocumentsEditor()->selection_state;
    if(selection) {
        anchor = SourceOffset(DocumentsEditor(), DocumentsEditor()->selection_anchor);
        caret = SourceOffset(DocumentsEditor(), DocumentsEditor()->caret_offset);
    }
    EditorFeaturesReset();
    uint32_t maximum = DocumentsEditor()->max_length;
    DocumentsEditor()->max_length = 0;
    result = TextEditorSavePosition(DocumentsEditor());
    DocumentsEditor()->max_length = maximum;
    if(!result && selection) result = RestoreSelection(DocumentsEditor(), anchor, caret, selection);
    return result;
}

static void Rebind(void) {
    unsigned i;
    for(i = 0; i < WRITER_SLOTS; ++i) {
        int32_t id = FileFindByTag(g_slot_keys[i]);
        if(id <= 0) g_workspaces[i].loaded = 0;
        g_workspaces[i].editor.file_id = id > 0 ? id : 0;
    }
}

static uint32_t SourceOffset(TextEditor_t* editor, uint32_t raw) {
    const uint8_t* data = FileBindState(editor->file_id, NULL, NULL, NULL, NULL);
    uint32_t p = 0, count = 0, length = FileQuerySize(editor->file_id);
    /* Same source-ordinal convention as CoWriter's bookmarks. Only validated
     * tokens are walked here; this does not edit, wrap or render text. Saving
     * and refreshing the native gap can otherwise collapse an active selection. */
    while(p < raw && p < length) {
        uint8_t c;
        if(p == editor->gap_start && editor->gap_end > p) {
            p = editor->gap_end;
            continue;
        }
        c = data[p];
        if(c == 0xb0) {
            p += 3;
            if(p <= raw) ++count;
        } else if(c == 0xb1 || c == 0xb2)
            p += 3;
        else if(c == 0xbf)
            p += data[p + 1];
        else {
            ++p;
            if(c != 0x8f) ++count;
        }
    }
    return count;
}

static uint32_t SourcePosition(TextEditor_t* editor, uint32_t count, uint16_t* flags) {
    const uint8_t* data = FileBindState(editor->file_id, NULL, NULL, NULL, NULL);
    uint32_t p = 0, length = FileQuerySize(editor->file_id);
    *flags = 0;
    while(count && p < length) {
        uint8_t c;
        if(p == editor->gap_start && editor->gap_end > p) {
            p = editor->gap_end;
            continue;
        }
        c = data[p];
        if(c == 0xbf)
            p += data[p + 1];
        else if(c == 0xb1 || c == 0xb2) {
            if(c == 0xb1)
                *flags |= data[p + 1];
            else
                *flags &= ~data[p + 1];
            p += 3;
        } else {
            p += c == 0xb0 ? 3 : 1;
            if(c != 0x8f) --count;
        }
    }
    if(p == editor->gap_start) p = editor->gap_end;
    return p;
}

static int32_t RestoreSelection(TextEditor_t* editor, uint32_t anchor, uint32_t caret,
                                uint16_t selection) {
    TextScan_t scan;
    uint32_t raw_anchor;
    uint16_t flags;
    raw_anchor = SourcePosition(editor, anchor, &flags);
    TextScanInit(editor, &scan, TEXT_POSITION_START);
    scan.offset = SourcePosition(editor, caret, &scan.flags);
    editor->selection_anchor = raw_anchor;
    editor->selection_flags = flags;
    editor->selection_state = selection;
    return TextEditorSetScanPosition(&scan, true);
}

int32_t DocumentsActivate(unsigned slot) {
    Workspace* workspace;
    int32_t id, result, status;
    uint16_t selection = 0;
    uint32_t anchor = 0, caret = 0;
    bool fresh;
    if(slot >= WRITER_SLOTS) return TEXT_ERROR_FILE;
    if(FileGetUserName(1, NULL)) return WRITER_ERROR_UNSUPPORTED;
    /* Neo 3.15 FileOpen snapshots every saved length if its new spare
     * capacity is below 25 KiB (43A8EE). Refuse that destructive path. */
    if(FileGetFreeSpace() < WRITER_CREATE_HEADROOM) return TEXT_ERROR_NO_SPACE;
    id = FileFindByTag(g_slot_keys[slot]);
    if(id <= 0) return TEXT_ERROR_FILE;
    if((result = DocumentsSave())) return result;
    if((result = DocumentsAuthorize(id)) || (result = DocumentsValidate(id))) {
        if(g_ready) FileOpen(DocumentsEditor()->file_id, FILE_OPEN_KEEP_POSITION);
        return result;
    }
    if(external_change[slot]) {
        if(FileOpen(id, FILE_OPEN_KEEP_POSITION) < 0) return TEXT_ERROR_FILE;
        if((result = HistoryDiscardExternal(id))) return result;
        external_change[slot] = 0;
    }
    workspace = &g_workspaces[slot];
    fresh = !workspace->loaded || workspace->editor.file_id != id;
    if(workspace->loaded && workspace->editor.file_id == id) {
        result = FileOpen(id, FILE_OPEN_KEEP_POSITION);
        if(result >= 0) {
            selection = workspace->editor.selection_state;
            if(selection) {
                anchor = SourceOffset(&workspace->editor, workspace->editor.selection_anchor);
                caret = SourceOffset(&workspace->editor, workspace->editor.caret_offset);
            }
            result = NativeEditorRefresh(&workspace->editor);
        }
    } else {
        workspace->loaded = 0;
        result = TextEditorInit(&workspace->editor, id,
            WRITER_AS3000 ? TEXT_EDITOR_EDITABLE : TEXT_EDITOR_SCROLLBAR,
            0, 0, 0, 40, 4);
        if(!result) {
            uint32_t content = HistoryEditorContentLength(&workspace->editor);
            workspace->editor.max_length = content > g_max_length ? content : g_max_length;
        }
    }
    if(result) {
        if(g_ready) FileOpen(DocumentsEditor()->file_id, FILE_OPEN_KEEP_POSITION);
        return result;
    }
    workspace->loaded = 1;
    g_active_slot = slot;
    g_ready = 1;
    TextEditorHandleMessage(&workspace->editor, MSG_REFRESH, MSG_REFRESH_FONTS, 0, &status);
    if(!status) status = FontMenuApply(&workspace->editor);
    if(!status && selection)
        status = RestoreSelection(&workspace->editor, anchor, caret, selection);
    EditorFeaturesReset();
    if(!status && fresh) status = EditorFeaturesRestyle();
    return status;
}

int32_t DocumentsStart(void) {
    unsigned i, selected = g_active_slot;
    int32_t current = FileGetCurrentId();
    char name[16];
    DocumentsReconcile();
    /* Multi-user policy needs separate qualification; do not expose or create
     * another profile's records while implementing the single-user foundation. */
    if(FileGetUserName(1, NULL)) return WRITER_ERROR_UNSUPPORTED;
    for(i = 0; i < WRITER_SLOTS; ++i) {
        int32_t id = FileFindByTag(g_slot_keys[i]);
        if(id <= 0) {
            DocumentsDefaultName(i, name);
            id = Create(name);
            if(id <= 0 || id > UINT16_MAX) return id;
            if(FileAccessTag(id, g_slot_keys[i], NULL)) return TEXT_ERROR_FILE;
        }
        if(!g_ready && id == current) selected = i;
    }
    Rebind();
    return DocumentsActivate(selected);
}

bool DocumentsNamed(uint16_t id) {
    char name[16];
    if(!FileAccessName(id, name, 0)) return false;
    return !DefaultName(name);
}

bool DocumentsEmpty(void) {
    TextScan_t scan;
    if(TextScanInit(DocumentsEditor(), &scan, TEXT_POSITION_START)) return false;
    return TextScanRead(&scan, 1, NULL, false, TEXT_BYTES_PLAIN, false, false, false, false,
                        NULL) == 0;
}

int32_t DocumentsRename(const char* name) {
    char normalized[16];
    unsigned length = strlen(name);
    if(length > 15) return WRITER_ERROR_NAME;
    while(length && name[length - 1] == ' ')
        --length;
    memcpy(normalized, name, length);
    normalized[length] = 0;
    if(!length || DefaultName(normalized)) return WRITER_ERROR_NAME;
    return FileAccessName(DocumentsEditor()->file_id, normalized, 1) ? 0 : WRITER_ERROR_NAME;
}

int32_t DocumentsClose(void) {
    char name[16];
    int32_t id, result;
    uint16_t old = DocumentsEditor()->file_id;
    if(!DocumentsNamed(old)) return DocumentsEmpty() ? 0 : WRITER_ERROR_KEEP_TEXT;
    if(FileGetFreeSpace() < WRITER_CREATE_HEADROOM) return TEXT_ERROR_NO_SPACE;
    if((result = DocumentsSave())) return result;
    DocumentsDefaultName(g_active_slot, name);
    id = Create(name);
    if(id <= 0 || id > UINT16_MAX) return id;
    if(FileAccessTag(old, WRITER_UNBOUND, NULL) ||
       FileAccessTag(id, g_slot_keys[g_active_slot], NULL)) {
        FileAccessTag(old, g_slot_keys[g_active_slot], NULL);
        FileDelete(id);
        Rebind();
        return TEXT_ERROR_FILE;
    }
    g_workspaces[g_active_slot].loaded = 0;
    g_ready = 0;
    Rebind();
    return DocumentsActivate(g_active_slot);
}

int32_t DocumentsOpen(uint16_t id) {
    uint16_t tag;
    unsigned i;
    int32_t result;
    uint16_t old = DocumentsEditor()->file_id;
    if((result = DocumentsSave())) return result;
    if(FileAccessTag(id, 0, &tag)) return TEXT_ERROR_FILE;
    for(i = 0; i < WRITER_SLOTS; ++i)
        if(tag == g_slot_keys[i]) return DocumentsActivate(i);
    if(!DocumentsNamed(old) && !DocumentsEmpty()) return WRITER_ERROR_KEEP_TEXT;
    if((result = DocumentsAuthorize(id)) || (result = DocumentsValidate(id))) return result;
    if(FileAccessTag(id, g_slot_keys[g_active_slot], NULL)) return TEXT_ERROR_FILE;
    if(DocumentsNamed(old))
        result = FileAccessTag(old, WRITER_UNBOUND, NULL);
    else
        result = FileDelete(old);
    if(result) {
        FileAccessTag(id, tag, NULL);
        return result;
    }
    g_workspaces[g_active_slot].loaded = 0;
    g_ready = 0;
    Rebind();
    return DocumentsActivate(g_active_slot);
}

int32_t DocumentsClear(void) {
    if(DocumentsNamed(DocumentsEditor()->file_id)) return DocumentsClose();
    if(DocumentsEditor()->gap_end - DocumentsEditor()->gap_start < 512 && FileGetFreeSpace() < 1024)
        return TEXT_ERROR_NO_SPACE;
    EditorFeaturesReset();
    return TextEditorClear(DocumentsEditor());
}

int32_t DocumentsRecover(bool all) {
    int32_t length = FileQuerySize(DocumentsEditor()->file_id);
    int32_t saved = FileQuerySize(FILE_SIZE_SAVED_CURRENT);
    int32_t result;
    if(length < 0 || saved < 0) return TEXT_ERROR_FILE;
    if(saved <= length) return 0;
    if(FileGetFreeSpace() < WRITER_CREATE_HEADROOM) return TEXT_ERROR_NO_SPACE;
    if(!all && saved > length + 40) saved = length + 40;
    if((result = ValidateExtent(DocumentsEditor()->file_id, saved))) return result;
    result = FileSetCurrentLength(all ? FILE_LENGTH_RESTORE_SAVED : FILE_LENGTH_GROW_TOWARD_SAVED);
    if(result < 0) return result;
    EditorFeaturesReset();
    return NativeEditorRefresh(DocumentsEditor());
}

int32_t DocumentsDelete(void) {
    char temporary[16] = "$Writer-new", name[16];
    uint16_t old = DocumentsEditor()->file_id;
    int32_t id, result;
    if(FileGetFreeSpace() < WRITER_CREATE_HEADROOM) return TEXT_ERROR_NO_SPACE;
    if((result = DocumentsSave())) return result;
    id = Create(temporary);
    if(id <= 0 || id > UINT16_MAX) return id;
    if((result = FileDelete(old))) {
        FileDelete(id);
        Rebind();
        return result;
    }
    /* IDs can change after deletion. Find the new record by its unique name. */
    for(id = 1; id < 128; ++id) {
        char candidate[16];
        if(FileAccessName(id, candidate, 0) && !strcmp(candidate, temporary)) break;
    }
    if(id == 128) return TEXT_ERROR_FILE;
    DocumentsDefaultName(g_active_slot, name);
    if(!FileAccessName(id, name, 1) || FileAccessTag(id, g_slot_keys[g_active_slot], NULL))
        return TEXT_ERROR_FILE;
    g_workspaces[g_active_slot].loaded = 0;
    g_ready = 0;
    Rebind();
    return DocumentsActivate(g_active_slot);
}

unsigned DocumentsScanCatalog(unsigned selected, uint16_t* selected_id, char selected_name[16]) {
    unsigned id, count = 0;
    /* Neo 3.15 FileCreate caps the entire RAM table at 127 records. Group 0
     * is the single-user namespace; multi-user startup is rejected above. */
    for(id = 1; id < 128; ++id) {
        uint16_t tag;
        if(FileResolveId(id, 0) != (int32_t)id || FileAccessTag(id, 0, &tag)) continue;
        if(tag != WRITER_UNBOUND) {
            unsigned i;
            for(i = 0; i < WRITER_SLOTS && tag != g_slot_keys[i]; ++i) {
            }
            if(i == WRITER_SLOTS) continue;
        }
        if(!DocumentsNamed(id)) continue;
        if(count == selected) {
            if(selected_name && !FileAccessName(id, selected_name, 0)) continue;
            if(selected_id) *selected_id = id;
        }
        ++count;
    }
    return count;
}
