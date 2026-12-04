#include "Markdown.h"
#include "TextSource.h"
#include "Clipboard.h"
#include "NativeEditor.h"

/* Streaming Markdown lexer and derived font-control normalization. */
typedef struct {
    uint32_t caret, anchor, viewport, io, source_caret, source_anchor, source_viewport;
    uint16_t selected;
    uint8_t saved, viewport_dirty;
} MarkdownMarks;

/* Ordinary word/space spans cannot change Markdown state. Keep them out of
 * the per-glyph Atom/normalization pipeline when their native face is right. */
static inline __attribute__((always_inline)) int IsPlainMarkdownCharacter(uint8_t character) {
    return character == ' ' || (uint8_t)(character - 'a') <= 25 ||
           (uint8_t)(character - 'A') <= 25 || (uint8_t)(character - '0') <= 9;
}

/* A line summary needs only counters, even for arbitrarily long paragraphs. */
MarkdownLine MarkdownDescribeLine(const TextView* view, uint32_t position, uint32_t fence) {
    TextReader reader = {position, 0};
    TextAtom atom;
    MarkdownLine line = {.fence_ticks = fence};
    uint32_t indent_length = 0, marker_count = 0, digit_count = 0;
    uint8_t character = 0, separator = 0;
    int result, only_whitespace = 1, has_backtick = 0;
    while((result = TextSourceNext(view, &reader, &atom)) > 0 &&
          (atom.character == ' ' || atom.character == '\t'))
        ++indent_length;
    if(result <= 0 || atom.character == '\r' || atom.character == '\n') {
        line.code = fence != 0;
        line.incomplete = 1;
        return line;
    }
    character = atom.character;
    if(character == '`' && indent_length <= 3) {
        do {
            ++marker_count;
            result = TextSourceNext(view, &reader, &atom);
        } while(result > 0 && atom.character == '`');
        while(result > 0 && atom.character != '\r' && atom.character != '\n') {
            if(atom.character != ' ' && atom.character != '\t') only_whitespace = 0;
            if(atom.character == '`') has_backtick = 1;
            result = TextSourceNext(view, &reader, &atom);
        }
        if(fence) {
            line.code = 1;
            if(marker_count >= fence && only_whitespace) line.fence_ticks = 0;
            return line;
        }
        if(marker_count >= 3 && !has_backtick) {
            line.code = 1;
            line.fence_ticks = marker_count;
            return line;
        }
    }
    if(fence) {
        line.code = 1;
        return line;
    }
    reader.offset = position;
    reader.flags = 0;
    do {
        result = TextSourceNext(view, &reader, &atom);
    } while(result > 0 && (atom.character == ' ' || atom.character == '\t'));
    if(result <= 0) return line;
    character = atom.character;
    if(character == '#') {
        do {
            ++marker_count;
            result = TextSourceNext(view, &reader, &atom);
        } while(result > 0 && atom.character == '#' && marker_count < 7);
        if(marker_count <= 6 && result <= 0) line.incomplete = 1;
        if(marker_count <= 6 && result > 0 && atom.character == ' ') {
            result = TextSourceNext(view, &reader, &atom);
            line.incomplete = result <= 0 || atom.character == '\r' || atom.character == '\n';
            if(!line.incomplete) line.base_flags = EDITOR_STYLE_BOLD;
        }
    } else if(character == '>') {
        result = TextSourceNext(view, &reader, &atom);
        if(result <= 0) line.incomplete = 1;
        if(result > 0 && atom.character == ' ') {
            line.base_flags = EDITOR_STYLE_ITALIC;
            line.quote = 1;
            line.prefix_length = indent_length + 2;
        }
    } else if(character == '-' || character == '+' || character == '*') {
        result = TextSourceNext(view, &reader, &atom);
        if(result <= 0) line.incomplete = 1;
        if(result > 0 && atom.character == ' ') {
            line.list_type = MARKDOWN_LIST_BULLET;
            line.prefix_length = indent_length + 2;
        }
    } else if(character >= '0' && character <= '9') {
        do {
            ++digit_count;
            result = TextSourceNext(view, &reader, &atom);
        } while(result > 0 && atom.character >= '0' && atom.character <= '9' && digit_count < 7);
        separator = atom.character;
        if(digit_count <= 6 && result > 0 && (separator == '.' || separator == ')') &&
           TextSourceNext(view, &reader, &atom) > 0 && atom.character == ' ') {
            line.list_type = MARKDOWN_LIST_NUMBERED;
            line.prefix_length = indent_length + digit_count + 2;
        }
    }
    return line;
}

