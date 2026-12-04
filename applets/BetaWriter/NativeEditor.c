#include "NativeEditor.h"
#include "EditorInternal.h"
#include "TextSource.h"
#include "Clipboard.h"
#include "History.h"

/* Advance only complete visual lines, retaining the scanner's opaque state.
 * No intermediate redraw: the real Enter draws the resulting viewport. Never
 * change the descriptor unless the bounded scan finds enough room safely. */
#if !WRITER_AS3000
static void PrescrollBeforeEnter(TextEditor_t* editor) {
    TextScan_t scan;
    uint32_t hardware = 0, scan_steps = 0;
    uint16_t maximum_font_height = 0, font_index, required_height;
    if(editor->selection_state || editor->read_only || editor->form_end) return;
    if(!CallSysInt(0, SYS_INT_GET_HW_LEVEL, &hardware) || hardware != 2) return;
    for(font_index = 0; font_index < 4; ++font_index) {
        if(!editor->fonts[font_index] || !editor->fonts[font_index]->height) return;
        if(editor->fonts[font_index]->height > maximum_font_height)
            maximum_font_height = editor->fonts[font_index]->height;
    }
    if(editor->caret_y + 2 * maximum_font_height <= editor->height) return;
    required_height = editor->caret_y + 2 * maximum_font_height - editor->height;
    if(required_height > editor->caret_y || TextScanInit(editor, &scan, TEXT_POSITION_VIEWPORT))
        return;
    while(scan_steps++ < 1024) {
        /* Encoded counting stops exactly after a soft-wrap token, before the first
         * glyph of the next line. Retry complete three-byte style/quote tokens when
         * a one-byte budget cannot consume one. Plain counting skips that boundary. */
        if(!TextScanRead(&scan, 1, NULL, false, TEXT_BYTES_ENCODED, true, true, false, true,
                         NULL) &&
           !TextScanRead(&scan, 3, NULL, false, TEXT_BYTES_ENCODED, true, true, false, true, NULL))
            return;
        if(scan.y > editor->caret_y) return;
        if(scan.y >= required_height && scan.x == 0) {
            editor->viewport_offset = scan.offset;
            editor->viewport_scan_flags = scan.flags;
            editor->viewport_scan_line = scan.line_state;
            editor->caret_y -= scan.y;
            ++g_prescroll_count;
            return;
        }
    }
}

#endif

int NativeEditorHandleMessage(TextEditor_t* editor, uint32_t message, uint32_t parameter,
                              uint32_t event_context, int32_t* status) {
    int handled, copy_selection =
                     message == MSG_KEY && editor->selection_state &&
                     (parameter == (KEY_MOD_CTRL | KEY_C) || parameter == (KEY_MOD_CTRL | KEY_X));
    TextSourceInvalidate();
#if !WRITER_AS3000
    if(message == MSG_CHAR && parameter == 13) PrescrollBeforeEnter(editor);
#endif
    handled = HistoryNative(editor, message, parameter, event_context, status);
    TextSourceInvalidate();
    if(copy_selection && handled == 1 && !*status) *status = ClipboardCopyPlain();
    return handled;
}

int NativeEditorRefresh(TextEditor_t* editor) {
    int status;
    uint32_t maximum = editor->max_length;
    /* Refresh lays out existing bytes, including the opaque journal. The user
     * limit applies to subsequent live edits, not retained history. */
    editor->max_length = 0;
    TextSourceInvalidate();
    status = TextEditorRefresh(editor);
    editor->max_length = maximum;
    TextSourceInvalidate();
    return status;
}
