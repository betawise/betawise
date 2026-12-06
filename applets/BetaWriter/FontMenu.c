#include "FontMenu.h"
#include "Dialogs.h"
#include "History.h"
#include "EditorFeatures.h"
#include "TextSource.h"

#if !WRITER_AS3000
/* Native applet RAM survives ordinary power-off and focus changes. Persist a
 * provider identity here, never an installed slot or a borrowed descriptor. */
enum FontPreference { INITIAL_FONT, SYSTEM_NORMAL, SYSTEM_SMALL, INSTALLED_FONT };
static uint16_t font_preference, font_provider_id;

static bool ReadFontName(unsigned index, char name[37]) {
    return AppletIsFont(index) && !AppletGetDisableMask(index) && AppletGetName(index, name);
}
static unsigned ResolveProvider(void) {
    unsigned index = AppletFindById(font_provider_id);
    return index && AppletIsFont(index) && !AppletGetDisableMask(index) ? index : 0;
}
/* Capture the ROM preference once, before applying any applet-owned choice.
 * Later refreshes may reload the shared preference into an editor, but must
 * never redefine BetaWriter's saved selection. */
static void CaptureInitialFont(const TextEditor_t* editor) {
    FontHeader_t* small = NULL;
    CallSysInt(0, SYS_INT_GET_SMALL_FONT_PTR, &small);
    font_preference = small == editor->fonts[0] ? SYSTEM_SMALL : SYSTEM_NORMAL;
    for(unsigned index = 1; index < 32; ++index) {
        char name[37];
        FontHeader_t* normal = NULL;
        uint32_t status = 0;
        if(ReadFontName(index, name) &&
           AppletSendMessage(index, MSG_FONT_GET_NORMAL, (uint32_t)&normal, &status) &&
           normal == editor->fonts[0]) {
            font_preference = INSTALLED_FONT;
            font_provider_id = AppletGetId(index);
            return;
        }
    }
}
static bool ValidFont(const FontHeader_t* font) {
    return font && font->bitmap_data && font->height && font->height <= 65 && font->max_width;
}
static void DrawInstructions(void) {
    FontHeader_t* font = NULL;
    CallSysInt(0, SYS_INT_GET_SMALL_FONT_PTR, &font);
    if(!font) return;
    RasterOp(0, 0, 264, font->height, NULL, ROP_WHITENESS);
    unsigned x = 6;
    const char* text = "Enter:use  Esc:cancel";
    while(*text) {
        unsigned c = (uint8_t)*text++;
        unsigned width = font->width_table ? font->width_table[c] : font->max_width;
        unsigned offset = font->offset_table ? font->offset_table[c] : c * font->max_bytes;
        if(x + width > 258) break;
        DrawBitmap(x, 0, width, font->height, font->bitmap_data + offset);
        x += width;
    }
    RasterOp(0, 0, 264, font->height, NULL, ROP_DSTINVERT);
}
#endif