int MarkdownGetContext(const TextView* view, uint32_t end, uint32_t* fence, uint8_t* flags) {
    uint32_t offset = 0, start = 0, indent_length = 0, fence_length = 0, pending = 0;
    uint8_t native = 0;
    int character, prefix = 1;

    /* With no backtick in the prefix, fenced-code state is necessarily zero.
     * Scan ASCII spans without even interpreting paragraph boundaries. Native
     * controls still use the checked decoder; a backtick selects the full pass. */
    {
        uint32_t prefix_offset = 0;
        uint8_t prefix_flags = 0;
        int slow = 0;
        while(prefix_offset < end) {
            uint32_t limit = TextSourceSpanEnd(view, prefix_offset, end);
            const uint8_t* text = TextSourcePointer(view, prefix_offset);
            {
                const uint8_t* after = TextSourceAsciiSpan(text, text + limit - prefix_offset, 1);
                prefix_offset += after - text;
            }
            if(slow || prefix_offset >= end) break;
            if(prefix_offset == limit) continue;
            if(TextSourceByte(view, prefix_offset) == '`') {
                slow = 1;
                break;
            }
            character = TextSourceReadCharacter(view, &prefix_offset, &prefix_flags);
            if(character < 0 || character == '`' + 1) {
                slow = 1;
                break;
            }
            if(!character) break;
        }
        if(!slow) {
            *fence = 0;
            *flags = prefix_flags;

            return 0;
        }
    }

    while(offset < end) {
        /* Scan ordinary line bodies directly within one contiguous side of the gap.
         * Controls and line boundaries go through the checked slow path. */
        if(!prefix && !(native & 1)) {
            uint32_t limit = TextSourceSpanEnd(view, offset, end);
            const uint8_t* body_bytes = TextSourcePointer(view, offset);
            while(offset < limit) {
                uint8_t next_character = *body_bytes;
                if(next_character >= 0x80 || next_character == '\r' || next_character == '\n' ||
                   (next_character < 32 && next_character != '\t'))
                    break;
                ++body_bytes;
                ++offset;
            }
            if(offset >= end) break;
        }
        character = TextSourceByte(view, offset);
        if(character < 0x80) {
            ++offset;
            if(((character < 32 && character != '\r' && character != '\n' && character != '\t')) ||
               character == 127)
                break;
            if(native & 1) continue;
        } else {
            character = TextSourceReadCharacter(view, &offset, &native);
            if(character <= 0) break;
            --character;
        }
        if(character == '\r' || character == '\n') {
            fence_length = pending;
            start = offset;
            prefix = 1;
            indent_length = 0;
        } else if(prefix) {
            if(character == ' ' || character == '\t') {
                if(++indent_length > 3) prefix = 0;
            } else {
                prefix = 0;
                if(character == '`') {
                    MarkdownLine line = MarkdownDescribeLine(view, start, fence_length);
                    pending = line.fence_ticks;
                }
            }
        }
    }
    *fence = fence_length;
    *flags = native;

    return 0;
}

static void AdjustBookmark(uint32_t* bookmark, uint32_t offset, uint32_t removed_length,
                           uint32_t added_length) {
    if(*bookmark >= offset + removed_length && (*bookmark > offset || removed_length))
        *bookmark = *bookmark - removed_length + added_length;
    else if(*bookmark > offset)
        *bookmark = offset;
}

void MarkdownFeedWord(uint8_t character) {
    if(TextIsWhitespace(character)) {
        g_editor.markdown.word_tail = 0;
        g_editor.markdown.word_url = 0;
        return;
    }
    g_editor.markdown.word_tail = (g_editor.markdown.word_tail << 8) | character;
    if(character == '@' || (g_editor.markdown.word_tail & 0xffffff) == 0x3a2f2f ||
       g_editor.markdown.word_tail == 0x7777772e)
        g_editor.markdown.word_url = 1;
}

static uint32_t PlainMarkdownSpan(const TextView* view, uint32_t position) {
    if(g_editor.preview.active && position == g_editor.preview.position &&
       !g_editor.preview.replacement)
        return 0;
    uint32_t end = TextSourceSpanEnd(view, position, view->length);
    const uint8_t* cursor = TextSourcePointer(view, position);
    const uint8_t* begin = cursor;
    const uint8_t* stop = cursor + end - position;
    while(cursor < stop && IsPlainMarkdownCharacter(*cursor)) {
        if(*cursor == ' ') g_editor.markdown.word_url = 0;
        ++cursor;
    }
    {
        const uint8_t* last = cursor - begin > 4 ? cursor - 4 : begin;
        while(last < cursor) {
            g_editor.markdown.word_tail = (g_editor.markdown.word_tail << 8) | *last++;
        }
    }
    return cursor - begin;
}

/* File routines shift the actual bytes, including the untouched editor gap.
 * Only its two physical boundaries need translating for metadata before it. */
static void AdjustOriginalBookmarks(uint32_t offset, uint32_t removed_length, uint32_t added_length,
                                    int before_insertion) {
    if(!g_editor.preview.replacement) return;
    AdjustBookmark(&g_editor.preview.original_caret, offset, removed_length, added_length);
    AdjustBookmark(&g_editor.preview.original_anchor, offset, removed_length, added_length);
    AdjustBookmark(&g_editor.preview.original_viewport, offset, removed_length, added_length);
    AdjustBookmark(&g_editor.preview.original_io, offset, removed_length, added_length);
    if(!removed_length && before_insertion) {
        if(g_editor.preview.original_caret == offset)
            g_editor.preview.original_caret += added_length;
        if(g_editor.preview.original_anchor == offset)
            g_editor.preview.original_anchor += added_length;
        if(g_editor.preview.original_viewport == offset)
            g_editor.preview.original_viewport += added_length;
        if(g_editor.preview.original_io == offset) g_editor.preview.original_io += added_length;
    }
}

