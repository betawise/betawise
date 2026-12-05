#ifndef BETAWRITER_FONT_MENU_H
#define BETAWRITER_FONT_MENU_H
#include "Documents.h"
bool FontMenuOpen(void);
void FontMenuClose(void);
void FontMenuDraw(void);
int32_t FontMenuHandle(uint32_t message, uint32_t parameter, bool* closed);
int32_t FontMenuApply(TextEditor_t* editor);
#endif
