#include "EditorFeatures.h"
#include "History.h"
#include "EditorInternal.h"
#include "TextSource.h"
#include "Markdown.h"
#include "Editing.h"
#include "Clipboard.h"
#include "NativeEditor.h"
#include <string.h>

EditorContext g_editor;
EditorPerformance g_perf;
volatile uint16_t g_edit_stage;
volatile uint32_t g_prescroll_count, g_paste_fallback;

/* A rejected edit must not retain formatting derived from its absent glyph.
 * This exceptional path may use the public full refresh/seek pair. */
#if !WRITER_AS3000
static void RepairFormattingAfterFailure(void) {
    TextView view;
    uint32_t ordinal;
    TextSourceInvalidate();
    if(TextSourceOpen(&view)) return;
    if(TextSourceLogicalOffset(g_editor.native->caret_offset) > view.length)
        g_editor.native->caret_offset = TextSourcePhysicalOffset(view.length);
    ordinal =
        TextSourceCharacterIndex(&view, TextSourceLogicalOffset(g_editor.native->caret_offset));
    g_editor.markdown.file_id = 0;
    if(MarkdownFormatFrom(0, 1)) return;
    if(NativeEditorRefresh(g_editor.native) || TextSourceOpen(&view)) return;
    (void)TextSourceSeek(TextSourcePosition(&view, ordinal), 1);
}

static int PrepareCharacterFormatting(uint32_t character, uint32_t line_start, int propagate) {
    TextView view;
    int error;
    if((error = TextSourceOpen(&view))) return error;
    if(g_editor.native->max_length && view.length >= g_editor.native->max_length)
        return TEXT_ERROR_NO_SPACE;
    g_editor.preview.position = TextSourceLogicalOffset(g_editor.native->caret_offset);
    g_editor.preview.character = character;
    g_editor.preview.data = &g_editor.preview.character;
    g_editor.preview.length = 1;
    g_editor.preview.removed_length = 0;
    g_editor.preview.replacement = 0;
    g_editor.preview.clipboard = 0;
    g_editor.preview.flags = g_editor.native->caret_scan_flags & EDITOR_STYLE_MASK;
    g_editor.preview.active = 1;
    TextSourceInvalidate();
    error = MarkdownFormatFrom(line_start, propagate);
    g_editor.preview.active = 0;
    TextSourceInvalidate();
    if(error) {
        g_editor.native->caret_offset = TextSourcePhysicalOffset(g_editor.preview.position);
        RepairFormattingAfterFailure();
    }
    return error;
}

static int FinishNativeEdit(uint32_t character) {
    TextView view;
    uint32_t position;
    if(TextSourceOpen(&view)) return TEXT_ERROR_FILE;
    g_editor.markdown.file_id = g_editor.native->file_id;
    g_editor.markdown.caret = TextSourceLogicalOffset(g_editor.native->caret_offset);
    g_editor.markdown.at_end = TextSourceAtEnd(&view, g_editor.markdown.caret);
    if(g_editor.markdown.at_end) {
        /* Trailing style controls have zero width. Keep the insertion point after
         * them without another layout pass; the next real edit moves the gap. */
        g_editor.native->caret_offset = TextSourcePhysicalOffset(view.length);
        g_editor.native->caret_scan_flags = g_editor.markdown.flags;
        g_editor.markdown.caret = view.length;
        if((character == 0 && g_editor.markdown.line_start != 0) || character == 13 ||
           character == 10)
            g_editor.markdown.line_start = TextSourceLineStart(&view, g_editor.markdown.caret);
        if(character == 0) {
            g_editor.markdown.checkpoint.line_start = g_editor.markdown.line_start;
            g_editor.markdown.end_checkpoint.line_start = g_editor.markdown.line_start;
        }
    } else {
        g_editor.markdown.checkpoint.valid = g_editor.markdown.end_checkpoint.valid = 0;
    }
    position = g_editor.markdown.caret;
    g_editor.markdown.last_character = 0;
    TextSourcePrevious(&view, &position, &g_editor.markdown.last_character);
    return 0;
}