static int DeleteDocumentControls(uint32_t position, uint32_t length) {
    uint32_t preview_position = position, removed = length;
    position = PreviewToSourceOffset(position);
    uint32_t remaining_length;
    int32_t result;
    TextSourceInvalidate();
    if(position < g_editor.native->gap_start && position + length > g_editor.native->gap_start) {
        remaining_length = position + length - g_editor.native->gap_start;
        if(FileSeek(g_editor.native->file_id, g_editor.native->gap_end, FILE_SEEK_START) < 0)
            return TEXT_ERROR_FILE;
        result = FileDeleteAtPosition(remaining_length);
        if(result != (int32_t)remaining_length) return TEXT_ERROR_FILE;
        length -= remaining_length;
    }
    if(length) {
        uint32_t raw = TextSourcePhysicalOffset(position);
        int before = raw < g_editor.native->gap_start;
        if(FileSeek(g_editor.native->file_id, raw, FILE_SEEK_START) < 0) return TEXT_ERROR_FILE;
        result = FileDeleteAtPosition(length);
        if(result != (int32_t)length) return TEXT_ERROR_FILE;
        if(before) {
            g_editor.native->gap_start -= length;
            g_editor.native->gap_end -= length;
        }
    }
    AdjustOriginalBookmarks(position, removed, 0, 0);
    if(g_editor.preview.active && preview_position + removed <= g_editor.preview.position)
        g_editor.preview.position -= removed;
    return 0;
}

static int DeleteControls(uint32_t position, uint32_t length) {
    int error;
    uint32_t chunk_length;
    while(length) {
        chunk_length = length;
        if(g_editor.preview.active && position < g_editor.preview.position &&
           chunk_length > g_editor.preview.position - position)
            chunk_length = g_editor.preview.position - position;
        if(g_editor.preview.clipboard && position >= g_editor.preview.position &&
           position < g_editor.preview.position + g_editor.preview.length) {
            if(chunk_length > g_editor.preview.position + g_editor.preview.length - position)
                chunk_length = g_editor.preview.position + g_editor.preview.length - position;
            if((error = ClipboardReplaceControls(position - g_editor.preview.position, chunk_length,
                                                 0, 0)))
                return error;
        } else if((error = DeleteDocumentControls(position, chunk_length)))
            return error;
        length -= chunk_length;
    }
    return 0;
}

int MarkdownInsertControls(uint32_t position, const uint8_t* bytes, uint32_t length) {
    if(g_editor.preview.clipboard && position >= g_editor.preview.position &&
       position < g_editor.preview.position + g_editor.preview.length)
        return ClipboardReplaceControls(position - g_editor.preview.position, 0, bytes, length);
    uint32_t preview_position = position;
    position = PreviewToSourceOffset(position);
    /* Slow-path restyling can reuse the native gap even when its insertion point
     * is elsewhere. Move only owned gap bytes; retain every logical mark and IO
     * position. This avoids heap growth just to add derived controls. */
    if(g_editor.restyle_paste && !g_editor.preview.active && !g_editor.native->form_end &&
       g_editor.native->gap_end - g_editor.native->gap_start > length &&
       position != g_editor.native->gap_start) {
        TextView gap_view;
        uint32_t caret = TextSourceLogicalOffset(g_editor.native->caret_offset),
                 anchor = TextSourceLogicalOffset(g_editor.native->selection_anchor),
                 viewport = TextSourceLogicalOffset(g_editor.native->viewport_offset), index;
        int32_t file_position = FileTell(g_editor.native->file_id);
        uint32_t saved_file_position =
                     file_position < 0 ? 0 : TextSourceLogicalOffset(file_position),
                 gap_size = g_editor.native->gap_end - g_editor.native->gap_start;
        if(TextSourceOpen(&gap_view)) return TEXT_ERROR_FILE;
        if(position < g_editor.native->gap_start)
            TextMoveBytes((uint8_t*)gap_view.data + position + gap_size, gap_view.data + position,
                          g_editor.native->gap_start - position);
        else
            TextMoveBytes((uint8_t*)gap_view.data + g_editor.native->gap_start,
                          gap_view.data + g_editor.native->gap_end,
                          position - g_editor.native->gap_start);
        g_editor.native->gap_start = position;
        g_editor.native->gap_end = position + gap_size;
        for(index = position; index < position + gap_size; ++index)
            ((volatile uint8_t*)gap_view.data)[index] = EDITOR_TOKEN_GAP;
        g_editor.native->caret_offset = TextSourcePhysicalOffset(caret);
        g_editor.native->selection_anchor = TextSourcePhysicalOffset(anchor);
        g_editor.native->viewport_offset = TextSourcePhysicalOffset(viewport);
        FileSeek(g_editor.native->file_id, TextSourcePhysicalOffset(saved_file_position),
                 FILE_SEEK_START);
        TextSourceInvalidate();
    }
    uint32_t physical_offset = TextSourcePhysicalOffset(position);
    int before_gap = physical_offset < g_editor.native->gap_start;
    TextSourceInvalidate();
    /* Keep a native A7 sentinel. An empty nonzero-offset gap is not a valid
     * editable gap: native normalization can rediscover it at the wrong offset. */
    if(position == g_editor.native->gap_start &&
       g_editor.native->gap_start < g_editor.native->gap_end &&
       length + (g_editor.preview.active ? 1 : 0) <
           g_editor.native->gap_end - g_editor.native->gap_start &&
       !g_editor.native->form_end) {
        TextView view;
        uint32_t caret = TextSourceLogicalOffset(g_editor.native->caret_offset),
                 anchor = TextSourceLogicalOffset(g_editor.native->selection_anchor),
                 viewport = TextSourceLogicalOffset(g_editor.native->viewport_offset), index;
        if(TextSourceOpen(&view)) return TEXT_ERROR_FILE;
        for(index = 0; index < length; ++index)
            ((uint8_t*)view.data)[position + index] = bytes[index];
        g_editor.native->gap_start += length;
        TextSourceInvalidate();
        g_editor.native->caret_offset = TextSourcePhysicalOffset(caret);
        g_editor.native->selection_anchor = TextSourcePhysicalOffset(anchor);
        g_editor.native->viewport_offset = TextSourcePhysicalOffset(viewport);
        AdjustOriginalBookmarks(position, 0, length,
                                preview_position <= g_editor.preview.position &&
                                    g_editor.preview.length);
        if(g_editor.preview.active &&
           (preview_position < g_editor.preview.position ||
            (preview_position == g_editor.preview.position && g_editor.preview.length)))
            g_editor.preview.position += length;
        return 0;
    }
    /* Never enter the allocator's recovery/clipboard-discarding fallback just
     * to grow derived styling. In-gap and already-capacious edits need no heap. */
    if(FileGetUnusedCapacity(g_editor.native->file_id) < length &&
       FileGetFreeSpace() < WRITER_CREATE_HEADROOM)
        return TEXT_ERROR_NO_SPACE;
    if(FileSeek(g_editor.native->file_id, physical_offset, FILE_SEEK_START) < 0)
        return TEXT_ERROR_FILE;
    if(FileWriteBuffer(g_editor.native->file_id, bytes, length, FILE_WRITE_INSERT) !=
       (int32_t)length)
        return TEXT_ERROR_FILE;
    if(before_gap) {
        g_editor.native->gap_start += length;
        g_editor.native->gap_end += length;
    }
    AdjustOriginalBookmarks(position, 0, length,
                            preview_position <= g_editor.preview.position &&
                                g_editor.preview.length);
    if(g_editor.preview.active &&
       (preview_position < g_editor.preview.position ||
        (preview_position == g_editor.preview.position && g_editor.preview.length)))
        g_editor.preview.position += length;
    return 0;
}

