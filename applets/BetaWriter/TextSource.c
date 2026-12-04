#include "TextSource.h"
#include "History.h"

static TextView bound_view;
static uint16_t bound_file;
static uint8_t bound_valid;

void TextSourceInvalidate(void) {
    bound_valid = 0;
}

int TextSourceOpenRaw(TextView* view) {
    int32_t length;
    if(g_editor.preview.clipboard) g_editor.preview.data = (uint8_t*)ClipboardGetData() + 6;
    if(g_editor.native->gap_start > g_editor.native->gap_end) return TEXT_ERROR_INVALID_TEXT;
    if(bound_valid && bound_file == g_editor.native->file_id &&
       bound_view.gap_start == g_editor.native->gap_start &&
       bound_view.gap_size == g_editor.native->gap_end - g_editor.native->gap_start) {
        *view = bound_view;
        if(g_editor.preview.active)
            view->length = view->length - g_editor.preview.removed_length + g_editor.preview.length;
        return 0;
    }
    length = FileQuerySize(g_editor.native->file_id);
    if(length < 0) return TEXT_ERROR_FILE;
    view->data = FileBindState(g_editor.native->file_id, 0, 0, 0, 0);
    view->gap_start = g_editor.native->gap_start;
    view->gap_size = g_editor.native->gap_end - g_editor.native->gap_start;
    if(!view->data || g_editor.native->gap_end > (uint32_t)length) return TEXT_ERROR_FILE;
    view->length = length - view->gap_size;
    bound_view = *view;
    bound_file = g_editor.native->file_id;
    bound_valid = 1;
    if(g_editor.preview.active)
        view->length = view->length - g_editor.preview.removed_length + g_editor.preview.length;
    return 0;
}

int TextSourceOpen(TextView* view) {
    int error = TextSourceOpenRaw(view);
    if(!error) {
        uint32_t raw_length = FileQuerySize(g_editor.native->file_id) - view->gap_size;
        uint32_t body_length = HistorySourceLength(raw_length);
        view->length -= raw_length - body_length;
    }
    return error;
}

/* Returns zero at EOF, positive for a character, negative for foreign structure. */
int TextSourceNext(const TextView* view, TextReader* reader, TextAtom* atom) {
    uint8_t character, control_flags;
    atom->control_offset = reader->offset;
    atom->previous_flags = reader->flags;
    while(reader->offset < view->length) {
        character = TextSourceByte(view, reader->offset);
        if(character == 0xbf) {
            uint32_t record_length;
            if(reader->offset + 3 >= view->length) return -1;
            record_length = TextSourceByte(view, reader->offset + 1);
            if(record_length < 4 || reader->offset + record_length > view->length ||
               TextSourceByte(view, reader->offset + record_length - 2) != record_length ||
               TextSourceByte(view, reader->offset + record_length - 1) != character)
                return -1;
            reader->offset += record_length;
            atom->control_offset = reader->offset;
            atom->previous_flags = reader->flags;
            continue;
        }
        if(character == EDITOR_TOKEN_WRAP) {
            ++reader->offset;
            atom->control_offset = reader->offset;
            atom->previous_flags = reader->flags;
            continue;
        } /* inserted hard word wrap */
        if(character == EDITOR_TOKEN_SET_FLAGS || character == EDITOR_TOKEN_CLEAR_FLAGS) {
            if(reader->offset + 2 >= view->length ||
               TextSourceByte(view, reader->offset + 2) != character)
                return -1;
            control_flags = TextSourceByte(view, reader->offset + 1);
            if(control_flags & ~EDITOR_STYLE_MASK) return -1;
            if(character == EDITOR_TOKEN_SET_FLAGS)
                reader->flags |= control_flags;
            else
                reader->flags &= ~control_flags;
            reader->offset += 3;
            if(control_flags & 1) {
                atom->control_offset = reader->offset;
                atom->previous_flags = reader->flags;
            }
            continue;
        }
        atom->text_offset = reader->offset;
        if(character == EDITOR_TOKEN_QUOTE) {
            if(reader->offset + 2 >= view->length ||
               TextSourceByte(view, reader->offset + 2) != character)
                return -1;
            character = TextSourceByte(view, reader->offset + 1);
            reader->offset += 3;
        } else {
            if(character == EDITOR_TOKEN_GAP || character == 0xa8 || character == 0x9d) return -1;
            ++reader->offset;
            if(character == 0x81) character = ' ';
        }
        if(((character < 32 && character != '\r' && character != '\n' && character != '\t')) ||
           character == 127)
            return -1;
        if(reader->flags & 1) {
            atom->control_offset = reader->offset;
            atom->previous_flags = reader->flags;
            continue;
        }
        atom->character = character;
        atom->end_offset = reader->offset;
        atom->flags = reader->flags;
        ++g_perf.decoded;
        return 1;
    }
    atom->text_offset = atom->end_offset = reader->offset;
    atom->character = 0;
    atom->flags = reader->flags;
    return 0;
}

