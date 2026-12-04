#ifndef BETAWRITER_EDITING_H
#define BETAWRITER_EDITING_H
#include "EditorInternal.h"
/* Assistance transforms an input character or supplies a continued list
 * prefix. Negative results report errors; positive results describe an edit. */
int EditingSmartCharacter(uint32_t* character);
int EditingListEnter(uint8_t* prefix, uint32_t* prefix_length);
#endif