static int OverwriteControls(uint32_t position, const uint8_t* bytes, uint32_t length) {
    TextView view;
    uint32_t index, physical_offset;
    if(TextSourceOpen(&view) || position > view.length || length > view.length - position)
        return TEXT_ERROR_FILE;
    for(index = 0; index < length; ++index) {
        if(g_editor.preview.clipboard && position + index >= g_editor.preview.position &&
           position + index < g_editor.preview.position + g_editor.preview.length)
            ((uint8_t*)g_editor.preview.data)[position + index - g_editor.preview.position] =
                bytes[index];
        else {
            physical_offset = PreviewToSourceOffset(position + index);
            ((uint8_t*)
                 view.data)[physical_offset >= view.gap_start ? physical_offset + view.gap_size
                                                              : physical_offset] = bytes[index];
        }
    }
    return 0;
}

static int NormalizeStyle(TextView* view, const TextAtom* atom, uint8_t desired,
                          MarkdownMarks* marks, uint32_t* delta_out) {
    uint8_t bytes[6] __attribute__((aligned(2)));
    uint8_t clear_flags = atom->previous_flags & ~desired;
    uint8_t set_flags = desired & ~atom->previous_flags;
    uint32_t control_length = 0, index,
             old_control_length = atom->text_offset - atom->control_offset,
             old_length = view->length;
    int error;
    if(clear_flags) {
        bytes[control_length++] = EDITOR_TOKEN_CLEAR_FLAGS;
        bytes[control_length++] = clear_flags;
        bytes[control_length++] = EDITOR_TOKEN_CLEAR_FLAGS;
    }
    if(set_flags) {
        bytes[control_length++] = EDITOR_TOKEN_SET_FLAGS;
        bytes[control_length++] = set_flags;
        bytes[control_length++] = EDITOR_TOKEN_SET_FLAGS;
    }
    *delta_out = 0;
    if(old_control_length == control_length) {
        for(index = 0; index < control_length &&
                       TextSourceByte(view, atom->control_offset + index) == bytes[index];
            ++index) {
        }
        if(index == control_length) return 0;
    }
    if(atom->control_offset <= marks->viewport) marks->viewport_dirty = 1;
    if(control_length > old_control_length && g_editor.native->max_length &&
       old_length - old_control_length + control_length > g_editor.native->max_length)
        return TEXT_ERROR_NO_SPACE;

    if(!marks->saved) {
        marks->source_caret = TextSourceCharacterIndex(view, marks->caret);
        marks->source_anchor = TextSourceCharacterIndex(view, marks->anchor);
        marks->source_viewport = TextSourceCharacterIndex(view, marks->viewport);
        marks->saved = 1;
    }
    /* TextScanDelete preserves region semantics, so removing a style control can
     * recreate it. Byte-level metadata surgery is required to change that style.
     * Source glyph values are unchanged; the slow paste path can relocate the
     * owned gap to reuse its storage for these controls. */
    /* Grow before changing existing controls, so an allocation failure leaves the
     * old group intact. Equal-size changes are pure overwrites, not file shifts. */
    if(control_length > old_control_length) {
        if((error = MarkdownInsertControls(atom->control_offset + old_control_length,
                                           bytes + old_control_length,
                                           control_length - old_control_length)))
            return error;
        if(old_control_length &&
           (error = OverwriteControls(atom->control_offset, bytes, old_control_length)))
            return error;
    } else {
        if(control_length &&
           (error = OverwriteControls(atom->control_offset, bytes, control_length)))
            return error;
        if(old_control_length > control_length &&
           (error = DeleteControls(atom->control_offset + control_length,
                                   old_control_length - control_length)))
            return error;
    }
    if((error = TextSourceOpen(view))) return error;
    if(view->length != old_length - old_control_length + control_length)
        return TEXT_ERROR_INVALID_TEXT;
    AdjustBookmark(&marks->caret, atom->control_offset, old_control_length, control_length);
    AdjustBookmark(&marks->anchor, atom->control_offset, old_control_length, control_length);
    AdjustBookmark(&marks->viewport, atom->control_offset, old_control_length, control_length);
    AdjustBookmark(&marks->io, atom->control_offset, old_control_length, control_length);
    g_editor.native->caret_offset = TextSourcePhysicalOffset(PreviewToSourceOffset(marks->caret));
    g_editor.native->selection_anchor =
        TextSourcePhysicalOffset(PreviewToSourceOffset(marks->anchor));
    g_editor.native->viewport_offset =
        TextSourcePhysicalOffset(PreviewToSourceOffset(marks->viewport));
    *delta_out = control_length - old_control_length;
    ++g_perf.rewrites;
    g_editor.markdown.changed = 1;
    return 0;
}

