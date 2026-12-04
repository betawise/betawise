/* Test-only guest driver, excluded from production builds. Expected buffers
 * come from the independent GtkSourceView oracle, not the production lexer. */
#include "HistoryTest.h"
#include "History.h"
#include "EditorFeatures.h"
#include "TextSource.h"

volatile struct { uint32_t step, error, actual_caret, actual_length; } g_fuzz;
void HistoryTestStop(void) {
    for(;;)
        __asm__ volatile("");
}

static uint32_t Read16(const volatile uint8_t* bytes) {
    return ((uint32_t)bytes[0] << 8) | bytes[1];
}
static int Message(uint32_t message, uint32_t parameter) {
    uint32_t status = 0;
    extern int32_t g_error;
    ProcessMessage((Message_e)message, parameter, &status);
    return g_error;
}
static int Seek(uint32_t index) {
    TextView view;
    TextScan_t scan;
    g_editor.native = DocumentsEditor();
    HistoryBreakGroup();
    g_editor.native->selection_state = 0;
    if(TextSourceOpen(&view)) return TEXT_ERROR_FILE;
    TextScanInit(g_editor.native, &scan, TEXT_POSITION_START);
    scan.offset = TextSourcePhysicalOffset(TextSourcePosition(&view, index));
    TextSourceInvalidate();
    return TextEditorSetScanPosition(&scan, true);
}
static int Reset(void) {
    TextEditor_t* editor = DocumentsEditor();
    FontHeader_t* fonts[4];
    uint32_t maximum = editor->max_length;
    uint16_t file = editor->file_id;
    int error;
    for(unsigned i = 0; i < 4; ++i)
        fonts[i] = editor->fonts[i];
    HistoryReset();
    EditorFeaturesReset();
    TextSourceInvalidate();
    if(FileSetCurrentLength(0) != 0) return 204;
    if((error = TextEditorInit(editor, file, TEXT_EDITOR_EDITABLE, maximum, 0, 0, 40, 4)))
        return error;
#if !WRITER_AS3000
    if((error = TextEditorSetFonts(editor, fonts[0], fonts[1], fonts[2], fonts[3], 0)))
        return error;
#endif
    TextSourceInvalidate();
    return 0;
}
static int Check(const uint8_t* expected, uint32_t length, uint32_t caret, uint32_t x) {
    TextEditor_t* editor = DocumentsEditor();
    uint32_t size = FileQuerySize(editor->file_id), position = 0, count = 0, actual_caret = 0;
    uint32_t flags = 0;
    bool seen_caret = false;
    const uint8_t* bytes = FileBindState(editor->file_id, NULL, NULL, NULL, NULL);
    if(editor->gap_start >= editor->gap_end || editor->gap_end > size || !bytes) return 101;
    for(uint32_t i = editor->gap_start; i < editor->gap_end; ++i)
        if(bytes[i] != 0xa7) return 102;
    while(position < size) {
        if(!seen_caret && position >= editor->caret_offset) {
            actual_caret = count;
            seen_caret = true;
        }
        if(position == editor->gap_start) {
            position = editor->gap_end;
            continue;
        }
        uint8_t character = bytes[position];
        if(character == 0xbf) {
            uint32_t packet_length = position + 1 < size ? bytes[position + 1] : 0;
            if(packet_length < 4 || packet_length > size - position ||
               bytes[position + packet_length - 2] != packet_length ||
               bytes[position + packet_length - 1] != 0xbf)
                return 103;
            position += packet_length;
            continue;
        }
        if(character == 0xb1 || character == 0xb2) {
            if(position + 2 >= size || bytes[position + 2] != character) return 104;
            flags = character == 0xb1 ? flags | bytes[position + 1] : flags & ~bytes[position + 1];
            position += 3;
            continue;
        }
        if(character == 0xb0) {
            if(position + 2 >= size || bytes[position + 2] != character) return 105;
            character = bytes[position + 1];
            position += 3;
        } else
            ++position;
        if(character == 0x8f || flags & 1) continue;
        if(character == 0x81) character = ' ';
        if(count >= length || expected[count] != character) return 106;
        ++count;
    }
    if(!seen_caret) actual_caret = count;
    g_fuzz.actual_caret = actual_caret;
    g_fuzz.actual_length = count;
    if(count != length) return 107;
    if(actual_caret != caret) return 108;
    if(editor->caret_x != x || editor->caret_y) return 109;
    if(size >= 61 && bytes[size - 61] == 0xbf) {
        uint32_t total = ((uint32_t)bytes[size - 61 + 31] << 24) |
                         ((uint32_t)bytes[size - 61 + 32] << 16) |
                         ((uint32_t)bytes[size - 61 + 33] << 8) | bytes[size - 61 + 34];
        if(total != count) return 110;
    }
    return 0;
}
uint32_t HistoryTestBatch(const uint8_t* data, uint32_t size) {
    uint32_t offset = 0;
    int error = 0;
    g_fuzz.step = g_fuzz.error = 0;
    while(offset < size) {
        if(size - offset < 11) {
            error = 201;
            break;
        }
        uint32_t kind = data[offset], position = Read16(data + offset + 1),
                 remove = Read16(data + offset + 3);
        uint32_t length = data[offset + 5], expected_length = data[offset + 6],
                 caret = Read16(data + offset + 7), x = Read16(data + offset + 9);
        offset += 11;
        if(size - offset < length + expected_length) {
            error = 202;
            break;
        }
        if(kind == 0 && !remove)
            error = Reset();
        else if(kind == 0) {
            TextView view;
            error = Seek(0);
            if(!error && TextSourceOpen(&view)) error = TEXT_ERROR_FILE;
            if(!error && TextSourceCharacterIndex(&view, view.length)) {
                error = Message(MSG_KEY, KEY_MOD_CTRL | KEY_A);
                if(!error) error = Message(MSG_KEY, KEY_DELETE);
            }
        } else if(kind == 3 || kind == 4)
            error = Message(MSG_KEY, KEY_MOD_CTRL | (kind == 3 ? KEY_Z : KEY_Y));
        else {
            error = Seek(position + ((kind == 2 || kind == 5) ? remove : 0));
            if(kind == 2)
                for(uint32_t i = 0; i < remove && !error; ++i)
                    error = Message(MSG_KEY, KEY_BACKSPACE);
            else if(kind == 1 || kind == 5) {
                if(kind == 5)
                    for(uint32_t i = 0; i < remove && !error; ++i)
                        error = Message(MSG_KEY, KEY_MOD_LEFTSHIFT | KEY_LEFT);
                for(uint32_t i = 0; i < length && !error; ++i)
                    error = Message(MSG_CHAR, data[offset + i]);
            } else
                error = 203;
        }
        if(!error) error = Check(data + offset + length, expected_length, caret, x);
        if(error) break;
        offset += length + expected_length;
        ++g_fuzz.step;
    }
    g_fuzz.error = error;
    return error;
}
