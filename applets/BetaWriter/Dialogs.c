#include "Dialogs.h"
#include "TextSource.h"
#include <string.h>

/* Raw entry to public cursor syscall 1. The SDK console wrapper may retain a
 * reader font; the native dialog/TextBox family uses its own system font. This
 * does not change the document's selected provider or its four editor faces. */
extern void _OS3K_SetCursor(uint8_t row, uint8_t column, CursorMode_e mode);

static void DialogCursor(uint8_t row, uint8_t column, bool visible) {
    _OS3K_SetCursor(row, column, CURSOR_MODE_SHOW);
    if(!visible) SetCursorMode(CURSOR_MODE_HIDE);
}

void WriterDialogRow(uint8_t row, const char* text) {
    DialogCursor(row, 1, false);
    for(unsigned column = 0; column < 40; ++column) {
        PutChar(*text ? *text++ : ' ');
    }
}

void WriterDialogBegin(const char* title, const char* footer) {
    ClearScreen();
    WriterDialogRow(1, title);
    WriterDialogRow(4, footer);
}

void WriterFieldSet(WriterField* field, const char* text, uint8_t maximum) {
    if(maximum > WRITER_FIELD_LIMIT) maximum = WRITER_FIELD_LIMIT;
    field->maximum = maximum;
    field->length = 0;
    while(text[field->length] && field->length < maximum) {
        field->text[field->length] = text[field->length];
        ++field->length;
    }
    field->text[field->length] = 0;
    field->caret = field->length;
    field->first_visible = 0;
}

void WriterFieldDraw(WriterField* field, uint8_t row, const char* label, bool focused) {
    unsigned label_length = strlen(label), capacity;
    if(label_length > 10) label_length = 10;
    capacity = 38 - label_length;
    if(field->caret < field->first_visible) field->first_visible = field->caret;
    if((unsigned)(field->caret - field->first_visible) >= capacity)
        field->first_visible = field->caret - capacity + 1;
    WriterDialogRow(row, "");
    DialogCursor(row, 1, false);
    for(unsigned index = 0; index < label_length; ++index)
        PutChar(label[index]);
    PutChar(field->first_visible ? '<' : '[');
    for(unsigned index = 0; index < capacity; ++index) {
        unsigned offset = field->first_visible + index;
        PutChar(offset < field->length ? field->text[offset] : ' ');
    }
    PutChar(field->first_visible + capacity < field->length ? '>' : ']');
    if(focused) DialogCursor(row, label_length + 2 + field->caret - field->first_visible, true);
}

bool WriterFieldCharacter(WriterField* field, uint8_t character) {
    if(character < 32 || character == 127 || field->length == field->maximum) return false;
    TextMoveBytes((uint8_t*)field->text + field->caret + 1,
                  (const uint8_t*)field->text + field->caret, field->length - field->caret + 1);
    field->text[field->caret++] = character;
    ++field->length;
    return true;
}

bool WriterFieldKey(WriterField* field, uint16_t key) {
    if(key & KEY_MOD_KEY_UP) return false;
    if(key & (KEY_MOD_CTRL | KEY_MOD_CMD | KEY_MOD_ALT)) return false;
    switch(key & 255) {
    case KEY_LEFT:
        if(field->caret) --field->caret;
        break;
    case KEY_RIGHT:
        if(field->caret < field->length) ++field->caret;
        break;
    case KEY_HOME:
        field->caret = 0;
        break;
    case KEY_END:
        field->caret = field->length;
        break;
    case KEY_CLEAR_FILE:
        field->caret = field->length = 0;
        field->text[0] = 0;
        break;
    case KEY_BACKSPACE:
        if(!field->caret) break;
        --field->caret;
        TextMoveBytes((uint8_t*)field->text + field->caret,
                      (const uint8_t*)field->text + field->caret + 1, field->length - field->caret);
        --field->length;
        break;
    case KEY_DELETE:
        if(field->caret == field->length) break;
        TextMoveBytes((uint8_t*)field->text + field->caret,
                      (const uint8_t*)field->text + field->caret + 1, field->length - field->caret);
        --field->length;
        break;
    default:
        return false;
    }
    return true;
}

void WriterDialogList(const char* title, uint16_t* count, uint16_t* choice) {
    size_t capacity;
    char* line = BorrowForegroundStorage(&capacity);
    if(capacity < 18) return;
    *count = DocumentsScanCatalog(0, NULL, NULL);
    if(*choice >= *count) *choice = *count ? *count - 1 : 0;
    uint16_t first = *choice > 1 ? *choice - 1 : 0;
    WriterDialogBegin(title, "");
    if(!*count) {
        WriterDialogRow(2, "No named documents");
        WriterDialogRow(4, "Escape:cancel");
        return;
    }
    for(uint16_t row = 0; row < 3 && first + row < *count; ++row) {
        line[0] = first + row == *choice ? '>' : ' ';
        line[1] = ' ';
        DocumentsScanCatalog(first + row, NULL, line + 2);
        line[17] = 0;
        WriterDialogRow(row + 2, line);
    }
}

void WriterDialogChoices(const char* title, const char* const* choices, uint16_t count,
                         uint16_t choice) {
    WriterDialogBegin(title, "");
    DialogInit(true, 2, 4, 40);
    for(uint16_t index = 0; index < count && index < 64; ++index)
        DialogAddItem(choices[index], strlen(choices[index]), ' ', index, KEY_NONE, (size_t)-1);
    DialogSetChoice(choice + 1);
    DialogDraw();
}