static void StoreCheckpoint(uint32_t source_index, uint32_t code_ticks, uint32_t fence_ticks,
                            uint32_t line_start, MarkdownLine line, uint8_t emphasis_flags,
                            uint8_t underscore_flags, uint8_t previous_character, uint8_t escaped,
                            uint8_t plain, uint8_t flags) {
    g_editor.markdown.checkpoint = (MarkdownCheckpoint){
        .source_index = source_index,
        .code_ticks = code_ticks,
        .fence_ticks = fence_ticks,
        .line_start = line_start,
        .lookahead_count = 0,
        .word_tail = g_editor.markdown.word_tail,
        .line = line,
        .emphasis_flags = emphasis_flags,
        .underscore_flags = underscore_flags,
        .previous_character = previous_character,
        .escaped = escaped,
        .plain = plain,
        .flags = flags,
        .valid = 1,
        .word_url = g_editor.markdown.word_url,
    };
}

int MarkdownSameLine(MarkdownLine left, MarkdownLine right) {
    return left.fence_ticks == right.fence_ticks && left.prefix_length == right.prefix_length &&
           left.base_flags == right.base_flags && left.list_type == right.list_type &&
           left.code == right.code && left.incomplete == right.incomplete &&
           left.quote == right.quote;
}

uint32_t MarkdownCheckpointPosition(const TextView* view, uint32_t position,
                                    uint32_t character_count) {
    uint8_t character;
    while(character_count--) {
        if(TextSourcePrevious(view, &position, &character) <= 0) return UINT32_MAX;
    }
    /* Include zero-width controls following the preceding source character. */
    while(position) {
        character = TextSourceByte(view, position - 1);
        if(character == EDITOR_TOKEN_WRAP) {
            --position;
            continue;
        }
        if((character == EDITOR_TOKEN_SET_FLAGS || character == EDITOR_TOKEN_CLEAR_FLAGS) &&
           position >= 3 && TextSourceByte(view, position - 3) == character) {
            position -= 3;
            continue;
        }
        break;
    }
    return position;
}

uint32_t MarkdownEditLineStart(const TextView* view, uint32_t position) {
    if(g_editor.markdown.file_id == g_editor.native->file_id) {
        if(g_editor.markdown.at_end && position >= g_editor.markdown.line_start &&
           position <= g_editor.markdown.caret)
            return g_editor.markdown.line_start;
        if(g_editor.markdown.end_checkpoint.valid &&
           position >= g_editor.markdown.end_checkpoint.line_start &&
           TextSourceAtEnd(view, TextSourceLogicalOffset(g_editor.native->caret_offset)))
            return g_editor.markdown.end_checkpoint.line_start;
    }
    return TextSourceLineStart(view, position);
}

