#include "WordMenu.h"
#include <string.h>

static unsigned TextWidth(const WriterWordMenu* menu, const char* text) {
    unsigned width = 0;
    while(*text) {
        unsigned character = (uint8_t)*text++;
        width += menu->font && menu->font->width_table ? menu->font->width_table[character]
                 : menu->font                          ? menu->font->max_width
                                                       : 1;
    }
    return width;
}

static unsigned PaintText(const WriterWordMenu* menu, unsigned x, unsigned y, unsigned limit,
                          const char* text) {
    if(!menu->font) {
        extern void _OS3K_SetCursor(uint8_t row, uint8_t column, CursorMode_e mode);
        _OS3K_SetCursor(y + 1, x + 1, CURSOR_MODE_HIDE);
        while(*text && x < limit) {
            PutChar(*text++);
            ++x;
        }
        return x;
    }
#if !WRITER_AS3000
    while(*text) {
        unsigned character = (uint8_t)*text++;
        const FontHeader_t* font = menu->font;
        unsigned width = font->width_table ? font->width_table[character] : font->max_width;
        unsigned offset =
            font->offset_table ? font->offset_table[character] : character * font->max_bytes;
        if(x + width > limit) break;
        DrawBitmap(x, y, width, font->height, font->bitmap_data + offset);
        x += width;
    }
#endif
    return x;
}

void WriterWordMenuBegin(WriterWordMenu* menu, const char* title, const char* footer) {
    menu->font = NULL;
    menu->columns = 1;
#if !WRITER_AS3000
    CallSysInt(0, SYS_INT_GET_SMALL_FONT_PTR, &menu->font);
    if(menu->font && menu->font->height != 9) menu->font = NULL;
#endif
    menu->rows = menu->font ? 7 : 4;
    ClearScreen();
    SetCursorMode(CURSOR_MODE_HIDE);
    WriterWordMenuRow(menu, 0, title);
    WriterWordMenuRow(menu, menu->rows - 1, footer);
}

void WriterWordMenuRow(const WriterWordMenu* menu, unsigned row, const char* text) {
    if(menu->font) {
        PaintText(menu, 2, row * menu->font->height, 262, text);
    } else {
        WriterDialogRow(row + 1, text);
    }
}

void WriterWordMenuField(const WriterWordMenu* menu, WriterField* field, const char* label) {
    if(!menu->font) {
        WriterFieldDraw(field, 2, label, true);
        return;
    }
    unsigned left = PaintText(menu, 2, 9, 248, label);
    left = PaintText(menu, left, 9, 248, "[");
    if(field->caret < field->first_visible) field->first_visible = field->caret;
    for(;;) {
        unsigned width = 0;
        for(unsigned index = field->first_visible; index < field->caret; ++index) {
            char character[2] = {field->text[index], 0};
            width += TextWidth(menu, character);
        }
        if(left + width < 249) {
            unsigned caret = left + width;
            PaintText(menu, left, 9, 250, field->text + field->first_visible);
            PaintText(menu, 252, 9, 262, "]");
            RasterOp(caret, 9, 1, 9, NULL, ROP_BLACKNESS);
            break;
        }
        ++field->first_visible;
    }
}

int WriterWordMenuChoices(WriterWordMenu* menu, unsigned count, unsigned choice,
                          WriterWordMenuRead read) {
    char text[WORD_MENU_TEXT_BYTES];
    unsigned maximum = 0, rows = menu->rows - 2;
    unsigned width = menu->font ? 264 : 40;
    for(unsigned index = 0; index < count; ++index) {
        int error = read(index, text);
        if(error) return error;
        unsigned measured = TextWidth(menu, text);
        if(measured > maximum) maximum = measured;
    }
    unsigned padding = menu->font ? 8 : 2;
    menu->columns = 3;
    while(menu->columns > 1 &&
          (maximum + padding > width / menu->columns || count <= rows * (menu->columns - 1)))
        --menu->columns;
    unsigned capacity = rows * menu->columns;
    unsigned first = choice / capacity * capacity;
    for(unsigned index = first; index < count && index < first + capacity; ++index) {
        int error = read(index, text);
        if(error) return error;
        unsigned cell = index - first, column = cell / rows, row = cell % rows + 1;
        unsigned left = column * width / menu->columns;
        unsigned right = (column + 1) * width / menu->columns;
        if(menu->font) {
            PaintText(menu, left + 2, row * 9, right - 2, text);
            if(index == choice) RasterOp(left, row * 9, right - left, 9, NULL, ROP_DSTINVERT);
        } else {
            PaintText(menu, left, row, right, index == choice ? "> " : "  ");
            PaintText(menu, left + 2, row, right, text);
        }
    }
    return 0;
}