/* Predict the source range consumed by native Delete/Backspace/Cut. */
static int PrepareRangeFormatting(uint32_t range_start, uint32_t range_end, uint32_t line_start,
                                  int include_clipboard) {
    TextView view;
    int error;
    uint8_t boundary_flags;
    uint16_t original_caret_flags = g_editor.native->caret_scan_flags,
             original_anchor_flags = g_editor.native->selection_flags;
    if((error = TextSourceOpen(&view))) return error;
    if(range_start > range_end || range_end > view.length) return TEXT_ERROR_INVALID_TEXT;
    g_editor.preview.original_caret = TextSourceLogicalOffset(g_editor.native->caret_offset);
    g_editor.preview.original_anchor = TextSourceLogicalOffset(g_editor.native->selection_anchor);
    boundary_flags =
        range_end == g_editor.preview.original_caret ? original_caret_flags & EDITOR_STYLE_MASK
        : g_editor.native->selection_state && range_end == g_editor.preview.original_anchor
            ? original_anchor_flags & EDITOR_STYLE_MASK
            : TextSourceFlagsAt(&view, range_end);
    g_editor.preview.original_viewport = TextSourceLogicalOffset(g_editor.native->viewport_offset);
    {
        int32_t file_position = FileTell(g_editor.native->file_id);
        g_editor.preview.original_io =
            file_position < 0 ? 0 : TextSourceLogicalOffset(file_position);
    }
    g_editor.preview.checkpoint_valid = 0;
    if(g_editor.markdown.file_id == g_editor.native->file_id &&
       g_editor.markdown.checkpoint.valid &&
       g_editor.markdown.checkpoint.line_start == line_start &&
       TextSourceAtEnd(&view, g_editor.preview.original_caret)) {
        g_editor.preview.checkpoint_position = MarkdownCheckpointPosition(
            &view, g_editor.preview.original_caret, g_editor.markdown.checkpoint.lookahead_count);
        g_editor.preview.checkpoint_valid = g_editor.preview.checkpoint_position != UINT32_MAX &&
                                            g_editor.preview.checkpoint_position <= range_start;
    }
    g_editor.preview.position = range_start;
    g_editor.preview.removed_length = range_end - range_start;
    g_editor.preview.length = 0;
    g_editor.preview.data = &g_editor.preview.character;
    g_editor.preview.replacement = 1;
    g_editor.preview.clipboard = 0;
    g_editor.preview.after_style_seen = 0;
    g_editor.preview.first_style_seen = 0;
    g_editor.preview.flags = original_caret_flags & EDITOR_STYLE_MASK;
    if(include_clipboard) {
        if(ClipboardPreviewActive()) {
            g_editor.preview.length = ClipboardGetLength(CLIPBOARD_TEXT_RAW) - 12;
            g_editor.preview.clipboard = 1;
            g_editor.preview.data = (uint8_t*)ClipboardGetData() + 6;
        } else if((error = ClipboardStagePreview())) {
            g_editor.preview.replacement = 0;
            return error;
        }
    }
    if(include_clipboard && g_editor.native->max_length &&
       view.length - (range_end - range_start) + g_editor.preview.length +
               (g_editor.preview.clipboard ? 18 : 0) >
           g_editor.native->max_length) {
        (void)ClipboardRestore();
        g_editor.preview.clipboard = g_editor.preview.replacement = 0;
        return TEXT_ERROR_NO_SPACE;
    }
    g_editor.preview.active = 1;
    TextSourceInvalidate();
    error = MarkdownFormatFrom(line_start, 1);
    if(!error) {
        uint8_t after_flags = g_editor.preview.after_style_seen ? g_editor.preview.after_flags
                                                                : g_editor.markdown.flags;
        if(g_editor.preview.clipboard) ((uint8_t*)ClipboardGetData())[4] = g_editor.preview.flags;
        /* Native range deletion preserves the old boundary's region flags; paste's
         * wrapper restores zero derived flags. Override only when final Markdown
         * requires a different state, before the real edit performs its layout. */
        if((g_editor.preview.clipboard && after_flags) ||
           (g_editor.preview.removed_length && boundary_flags != after_flags)) {
            uint8_t correction[6] __attribute__((aligned(2))) = {
                EDITOR_TOKEN_CLEAR_FLAGS, EDITOR_STYLE_MASK, EDITOR_TOKEN_CLEAR_FLAGS,
                EDITOR_TOKEN_SET_FLAGS,   after_flags,       EDITOR_TOKEN_SET_FLAGS};
            error = MarkdownInsertControls(g_editor.preview.position + g_editor.preview.length,
                                           correction, 6);
        }
    }
    g_editor.preview.active = 0;
    TextSourceInvalidate();
    g_editor.native->caret_offset = TextSourcePhysicalOffset(g_editor.preview.original_caret);
    g_editor.native->selection_anchor = TextSourcePhysicalOffset(g_editor.preview.original_anchor);
    g_editor.native->viewport_offset = TextSourcePhysicalOffset(g_editor.preview.original_viewport);
    g_editor.native->caret_scan_flags = original_caret_flags;
    g_editor.native->selection_flags = original_anchor_flags;
    if(!error && !TextSourceOpen(&view))
        g_editor.native->viewport_scan_flags =
            TextSourceFlagsAt(&view, g_editor.preview.original_viewport);
    FileSeek(g_editor.native->file_id, TextSourcePhysicalOffset(g_editor.preview.original_io),
             FILE_SEEK_START);
    if(error) {
        g_editor.preview.clipboard = 0;
        (void)ClipboardRestore();
        RepairFormattingAfterFailure();
        g_editor.preview.replacement = 0;
    }
    return error;
}

