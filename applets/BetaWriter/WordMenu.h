#ifndef BETAWRITER_WORD_MENU_H
#define BETAWRITER_WORD_MENU_H
#include "Dialogs.h"

#define WORD_MENU_TEXT_BYTES 80

typedef struct {
    FontHeader_t* font;
    uint8_t rows, columns;
} WriterWordMenu;
typedef int (*WriterWordMenuRead)(unsigned index, char text[WORD_MENU_TEXT_BYTES]);
void WriterWordMenuBegin(WriterWordMenu* menu, const char* title, const char* footer);
void WriterWordMenuRow(const WriterWordMenu* menu, unsigned row, const char* text);
void WriterWordMenuField(const WriterWordMenu* menu, WriterField* field, const char* label);
int WriterWordMenuChoices(WriterWordMenu* menu, unsigned count, unsigned choice,
                          WriterWordMenuRead read);
#endif