int32_t FontMenuApply(TextEditor_t* editor) {
#if WRITER_AS3000
    (void)editor;
    return 0;
#else
    FontHeader_t* faces[4] = {NULL, NULL, NULL, NULL};
    if(font_preference == INITIAL_FONT) CaptureInitialFont(editor);
    if(font_preference == INSTALLED_FONT) {
        unsigned provider = ResolveProvider();
        if(!provider) {
            /* Retain the missing identity, but use a stable built-in fallback. */
            CallSysInt(0, SYS_INT_GET_SYSTEM_FONT_PTR, &faces[0]);
            for(unsigned face = 1; face < 4; ++face)
                faces[face] = faces[0];
        } else {
            uint32_t height = 0, status;
            if(!AppletSendMessage(provider, MSG_FONT_GET_HEIGHT, (uint32_t)&height, &status))
                return TEXT_ERROR_INVALID_TEXT;
            for(unsigned face = 0; face < 4; ++face) {
                status = 0;
                if(!AppletSendMessage(provider, (Message_e)(MSG_FONT_GET_NORMAL + face),
                                      (uint32_t)&faces[face], &status))
                    return TEXT_ERROR_INVALID_TEXT;
            }
            if(!ValidFont(faces[0])) return TEXT_ERROR_INVALID_TEXT;
            if(!faces[1]) faces[1] = faces[0];
            if(!faces[2]) faces[2] = faces[0];
            if(!faces[3]) faces[3] = faces[1];
        }
    } else {
        CallSysInt(0,
                   font_preference == SYSTEM_SMALL ? SYS_INT_GET_SMALL_FONT_PTR
                                                   : SYS_INT_GET_SYSTEM_FONT_PTR,
                   &faces[0]);
        /* Neo 3.01 has native editor fonts but lacks the later system-font
         * pointer queries. Preserve its initialized faces rather than making
         * ordinary editing depend on those optional discovery selectors. */
        if(!faces[0]) return 0;
        if(!ValidFont(faces[0])) return TEXT_ERROR_INVALID_TEXT;
        for(unsigned face = 1; face < 4; ++face)
            faces[face] = faces[0];
    }
    bool changed = false;
    for(unsigned face = 0; face < 4; ++face) {
        if(!ValidFont(faces[face])) return TEXT_ERROR_INVALID_TEXT;
        changed |= editor->fonts[face] != faces[face];
    }
    if(!changed) return 0;
    EditorFeaturesReset();
    TextSourceInvalidate();
    int32_t result = TextEditorSetFonts(editor, faces[0], faces[1], faces[2], faces[3], true);
    TextSourceInvalidate();
    return result;
#endif
}
bool FontMenuOpen(void) {
    HistoryBreakGroup();
#if WRITER_AS3000
    WriterDialogBegin("Display font", "Enter:back  Escape:back");
    WriterDialogRow(2, "AS3000 uses its fixed display font");
    return true;
#else
    unsigned current = font_preference == INSTALLED_FONT ? ResolveProvider()
                       : font_preference == SYSTEM_SMALL ? FONT_PICKER_SYSTEM_SMALL
                                                         : 0;
    SetCursorMode(CURSOR_MODE_HIDE);
    FontPickerBegin(ReadFontName, current);
    if(!FontPickerOpen()) return false;
    DrawInstructions();
    return true;
#endif
}
void FontMenuClose(void) {
#if !WRITER_AS3000
    FontPickerClose();
#endif
}
void FontMenuDraw(void) {
#if WRITER_AS3000
    FontMenuOpen();
#else
    FontPickerRedraw();
    DrawInstructions();
#endif
}
int32_t FontMenuHandle(uint32_t message, uint32_t parameter, bool* closed) {
    *closed = false;
    if(message == MSG_REFRESH) {
        FontMenuDraw();
        return 0;
    }
    unsigned key;
    if(message == MSG_CHAR) {
        key = parameter == 13 ? KEY_ENTER : parameter == 27 ? KEY_ESC : 0xff;
        parameter = key;
    } else if(message == MSG_KEY && !(parameter & KEY_MOD_KEY_UP))
        key = parameter & 0xff;
    else
        return 0;
    if(key == KEY_ESC) {
        *closed = true;
        FontMenuClose();
        return 0;
    }
#if WRITER_AS3000
    if(key == KEY_ENTER) *closed = true;
    return 0;
#else
    if(key == KEY_ENTER) {
        if(FileGetFreeSpace() < WRITER_OPEN_HEADROOM) {
            FontMenuClose();
            *closed = true;
            return TEXT_ERROR_NO_SPACE;
        }
        uint16_t previous_kind = font_preference, previous_id = font_provider_id;
        unsigned choice = FontPickerChoice();
        font_preference = choice == FONT_PICKER_SYSTEM_SMALL ? SYSTEM_SMALL
                          : choice                           ? INSTALLED_FONT
                                                             : SYSTEM_NORMAL;
        font_provider_id = font_preference == INSTALLED_FONT ? AppletGetId(choice) : 0;
        if(font_preference == INSTALLED_FONT && !ResolveProvider()) {
            font_preference = previous_kind;
            font_provider_id = previous_id;
            return TEXT_ERROR_INVALID_TEXT;
        }
        int32_t status = 0;
        EditorFeaturesReset();
        TextSourceInvalidate();
        status = FontMenuApply(DocumentsEditor());
        TextSourceInvalidate();
        if(status) {
            font_preference = previous_kind;
            font_provider_id = previous_id;
            FontMenuApply(DocumentsEditor());
        }
        FontMenuClose();
        *closed = true;
        return status;
    }
    if(!(parameter & 0xfc00)) {
        if(key == KEY_UP) FontPickerMove(-1, 0);
        if(key == KEY_DOWN) FontPickerMove(1, 0);
        if(key == KEY_LEFT) FontPickerMove(0, -1);
        if(key == KEY_RIGHT) FontPickerMove(0, 1);
        if(key == KEY_HOME) FontPickerEdge(false);
        if(key == KEY_END) FontPickerEdge(true);
        FontPickerDraw();
        DrawInstructions();
    }
    return 0;
#endif
}