static int GetRemovalRange(const TextView* view, uint32_t message, uint32_t parameter,
                           uint32_t* range_start, uint32_t* range_end) {
    uint32_t caret = TextSourceLogicalOffset(g_editor.native->caret_offset),
             anchor = TextSourceLogicalOffset(g_editor.native->selection_anchor), position,
             base_key = parameter & 0xff;
    uint8_t character;
    TextReader reader;
    TextAtom atom;
    int cut = parameter == (KEY_MOD_CTRL | KEY_X),
        forward = base_key == KEY_DELETE || parameter == (KEY_MOD_CTRL | KEY_BACKSPACE);
    if(message != MSG_KEY || (parameter & 0x3c80) ||
       (!cut && base_key != KEY_DELETE && base_key != KEY_BACKSPACE))
        return 0;
    *range_start = *range_end = caret;
    if(g_editor.native->selection_state) {
        *range_start = anchor < caret ? anchor : caret;
        *range_end = anchor > caret ? anchor : caret;
        return 1;
    }
    if(cut) return 0;
    if(!forward) {
        position = caret;
        if(TextSourcePrevious(view, &position, &character) > 0) *range_start = position;
    } else {
        reader = (TextReader){caret, g_editor.native->caret_scan_flags};
        if(TextSourceNext(view, &reader, &atom) > 0) *range_end = reader.offset;
    }
    return *range_start != *range_end;
}

#else
static void RepairFormattingAfterFailure(void) {
    int32_t status;
    NativeEditorHandleMessage(g_editor.native, MSG_REFRESH, MSG_REFRESH_REDRAW, 0, &status);
}
#endif

/* Slower paste needs neither a clipboard backup nor preview allocation. Native
 * paste accepts plain bytes, escapes reserved characters and leaves them alone.
 * Its allocator can truncate silently: require the entire payload AND a worst
 * case derived-control allowance before deleting any selected source. At low
 * memory accept only already allocated document space, avoiding ROM recovery
 * reclamation. External encoded clipboards still require exact backup/restore. */