/* Reverse source traversal ignores only the verified three-byte token subset. */
int TextSourcePrevious(const TextView* view, uint32_t* position, uint8_t* character) {
    uint8_t byte;
    while(*position) {
        byte = TextSourceByte(view, *position - 1);
        if(byte == 0xbf) {
            uint32_t record_length;
            if(*position < 4) return -1;
            record_length = TextSourceByte(view, *position - 2);
            if(record_length < 4 || record_length > *position ||
               TextSourceByte(view, *position - record_length) != byte ||
               TextSourceByte(view, *position - record_length + 1) != record_length)
                return -1;
            *position -= record_length;
            continue;
        }
        if(byte == EDITOR_TOKEN_WRAP) {
            --*position;
            continue;
        }
        if(byte == EDITOR_TOKEN_SET_FLAGS || byte == EDITOR_TOKEN_CLEAR_FLAGS) {
            if(*position < 3 || TextSourceByte(view, *position - 3) != byte ||
               (TextSourceByte(view, *position - 2) & ~EDITOR_STYLE_MASK))
                return -1;
            *position -= 3;
            continue;
        }
        if(byte == EDITOR_TOKEN_QUOTE) {
            if(*position < 3 || TextSourceByte(view, *position - 3) != byte) return -1;
            *character = TextSourceByte(view, *position - 2);
            *position -= 3;
            return 1;
        }
        if(byte == EDITOR_TOKEN_GAP || byte == 0xa8 || byte == 0x9d) return -1;
        --*position;
        *character = byte == 0x81 ? ' ' : byte;
        return 1;
    }
    return 0;
}

uint32_t TextSourceLineStart(const TextView* view, uint32_t position) {
    uint32_t before, begin, gap;
    uint8_t character;
    int result;
    while(position) {
        gap = TextSourceGapOffset(view);
        begin = position > gap ? gap : 0;
        if(g_editor.preview.active) {
            if(position > g_editor.preview.position + g_editor.preview.length &&
               begin < g_editor.preview.position + g_editor.preview.length)
                begin = g_editor.preview.position + g_editor.preview.length;
            else if(position > g_editor.preview.position &&
                    position <= g_editor.preview.position + g_editor.preview.length)
                begin = g_editor.preview.position;
        }
        {
            const uint8_t* cursor = TextSourcePointer(view, position - 1) + 1;
            const uint8_t* first = cursor - (position - begin);
            while(cursor > first) {
                character = cursor[-1];
                if(character >= 0x80) break;
                --cursor;
                --position;
                if(character == '\r' || character == '\n') return position + 1;
                if((character < 32 && character != '\t') || character == 127) return 0;
            }
        }
        if(position == begin) continue;
        before = position;
        result = TextSourcePrevious(view, &position, &character);
        if(result <= 0) return 0;
        if(character == '\r' || character == '\n') return before;
    }
    return 0;
}

/* Lightweight source traversal: no Atom construction, lookahead or per-glyph
 * diagnostic writes. The gap and verified native controls remain explicit. */
inline __attribute__((always_inline)) int
TextSourceReadCharacter(const TextView* view, uint32_t* position, uint8_t* flags) {
    while(*position < view->length) {
        uint32_t offset = *position;
        uint8_t character = TextSourceByte(view, offset++), control_flags;
        if(character == 0xbf) {
            uint32_t length;
            if(offset + 2 >= view->length) return -1;
            length = TextSourceByte(view, offset);
            if(length < 4 || *position + length > view->length ||
               TextSourceByte(view, *position + length - 2) != length ||
               TextSourceByte(view, *position + length - 1) != character)
                return -1;
            *position += length;
            continue;
        }
        if(character == EDITOR_TOKEN_WRAP) {
            *position = offset;
            continue;
        }
        if(character == EDITOR_TOKEN_SET_FLAGS || character == EDITOR_TOKEN_CLEAR_FLAGS) {
            if(offset + 1 >= view->length || TextSourceByte(view, offset + 1) != character)
                return -1;
            control_flags = TextSourceByte(view, offset);
            if(control_flags & ~EDITOR_STYLE_MASK) return -1;
            if(character == EDITOR_TOKEN_SET_FLAGS)
                *flags |= control_flags;
            else
                *flags &= ~control_flags;
            *position = offset + 2;
            continue;
        }
        if(character == EDITOR_TOKEN_QUOTE) {
            if(offset + 1 >= view->length || TextSourceByte(view, offset + 1) != character)
                return -1;
            character = TextSourceByte(view, offset);
            offset += 2;
        } else if(character == EDITOR_TOKEN_GAP || character == 0xa8 || character == 0x9d)
            return -1;
        *position = offset;
        if(character == 0x81) character = ' ';
        if(((character < 32 && character != '\r' && character != '\n' && character != '\t')) ||
           character == 127)
            return -1;
        if(!(*flags & 1)) return character + 1;
    }
    return 0;
}