int MarkdownFormatFrom(uint32_t start, int through_end) {
    g_edit_stage = 2;

    TextView view;
    TextReader reader;
    TextAtom atom, lookahead_atom;
    MarkdownMarks marks;
    MarkdownLine line;
    uint32_t fence = 0, line_start = start, index = 0, remaining_markers = 0, code_ticks = 0;
    uint32_t count, lookahead_result, size_delta, lookahead_count = 0, checkpoint_position;
    uint8_t flags = 0, emphasis_flags = 0, underscore_flags = 0, previous_character = 0,
            desired_flags = 0, character, next_character, emphasis_mask, marker_flags = 0;
    int result, error, escaped = 0, at_document_end, plain = 1;
    if(g_editor.native->read_only) return TEXT_ERROR_READ_ONLY;
    if((error = TextSourceOpen(&view))) return error;
    marks.caret = TextSourceLogicalOffset(g_editor.native->caret_offset);
    marks.anchor =
        SourceToPreviewOffset(TextSourceLogicalOffset(g_editor.native->selection_anchor));
    marks.selected = g_editor.native->selection_state;
    marks.saved = 0;
    marks.viewport_dirty = 0;
    marks.viewport =
        SourceToPreviewOffset(TextSourceLogicalOffset(g_editor.native->viewport_offset));
    {
        int32_t position = FileTell(g_editor.native->file_id);
        marks.io = position < 0 ? 0 : SourceToPreviewOffset(TextSourceLogicalOffset(position));
    }
    if(g_editor.preview.active) {
        marks.caret = g_editor.preview.position + g_editor.preview.length;
        marks.saved = 2;
    }
    at_document_end = marks.caret == view.length;
    /* The public EOF reflow below uses translated raw marks directly. Avoid
     * three prefix walks to collect source ordinals that it will never need. */
    if(at_document_end && !marks.selected) marks.saved = 2;
    if(g_editor.markdown.file_id == g_editor.native->file_id && g_editor.markdown.at_end &&
       start == g_editor.markdown.line_start)
        fence = g_editor.markdown.fence_ticks;
    else
        MarkdownGetContext(&view, start, &fence, &flags);
    reader.offset = start;
    reader.flags = flags;
    line = MarkdownDescribeLine(&view, start, fence);
    if(g_editor.preview.active && g_editor.markdown.file_id == g_editor.native->file_id &&
       g_editor.markdown.checkpoint.valid && g_editor.markdown.checkpoint.line_start == start &&
       MarkdownSameLine(line, g_editor.markdown.checkpoint.line) &&
       (g_editor.preview.replacement
            ? g_editor.preview.checkpoint_valid
            : TextSourceAtEnd(&view, g_editor.preview.position + g_editor.preview.length)) &&
       (checkpoint_position =
            g_editor.preview.replacement
                ? g_editor.preview.checkpoint_position
                : MarkdownCheckpointPosition(&view, g_editor.preview.position,
                                             g_editor.markdown.checkpoint.lookahead_count)) !=
           UINT32_MAX) {
        reader.offset = checkpoint_position;
        reader.flags = g_editor.markdown.checkpoint.flags;
        index = g_editor.markdown.checkpoint.source_index;
        code_ticks = g_editor.markdown.checkpoint.code_ticks;
        emphasis_flags = g_editor.markdown.checkpoint.emphasis_flags;
        underscore_flags = g_editor.markdown.checkpoint.underscore_flags;
        previous_character = g_editor.markdown.checkpoint.previous_character;
        escaped = g_editor.markdown.checkpoint.escaped;
        plain = g_editor.markdown.checkpoint.plain;
        g_editor.markdown.word_tail = g_editor.markdown.checkpoint.word_tail;
        g_editor.markdown.word_url = g_editor.markdown.checkpoint.word_url;
    } else {
        g_editor.markdown.word_tail = 0;
        g_editor.markdown.word_url = 0;
        StoreCheckpoint(index, code_ticks, fence, line_start, line, emphasis_flags,
                        underscore_flags, previous_character, escaped, plain, reader.flags);
    }
    g_editor.markdown.changed = 0;
    g_edit_stage = 3;
    for(;;) {
        result = TextSourceNext(&view, &reader, &atom);
        if(result < 0) {
            return TEXT_ERROR_INVALID_TEXT;
        }
        character = atom.character;
        if(!result) {
            desired_flags =
                line.code || code_ticks ? 0 : emphasis_flags | underscore_flags | line.base_flags;
            atom.control_offset = atom.text_offset = TextSourceLength(&view);
            atom.previous_flags = reader.flags;
            if((error = NormalizeStyle(&view, &atom, desired_flags, &marks, &size_delta)))
                return error;
            if(at_document_end) marks.caret = view.length;
            g_editor.markdown.checkpoint.lookahead_count = lookahead_count;
            g_editor.markdown.end_checkpoint = (MarkdownCheckpoint){
                .source_index = index,
                .code_ticks = code_ticks,
                .fence_ticks = fence,
                .line_start = line_start,
                .lookahead_count = 0,
                .word_tail = g_editor.markdown.word_tail,
                .line = line,
                .emphasis_flags = emphasis_flags,
                .underscore_flags = underscore_flags,
                .previous_character = previous_character,
                .escaped = escaped,
                .plain = plain,
                .flags = desired_flags,
                .valid = 1,
                .word_url = g_editor.markdown.word_url,
            };
            g_editor.markdown.plain = plain;
            g_editor.markdown.flags = desired_flags;
            g_editor.markdown.prefix_pending = line.incomplete;
            g_editor.markdown.line_start = line_start;
            g_editor.markdown.fence_ticks = fence;
            g_editor.markdown.literal = line.code || code_ticks;
            break;
        }
        desired_flags =
            line.code || code_ticks ? 0 : emphasis_flags | underscore_flags | line.base_flags;
        if(!escaped && !remaining_markers && !(line.quote && index < line.prefix_length) &&
           IsPlainMarkdownCharacter(character) && atom.control_offset == atom.text_offset &&
           atom.flags == desired_flags) {
            if(g_editor.preview.active && atom.text_offset == g_editor.preview.position)
                g_editor.preview.flags = desired_flags;
            if(g_editor.preview.clipboard && !g_editor.preview.first_style_seen &&
               atom.text_offset >= g_editor.preview.position &&
               atom.text_offset < g_editor.preview.position + g_editor.preview.length) {
                g_editor.preview.flags = desired_flags;
                g_editor.preview.first_style_seen = 1;
            }
            if(g_editor.preview.replacement && !g_editor.preview.after_style_seen &&
               atom.text_offset >= g_editor.preview.position + g_editor.preview.length) {
                g_editor.preview.after_flags = desired_flags;
                g_editor.preview.after_style_seen = 1;
            }
            MarkdownFeedWord(character);
            uint32_t take = PlainMarkdownSpan(&view, reader.offset);
            reader.offset += take;
            index += take + 1;
            g_perf.parsed += take + 1;
            g_perf.decoded += take;
            previous_character = take ? TextSourceByte(&view, reader.offset - 1) : character;
            StoreCheckpoint(index, code_ticks, fence, line_start, line, emphasis_flags,
                            underscore_flags, previous_character, escaped, plain, reader.flags);
            lookahead_count = 0;
            continue;
        }
        MarkdownFeedWord(character);
        if(character == '*' || character == '_' || character == '`' || character == '\\' ||
           character == '#' || character == '>' || character == '-' || character == '+')
            plain = 0;
        desired_flags =
            line.code || code_ticks ? 0 : emphasis_flags | underscore_flags | line.base_flags;
        if(character == '\r' || character == '\n')
            desired_flags = 0;
        else if(line.code)
            desired_flags = 0;
        else if(remaining_markers) {
            desired_flags = marker_flags;
            --remaining_markers;
        } else if(character == '`' && !escaped) {
            TextReader lookahead = reader;
            count = 1;
            while(TextSourceNext(&view, &lookahead, &lookahead_atom) > 0 &&
                  lookahead_atom.character == '`')
                ++count;
            if(!code_ticks)
                code_ticks = count;
            else if(code_ticks == count)
                code_ticks = 0;
            remaining_markers = count - 1;
            desired_flags = marker_flags = 0;
        } else if(code_ticks)
            desired_flags = 0;
        else if(line.quote && index < line.prefix_length)
            desired_flags = 0;
        else if(line.list_type == MARKDOWN_LIST_BULLET && character == '*' &&
                index == line.prefix_length - 2)
            desired_flags = 0;
        else if((character == '*' || character == '_') && !escaped) {
            TextReader lookahead = reader;
            count = 1;
            next_character = 0;
            while((lookahead_result = TextSourceNext(&view, &lookahead, &lookahead_atom)) > 0 &&
                  lookahead_atom.character == character)
                ++count;
            if(lookahead_result) next_character = lookahead_atom.character;
            if(count <= 3) {
                emphasis_mask = count == 1   ? EDITOR_STYLE_ITALIC
                                : count == 2 ? EDITOR_STYLE_BOLD
                                             : EDITOR_STYLE_MASK;
                if(character == '*') {
                    emphasis_flags ^= emphasis_mask;
                    desired_flags = 0;
                } else {
                    int left = !TextIsWhitespace(next_character) &&
                               (!TextIsPunctuation(next_character) ||
                                TextIsWhitespace(previous_character) ||
                                TextIsPunctuation(previous_character));
                    int right =
                        !TextIsWhitespace(previous_character) &&
                        (!TextIsPunctuation(previous_character) ||
                         TextIsWhitespace(next_character) || TextIsPunctuation(next_character));
                    int open = (left && (!right || TextIsPunctuation(previous_character))) ||
                               (!next_character && (TextIsWhitespace(previous_character) ||
                                                    TextIsPunctuation(previous_character)));
                    int close = right && (!left || TextIsPunctuation(next_character));
                    if(((underscore_flags & emphasis_mask) == emphasis_mask && close) || open) {
                        underscore_flags ^= emphasis_mask;
                        desired_flags = 0;
                    }
                }
            }
            remaining_markers = count - 1;
            marker_flags = desired_flags;
        }
        if(g_editor.preview.active && atom.text_offset == g_editor.preview.position)
            g_editor.preview.flags = desired_flags;
        if(g_editor.preview.clipboard && !g_editor.preview.first_style_seen &&
           atom.text_offset >= g_editor.preview.position &&
           atom.text_offset < g_editor.preview.position + g_editor.preview.length) {
            g_editor.preview.flags = desired_flags;
            g_editor.preview.first_style_seen = 1;
        }
        if(g_editor.preview.replacement && !g_editor.preview.after_style_seen &&
           atom.text_offset >= g_editor.preview.position + g_editor.preview.length) {
            g_editor.preview.after_flags = desired_flags;
            g_editor.preview.after_style_seen = 1;
        }
        if((error = NormalizeStyle(&view, &atom, desired_flags, &marks, &size_delta))) return error;
        reader.offset += size_delta;
        reader.flags = desired_flags;
        ++g_perf.parsed;
        ++index;
        ++lookahead_count;
        escaped = character == '\\' && !escaped;
        previous_character = character;
        if(character == '\r' || character == '\n') {
            if(!through_end) {
                g_editor.markdown.checkpoint.valid = g_editor.markdown.end_checkpoint.valid = 0;
                break;
            }
            fence = line.fence_ticks;
            line_start = reader.offset;
            line = MarkdownDescribeLine(&view, reader.offset, fence);
            index = remaining_markers = code_ticks = emphasis_flags = underscore_flags = 0;
            previous_character = 0;
            escaped = 0;
            plain = 1;
            StoreCheckpoint(index, code_ticks, fence, line_start, line, emphasis_flags,
                            underscore_flags, previous_character, escaped, plain, reader.flags);
            lookahead_count = 0;
        } else if(!remaining_markers && IsPlainMarkdownCharacter(character)) {
            StoreCheckpoint(index, code_ticks, fence, line_start, line, emphasis_flags,
                            underscore_flags, previous_character, escaped, plain, reader.flags);
            lookahead_count = 0;
        }
    }
    if(g_editor.preview.active) {
        g_edit_stage = 4;
        /* The real character edit below supplies the native incremental reflow.
         * Keep this phase to zero-width controls and translate every raw mark. */
        FileSeek(g_editor.native->file_id,
                 TextSourcePhysicalOffset(PreviewToSourceOffset(marks.io)), FILE_SEEK_START);
        g_editor.native->caret_offset =
            TextSourcePhysicalOffset(g_editor.preview.replacement ? g_editor.preview.original_caret
                                                                  : g_editor.preview.position);
        if(!g_editor.preview.replacement)
            g_editor.native->caret_scan_flags = g_editor.preview.flags;
        g_editor.native->selection_anchor = TextSourcePhysicalOffset(
            g_editor.preview.replacement ? g_editor.preview.original_anchor
                                         : PreviewToSourceOffset(marks.anchor));
        g_editor.native->viewport_offset = TextSourcePhysicalOffset(
            g_editor.preview.replacement ? g_editor.preview.original_viewport
                                         : PreviewToSourceOffset(marks.viewport));
        if(marks.viewport_dirty && !g_editor.preview.replacement)
            g_editor.native->viewport_scan_flags = TextSourceFlagsAt(&view, marks.viewport);
        return 0;
    }
    if(g_editor.markdown.changed) {
        FileSeek(g_editor.native->file_id, TextSourcePhysicalOffset(marks.io), FILE_SEEK_START);
        g_editor.native->selection_state = 0;
        if(at_document_end && !marks.selected) {
            /* Reconcile the changed face widths once through the public font-reflow
             * API. NULL preserves the user's four faces, including app-owned choices.
             * EOF cannot become ambiguous when native word-wrap tokens change. */
            g_editor.native->caret_offset = TextSourcePhysicalOffset(view.length);
            g_editor.native->caret_scan_flags = TextSourceFlagsAt(&view, view.length);
            TextSourceInvalidate();
            error = TextEditorSetFonts(g_editor.native, NULL, NULL, NULL, NULL, true);
            TextSourceInvalidate();
            if(error) return error;
        } else {
            /* Refresh reopens the file; under pressure ROM FileOpen snapshots all
             * saved lengths. Font reflow reconciles our owned gap without that path. */
            if(g_editor.restyle_paste) {
                TextSourceInvalidate();
                error = TextEditorSetFonts(g_editor.native, NULL, NULL, NULL, NULL, true);
                TextSourceInvalidate();
                if(error) return error;
            } else if((error = NativeEditorRefresh(g_editor.native)))
                return error;
            if((error = TextSourceOpen(&view))) return error;
            /* Native reflow can add/remove 8F word-wrap markers. Source ordinals, not
             * raw byte deltas, keep the caret and selection on their original text. */
            marks.caret =
                at_document_end ? view.length : TextSourcePosition(&view, marks.source_caret);
            marks.anchor = TextSourcePosition(&view, marks.source_anchor);
            marks.viewport = TextSourcePosition(&view, marks.source_viewport);
            g_editor.native->viewport_offset = TextSourcePhysicalOffset(marks.viewport);
            g_editor.native->viewport_scan_flags = TextSourceFlagsAt(&view, marks.viewport);
            if((error = TextSourceSeek(marks.caret, 1))) return error;
            if(marks.selected) {
                if((error = TextSourceOpen(&view))) return error;
                g_editor.native->selection_anchor = TextSourcePhysicalOffset(marks.anchor);
                g_editor.native->selection_flags = TextSourceFlagsAt(&view, marks.anchor);
                g_editor.native->selection_state = marks.selected;
                if((error = TextSourceSeek(marks.caret, 1))) return error;
            }
        }
    }
    if((error = TextSourceOpen(&view))) return error;
    g_editor.markdown.file_id = g_editor.native->file_id;
    g_editor.markdown.caret = TextSourceLogicalOffset(g_editor.native->caret_offset);
    {
        TextReader end_reader = {g_editor.markdown.caret, g_editor.native->caret_scan_flags};
        TextAtom last;
        g_editor.markdown.at_end = TextSourceNext(&view, &end_reader, &last) == 0;
    }
    if(g_editor.markdown.at_end)
        g_editor.markdown.line_start = TextSourceLineStart(&view, g_editor.markdown.caret);
    {
        uint32_t position = g_editor.markdown.caret;
        g_editor.markdown.last_character = 0;
        TextSourcePrevious(&view, &position, &g_editor.markdown.last_character);
    }
    return 0;
}