static int PasteWithoutPreview(void) {
    TextView view;
    uint32_t clipboard_length = ClipboardGetLength(CLIPBOARD_TEXT_RAW), encoded_length = 0, index,
             range_start, range_end, allocated_room, gap_length, required_room;
    const uint8_t* data = ClipboardGetData();
    int32_t status = 0;
    int handled, error;
    if(clipboard_length >= 12 && data[0] == EDITOR_TOKEN_CLEAR_FLAGS &&
       data[2] == EDITOR_TOKEN_CLEAR_FLAGS && data[3] == EDITOR_TOKEN_SET_FLAGS &&
       data[5] == EDITOR_TOKEN_SET_FLAGS &&
       data[clipboard_length - 6] == EDITOR_TOKEN_CLEAR_FLAGS &&
       data[clipboard_length - 4] == EDITOR_TOKEN_CLEAR_FLAGS &&
       data[clipboard_length - 3] == EDITOR_TOKEN_SET_FLAGS &&
       data[clipboard_length - 1] == EDITOR_TOKEN_SET_FLAGS)
        return TEXT_ERROR_NO_SPACE;
    for(index = 0; index < clipboard_length; ++index) {
        uint8_t character = data[index];
        if((character < 32 && character != 9 && character != 10 && character != 13) ||
           character == 127)
            return TEXT_ERROR_INVALID_TEXT;
        encoded_length +=
            ((character >= 0xa1 && character <= 0xbf) || character == EDITOR_TOKEN_WRAP) ? 3 : 1;
    }
    if((error = TextSourceOpen(&view))) return error;
    range_start = range_end = TextSourceLogicalOffset(g_editor.native->caret_offset);
    if(g_editor.native->selection_state) {
        uint32_t anchor = TextSourceLogicalOffset(g_editor.native->selection_anchor);
        if(anchor < range_start)
            range_start = anchor;
        else
            range_end = anchor;
    }
    if(g_editor.native->max_length &&
       view.length - (range_end - range_start) + encoded_length + 12 > g_editor.native->max_length)
        return TEXT_ERROR_NO_SPACE;
    gap_length = g_editor.native->gap_end - g_editor.native->gap_start;
    allocated_room =
        FileGetUnusedCapacity(g_editor.native->file_id) + (gap_length > 12 ? gap_length - 12 : 0);
    /* Do not count selection deletion as free space until it actually succeeds. */
    if(clipboard_length > (UINT32_MAX - encoded_length - 24) / 12) return TEXT_ERROR_NO_SPACE;
    required_room = encoded_length + (WRITER_AS3000 ? 0 : 12 * clipboard_length) + 24;
    if(g_editor.native->max_length &&
       view.length - (range_end - range_start) + required_room > g_editor.native->max_length)
        return TEXT_ERROR_NO_SPACE;
    if(allocated_room < required_room &&
       FileGetFreeSpace() < required_room - allocated_room + WRITER_CREATE_HEADROOM)
        return TEXT_ERROR_NO_SPACE;
    ++g_paste_fallback;
    g_edit_stage = 5;
    if(g_editor.native->selection_state) {
        handled = NativeEditorHandleMessage(g_editor.native, MSG_KEY, KEY_DELETE, 0, &status);
        if(handled != 1 || status) return status ? status : TEXT_ERROR_INVALID_TEXT;
    }
    handled = NativeEditorHandleMessage(g_editor.native, MSG_KEY, KEY_MOD_CTRL | KEY_V, 0, &status);
    g_edit_stage = 8;
    if(handled != 1 || status) {
        RepairFormattingAfterFailure();
        return status ? status : TEXT_ERROR_INVALID_TEXT;
    }
    g_editor.markdown.file_id = 0;
    g_editor.markdown.at_end = 0;
    g_editor.markdown.checkpoint.valid = g_editor.markdown.end_checkpoint.valid = 0;
#if WRITER_AS3000
    return 0;
#else
    g_editor.restyle_paste = 1;
    error = MarkdownFormatFrom(0, 1);
    g_editor.restyle_paste = 0;
    return error;
#endif
}