uint32_t TextSourceCharacterIndex(const TextView* view, uint32_t position) {
    uint32_t offset = 0, character_count = 0;
    uint8_t flags = 0;
    if(position > view->length) position = view->length;
    while(offset < position) {
        uint32_t limit = TextSourceSpanEnd(view, offset, position);
        const uint8_t* bytes = TextSourcePointer(view, offset);
        {
            const uint8_t* stop = TextSourceAsciiSpan(bytes, bytes + limit - offset, 0);
            uint32_t take = stop - bytes;
            offset += take;
            if(!(flags & 1)) character_count += take;
        }
        if(offset == position) break;
        if(offset == limit) continue;
        if(TextSourceReadCharacter(view, &offset, &flags) <= 0) break;
        if(offset <= position) ++character_count;
    }
    return character_count;
}

uint32_t TextSourcePosition(const TextView* view, uint32_t character_count) {
    uint32_t offset = 0;
    uint8_t flags = 0;
    while(character_count && offset < view->length) {
        uint32_t limit = TextSourceSpanEnd(view, offset, view->length);
        const uint8_t* bytes = TextSourcePointer(view, offset);
        {
            uint32_t take = limit - offset;
            if(!(flags & 1) && take > character_count) take = character_count;
            const uint8_t* stop = TextSourceAsciiSpan(bytes, bytes + take, 0);
            take = stop - bytes;
            offset += take;
            if(!(flags & 1)) character_count -= take;
        }
        if(!character_count) break;
        if(offset == limit) continue;
        if(TextSourceReadCharacter(view, &offset, &flags) <= 0) break;
        --character_count;
    }
    return offset;
}

uint8_t TextSourceFlagsAt(const TextView* view, uint32_t position) {
    uint32_t offset = 0;
    uint8_t flags = 0;
    while(offset < position && offset < view->length) {
        uint32_t limit = TextSourceSpanEnd(view, offset, position);
        const uint8_t* bytes = TextSourcePointer(view, offset);
        while(offset < limit && *bytes < 0x80) {
            ++bytes;
            ++offset;
        }
        if(offset >= position) break;
        if(offset == limit) continue;
        /* Only controls affect flags; glyph traversal is not needed here. */
        {
            uint8_t character = TextSourceByte(view, offset);
            if(character == 0xbf) {
                uint32_t record_length = TextSourceByte(view, offset + 1);
                if(record_length < 4 || record_length > view->length - offset) break;
                offset += record_length;
            } else if(character == EDITOR_TOKEN_SET_FLAGS ||
                      character == EDITOR_TOKEN_CLEAR_FLAGS) {
                if(offset + 2 >= view->length || TextSourceByte(view, offset + 2) != character)
                    break;
                if(character == EDITOR_TOKEN_SET_FLAGS)
                    flags |= TextSourceByte(view, offset + 1);
                else
                    flags &= ~TextSourceByte(view, offset + 1);
                offset += 3;
            } else
                offset += character == EDITOR_TOKEN_QUOTE ? 3 : 1;
        }
    }
    return flags;
}

int TextSourceSeek(uint32_t position, int draw_selection) {
    TextScan_t scan;
    if(TextScanInit(g_editor.native, &scan, TEXT_POSITION_START)) return TEXT_ERROR_FILE;
    scan.offset = TextSourcePhysicalOffset(position);
    TextSourceInvalidate();
    {
        int status = TextEditorSetScanPosition(&scan, draw_selection);
        TextSourceInvalidate();
        return status;
    }
}

int TextSourceAtEnd(const TextView* view, uint32_t position) {
    TextReader reader = {position, g_editor.native->caret_scan_flags};
    TextAtom atom;
    return TextSourceNext(view, &reader, &atom) == 0;
}

/* Clipboard token boundaries need not be word aligned on the 68000. */
void TextCopyBytes(void* destination, const void* source, uint32_t byte_count) {
    volatile uint8_t* destination_bytes = destination;
    const uint8_t* source_bytes = source;
    while(byte_count--)
        *destination_bytes++ = *source_bytes++;
}

void TextMoveBytes(uint8_t* destination, const uint8_t* source, uint32_t byte_count) {
    if(destination > source) {
        volatile uint8_t* destination_end = destination + byte_count;
        source += byte_count;
        while(byte_count--)
            *--destination_end = *--source;
    } else
        TextCopyBytes(destination, source, byte_count);
}
