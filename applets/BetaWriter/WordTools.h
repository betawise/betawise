#ifndef BETAWRITER_WORD_TOOLS_H
#define BETAWRITER_WORD_TOOLS_H
#include "Documents.h"
bool WordToolsActive(void);
void WordToolsCancel(void);
void WordToolsInvalidateCache(void);
void WordToolsStartSpelling(uint16_t modifiers);
void WordToolsStartThesaurus(void);
void WordToolsDraw(void);
int WordToolsHandle(uint32_t message, uint32_t parameter);
#endif