#if !WRITER_AS3000
static int HandleEditorEvent(uint32_t message, uint32_t parameter) {
    TextView before, after;
    uint32_t old_caret, line_start, old_line, prefix_length = 0, index;
    uint8_t prefix[64] __attribute__((aligned(2)));
    int32_t status = 0, handled;
    int error = 0, assisted_edit = 0, quick_append = 0, changed = 0, propagate = 0;
    ++g_perf.events;
    g_perf.message = message;
    g_perf.parameter = parameter;
    g_edit_stage = 0;
    g_perf.phase = 1;
    if(!g_ready) {
        g_perf.phase = 4;
        return 0;
    }
    if((error = TextSourceOpen(&before))) {
        g_editor.error = error;
        g_perf.phase = 4;
        return 1;
    }
    old_caret = TextSourceLogicalOffset(g_editor.native->caret_offset);
    old_line = MarkdownEditLineStart(&before, old_caret);

    {
        uint32_t range_start, range_end;
        if(GetRemovalRange(&before, message, parameter, &range_start, &range_end)) {
            line_start = MarkdownEditLineStart(&before, range_start);
            if((error = PrepareRangeFormatting(range_start, range_end, line_start, 0))) goto done;
            g_edit_stage = 5;
            handled = NativeEditorHandleMessage(g_editor.native, message, parameter, 0, &status);
            g_edit_stage = 6;
            g_editor.preview.replacement = 0;
            if(handled != 1 || status) {
                error = status ? status : TEXT_ERROR_INVALID_TEXT;
                RepairFormattingAfterFailure();
                goto done;
            }
            error = FinishNativeEdit(0);
            goto done;
        }
    }
    if(message == MSG_KEY && parameter == (KEY_MOD_CTRL | KEY_V)) {
        uint32_t range_start = TextSourceLogicalOffset(g_editor.native->caret_offset),
                 range_end = range_start;
        g_editor.preview.clipboard = 0;
        g_editor.preview.length = 0;
        if((error = ClipboardStagePreview())) {
            if(error == TEXT_ERROR_NO_SPACE && !ClipboardPreviewActive())
                error = PasteWithoutPreview();
            goto done;
        }
        if((error = TextSourceOpen(&before))) goto done;
        if(g_editor.native->selection_state) {
            uint32_t anchor = TextSourceLogicalOffset(g_editor.native->selection_anchor);
            if(anchor < range_start)
                range_start = anchor;
            else
                range_end = anchor;
            if(g_editor.native->max_length && before.length - (range_end - range_start) +
                                                      g_editor.preview.length +
                                                      (g_editor.preview.clipboard ? 18 : 0) >
                                                  g_editor.native->max_length) {
                error = TEXT_ERROR_NO_SPACE;
                goto done;
            }
        }
        /* Prepare the final replacement before committing either native operation.
         * In particular, preview allocation failure cannot delete the selection. */
        if((error = PrepareRangeFormatting(range_start, range_end,
                                           MarkdownEditLineStart(&before, range_start), 1)))
            goto done;
        if(g_editor.native->selection_state) {
            g_edit_stage = 5;
            handled = NativeEditorHandleMessage(g_editor.native, MSG_KEY, KEY_DELETE, 0, &status);
            g_edit_stage = 6;
            if(handled != 1 || status) {
                error = status ? status : TEXT_ERROR_INVALID_TEXT;
                RepairFormattingAfterFailure();
                goto done;
            }
        }
        g_edit_stage = 5;
        handled = NativeEditorHandleMessage(g_editor.native, message, parameter, 0, &status);
        g_edit_stage = 6;
        g_editor.preview.clipboard = g_editor.preview.replacement = 0;
        {
            int restore = ClipboardRestore();
            if(restore) error = restore;
        }
        if(handled != 1 || status || error) {
            if(!error) error = status ? status : TEXT_ERROR_INVALID_TEXT;
            RepairFormattingAfterFailure();
            goto done;
        }
        error = FinishNativeEdit(0);
        goto done;
    }
    if(message == MSG_CHAR &&
       ((parameter >= 32 && parameter <= 255) || parameter == 13 || parameter == 9) &&
       g_editor.native->selection_state) {
        uint32_t range_start = TextSourceLogicalOffset(g_editor.native->caret_offset),
                 range_end = TextSourceLogicalOffset(g_editor.native->selection_anchor), temporary;
        if(range_start > range_end) {
            temporary = range_start;
            range_start = range_end;
            range_end = temporary;
        }
        if((error = PrepareRangeFormatting(range_start, range_end,
                                           MarkdownEditLineStart(&before, range_start), 0)))
            goto done;
        g_edit_stage = 5;
        handled = NativeEditorHandleMessage(g_editor.native, MSG_KEY, KEY_DELETE, 0, &status);
        g_edit_stage = 6;
        if(handled != 1 || status) {
            error = status ? status : TEXT_ERROR_INVALID_TEXT;
            g_editor.preview.replacement = 0;
            RepairFormattingAfterFailure();
            goto done;
        }
        g_editor.preview.replacement = 0;
        if((error = FinishNativeEdit(0))) goto done;
        assisted_edit = propagate = 1;
        if(TextSourceOpen(&before)) {
            error = TEXT_ERROR_FILE;
            goto done;
        }
        old_caret = TextSourceLogicalOffset(g_editor.native->caret_offset);
        old_line = TextSourceLineStart(&before, old_caret);
    }
    g_edit_stage = 1;
    if(message == MSG_CHAR) {
        handled = EditingSmartCharacter(&parameter);
        if(handled < 0) {
            error = -handled;
            goto done;
        }
        assisted_edit |= handled;
        if(parameter == 13) {
            handled = EditingListEnter(prefix, &prefix_length);
            if(handled < 0) {
                error = -handled;
                goto done;
            }
            if(handled) {
                assisted_edit = changed = propagate = 1;
                goto styled;
            }
        }
    }
    quick_append =
        message == MSG_CHAR && !assisted_edit && !g_editor.native->selection_state &&
        parameter >= 32 && parameter <= 255 && parameter != '*' && parameter != '_' &&
        parameter != '`' && parameter != '\\' && parameter != '#' && parameter != '>' &&
        parameter != '-' && parameter != '+' &&
        g_editor.markdown.file_id == g_editor.native->file_id && g_editor.markdown.at_end &&
        TextSourceAtEnd(&before, old_caret) && !g_editor.markdown.prefix_pending &&
        g_editor.markdown.last_character != '_' &&
        (g_editor.native->caret_scan_flags & EDITOR_STYLE_MASK) == g_editor.markdown.flags;
    if(message == MSG_CHAR &&
       (parameter == 13 || parameter == 10 || parameter == 8 || parameter == 127 ||
        parameter == '`' || parameter == 22 || parameter == 24))
        propagate = 1;
    if(!quick_append && message == MSG_CHAR && !g_editor.native->selection_state &&
       ((parameter >= 32 && parameter <= 126) || (parameter >= 0x91 && parameter <= 0x97) ||
        parameter == 13 || parameter == 9)) {
        if(TextSourceOpen(&after)) {
            error = TEXT_ERROR_FILE;
            goto done;
        }
        line_start = assisted_edit ? TextSourceLineStart(&after, TextSourceLogicalOffset(
                                                                     g_editor.native->caret_offset))
                                   : old_line;
        if(propagate && line_start > old_line) line_start = old_line;
        if((error = PrepareCharacterFormatting(parameter, line_start, propagate))) goto done;
        g_edit_stage = 5;
        handled = NativeEditorHandleMessage(g_editor.native, MSG_CHAR, parameter, 0, &status);
        if(handled != 1 || status) {
            error = status ? status : TEXT_ERROR_INVALID_TEXT;
            RepairFormattingAfterFailure();
            goto done;
        }
        g_edit_stage = 6;
        error = FinishNativeEdit(parameter);
        for(index = 0; !error && index < prefix_length; ++index) {
            if(TextSourceOpen(&after)) {
                error = TEXT_ERROR_FILE;
                break;
            }
            line_start =
                TextSourceLineStart(&after, TextSourceLogicalOffset(g_editor.native->caret_offset));
            if((error = PrepareCharacterFormatting(prefix[index], line_start, 0))) break;
            handled =
                NativeEditorHandleMessage(g_editor.native, MSG_CHAR, prefix[index], 0, &status);
            if(handled != 1 || status) {
                error = status ? status : TEXT_ERROR_INVALID_TEXT;
                RepairFormattingAfterFailure();
                break;
            }
            error = FinishNativeEdit(prefix[index]);
        }
        goto done;
    }
    g_edit_stage = 5;
    handled = NativeEditorHandleMessage(g_editor.native, message == MSG_CHAR ? MSG_CHAR : MSG_KEY,
                                        parameter, 0, &status);
    g_edit_stage = 6;
    if(handled != 1) {
        g_perf.phase = 4;
        return 0;
    }
    if(status) {
        error = status;
        goto done;
    }
    if(TextSourceOpen(&after)) {
        error = TEXT_ERROR_FILE;
        goto done;
    }
    changed = after.length != before.length || assisted_edit;
    /* Metadata-neutral selection/copy/navigation continue exactly as native keys. */
    if(!changed && message == MSG_KEY) {
        g_perf.phase = 4;
        return 1;
    }
    if(prefix_length) {
        for(index = 0; index < prefix_length; ++index)
            if(NativeEditorHandleMessage(g_editor.native, MSG_CHAR, prefix[index], 0, &status) !=
                   1 ||
               status) {
                error = status ? status : TEXT_ERROR_INVALID_TEXT;
                goto done;
            }
    }
    if(message == MSG_CHAR &&
       (parameter == 13 || parameter == 10 || parameter == 8 || parameter == 127 ||
        parameter == '`' || parameter == 22 || parameter == 24))
        propagate = 1;
    if(message == MSG_KEY) propagate = 1;
styled:
    if(quick_append) {
        ++g_perf.fastpath;
        g_editor.markdown.caret = TextSourceLogicalOffset(g_editor.native->caret_offset);
        g_editor.markdown.last_character = parameter;
        if(g_editor.markdown.end_checkpoint.valid) {
            g_editor.markdown.checkpoint = g_editor.markdown.end_checkpoint;
            ++g_editor.markdown.checkpoint.source_index;
            g_editor.markdown.checkpoint.previous_character = parameter;
            g_editor.markdown.checkpoint.escaped = 0;
            g_editor.markdown.checkpoint.flags =
                g_editor.native->caret_scan_flags & EDITOR_STYLE_MASK;
            g_editor.markdown.checkpoint.lookahead_count = 0;
            g_editor.markdown.word_tail = g_editor.markdown.checkpoint.word_tail;
            g_editor.markdown.word_url = g_editor.markdown.checkpoint.word_url;
            MarkdownFeedWord(parameter);
            g_editor.markdown.checkpoint.word_tail = g_editor.markdown.word_tail;
            g_editor.markdown.checkpoint.word_url = g_editor.markdown.word_url;
            g_editor.markdown.end_checkpoint = g_editor.markdown.checkpoint;
        }
    } else {
        if(TextSourceOpen(&after)) {
            error = TEXT_ERROR_FILE;
            goto done;
        }
        line_start =
            TextSourceLineStart(&after, TextSourceLogicalOffset(g_editor.native->caret_offset));
        if(propagate && line_start > old_line) line_start = old_line;
        error = MarkdownFormatFrom(line_start, propagate);
        assisted_edit |= g_editor.markdown.changed;
    }
done:
    if(error) {
        g_editor.preview.active = g_editor.preview.clipboard = g_editor.preview.replacement = 0;
        if(ClipboardPreviewActive()) {
            int restore = ClipboardRestore();
            if(restore) error = restore;
        }
        g_editor.markdown.checkpoint.valid = g_editor.markdown.end_checkpoint.valid = 0;
        g_editor.markdown.file_id = 0;
        g_editor.markdown.at_end = 0;
    }
    g_edit_stage = 7;
    g_editor.error = error;
    g_perf.phase = 4;
    return 1;
}

