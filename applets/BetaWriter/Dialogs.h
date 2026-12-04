#ifndef BETAWRITER_DIALOGS_H
#define BETAWRITER_DIALOGS_H
#include "Documents.h"
#define WRITER_FIELD_LIMIT 100

typedef struct {
    char text[WRITER_FIELD_LIMIT + 1];
    uint8_t length, caret, first_visible, maximum;
} WriterField;
void WriterDialogBegin(const char* title, const char* footer);
void WriterDialogRow(uint8_t row, const char* text);
void WriterFieldSet(WriterField* field, const char* text, uint8_t maximum);
void WriterFieldDraw(WriterField* field, uint8_t row, const char* label, bool focused);
bool WriterFieldKey(WriterField* field, uint16_t key);
bool WriterFieldCharacter(WriterField* field, uint8_t character);
void WriterDialogChoices(const char* title, const char* const* choices, uint16_t count,
                         uint16_t choice);
void WriterDialogList(const char* title, char names[][16], uint16_t count, uint16_t choice);
#endif