#else
static int HandleEditorEvent(uint32_t message, uint32_t parameter) {
    uint8_t prefix[64] __attribute__((aligned(2)));
    uint32_t prefix_length = 0, index;
    int32_t status = 0;
    int handled, error = 0;
    ++g_perf.events;
    g_perf.message = message;
    g_perf.parameter = parameter;
    g_perf.phase = 1;
    if(message == MSG_KEY && parameter == (KEY_MOD_CTRL | KEY_V)) {
        error = PasteWithoutPreview();
        goto done;
    }
    if(message == MSG_CHAR &&
       ((parameter >= 32 && parameter <= 255) || parameter == 13 || parameter == 9)) {
        if(g_editor.native->selection_state) {
            TextView view;
            uint32_t caret, anchor, removed, encoded;
            if((error = TextSourceOpen(&view))) goto done;
            caret = TextSourceLogicalOffset(g_editor.native->caret_offset);
            anchor = TextSourceLogicalOffset(g_editor.native->selection_anchor);
            removed = caret > anchor ? caret - anchor : anchor - caret;
            encoded = ((parameter >= 0xa1 && parameter <= 0xbf) || parameter == 0x8f) ? 3 : 1;
            if(g_editor.native->max_length &&
               view.length - removed + encoded + 12 > g_editor.native->max_length) {
                error = TEXT_ERROR_NO_SPACE;
                goto done;
            }
            handled = NativeEditorHandleMessage(g_editor.native, MSG_KEY, KEY_DELETE, 0, &status);
            if(handled != 1 || status) {
                error = status ? status : TEXT_ERROR_INVALID_TEXT;
                goto done;
            }
        }
        handled = EditingSmartCharacter(&parameter);
        if(handled < 0) {
            error = -handled;
            goto done;
        }
        if(parameter == 13) {
            handled = EditingListEnter(prefix, &prefix_length);
            if(handled < 0) {
                error = -handled;
                goto done;
            }
            if(handled) goto done;
        }
    }
    handled = NativeEditorHandleMessage(g_editor.native, message, parameter, 0, &status);
    if(handled != 1) {
        g_perf.phase = 4;
        return 0;
    }
    if(status) {
        error = status;
        goto done;
    }
    for(index = 0; index < prefix_length; ++index) {
        handled = NativeEditorHandleMessage(g_editor.native, MSG_CHAR, prefix[index], 0, &status);
        if(handled != 1 || status) {
            error = status ? status : TEXT_ERROR_INVALID_TEXT;
            break;
        }
    }
done:
    g_editor.error = error;
    g_perf.phase = 4;
    return 1;
}
#endif

void EditorFeaturesReset(void) {
    TextSourceInvalidate();
    g_editor.markdown.file_id = 0;
    g_editor.markdown.at_end = 0;
    g_editor.preview.active = g_editor.preview.clipboard = g_editor.preview.replacement =
        g_editor.preview.checkpoint_valid = 0;
    g_editor.markdown.checkpoint.valid = g_editor.markdown.end_checkpoint.valid = 0;
}
int32_t EditorFeaturesRestyle(void) {
    int result;
    g_editor.native = DocumentsEditor();
    EditorFeaturesReset();
#if WRITER_AS3000
    result = 0;
#else
    result = MarkdownFormatFrom(0, 1);
#endif
    TextSourceInvalidate();
    return result;
}
bool EditorFeaturesHandle(Message_e message, uint32_t parameter, int32_t* status) {
    int handled;
    g_editor.native = DocumentsEditor();
    TextSourceInvalidate();
    g_editor.error = 0;
    int history_error = HistoryBeginEvent(message, parameter);
    if(history_error) {
        *status = history_error;
        return true;
    }
    handled = HandleEditorEvent(message, parameter);
    history_error = HistoryFinish();
    if(!g_editor.error) g_editor.error = history_error;
    *status = g_editor.error;
    TextSourceInvalidate();
    return handled != 0;
}

/* Search replacements own their bounded input buffer. Scanner insertion keeps
 * the user's clipboard untouched and avoids one native redraw per character. */
static int32_t ReplaceSelection(const uint8_t* bytes, uint32_t length) {
    uint8_t original[100] __attribute__((aligned(2)));
    TextView view;
    TextReader reader;
    TextAtom atom;
    TextScan_t scan;
    uint32_t start, end, start_index, original_length = 0, encoded_length = 0;
    int32_t status = 0;
    int error, handled;
    g_editor.native = DocumentsEditor();
    TextSourceInvalidate();
    if(length > sizeof(original) || !g_editor.native->selection_state)
        return TEXT_ERROR_INVALID_TEXT;
    if((error = TextSourceOpen(&view))) return error;
    start = TextSourceLogicalOffset(g_editor.native->caret_offset);
    end = TextSourceLogicalOffset(g_editor.native->selection_anchor);
    if(start > end) {
        uint32_t temporary = start;
        start = end;
        end = temporary;
    }
    reader = (TextReader){start, TextSourceFlagsAt(&view, start)};
    while(TextSourceNext(&view, &reader, &atom) > 0 && atom.text_offset < end) {
        if(original_length == sizeof(original)) return TEXT_ERROR_INVALID_TEXT;
        original[original_length++] = atom.character;
    }
    for(uint32_t index = 0; index < length; ++index) {
        uint8_t character = bytes[index];
        if(character < 32 || character == 127) return TEXT_ERROR_INVALID_TEXT;
        encoded_length += ((character >= 0xa1 && character <= 0xbf) || character == 0x8f) ? 3 : 1;
    }
    if(g_editor.native->max_length &&
       view.length - (end - start) + encoded_length + (WRITER_AS3000 ? 12 : length * 12 + 24) >
           g_editor.native->max_length)
        return TEXT_ERROR_NO_SPACE;
    if(FileGetFreeSpace() < WRITER_CREATE_HEADROOM + encoded_length + length * 12)
        return TEXT_ERROR_NO_SPACE;
    start_index = TextSourceCharacterIndex(&view, start);
    handled = NativeEditorHandleMessage(g_editor.native, MSG_KEY, KEY_DELETE, 0, &status);
    if(handled != 1 || status) return status ? status : TEXT_ERROR_INVALID_TEXT;
    TextSourceInvalidate();
    if(TextSourceOpen(&view)) return TEXT_ERROR_FILE;
    TextScanInit(g_editor.native, &scan, TEXT_POSITION_START);
    scan.offset = TextSourcePhysicalOffset(TextSourcePosition(&view, start_index));
    TextSourceInvalidate();
    error = length ? HistoryInsertPlain(&scan, bytes, length) : 0;
    TextSourceInvalidate();
    if(error) {
        /* Deletion supplied room for its own original bytes. Restore them
         * before reporting failure; a failed replacement must not lose text. */
        TextScanInit(g_editor.native, &scan, TEXT_POSITION_CARET);
        int rollback = HistoryInsertPlain(&scan, original, original_length);
        if(rollback) return rollback;
        length = original_length;
    }
    if(TextSourceOpen(&view)) return TEXT_ERROR_FILE;
    TextScanInit(g_editor.native, &scan, TEXT_POSITION_START);
    scan.offset = TextSourcePhysicalOffset(TextSourcePosition(&view, start_index + length));
    g_editor.native->selection_state = 0;
    TextSourceInvalidate();
    status = TextEditorSetScanPosition(&scan, true);
    TextSourceInvalidate();
    if(status) return status;
    status = EditorFeaturesRestyle();
    return error ? error : status;
}

int32_t EditorFeaturesReplaceSelection(const uint8_t* bytes, uint32_t length) {
    int error = HistoryPrepareReplacement(bytes, length);
    if(error) return error;
    return HistoryFinishReplacement(ReplaceSelection(bytes, length));
}
