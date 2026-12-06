#ifndef _OS3K_DISPLAY_INTERNAL_H_
#define _OS3K_DISPLAY_INTERNAL_H_

#include "os3k.h"

bool _OS3K_CallSysInt(uint32_t unused_zero, SysInt_e info, void* data);
/* Neo-only private cursor address embedded in SetCursor; integer result in D0. */
uintptr_t _OS3K_GetBitmapCursorAddress(void);

void _DisplayClearScreen(void);
void _DisplaySetCursor(uint8_t row, uint8_t col, CursorMode_e mode);
void _DisplayGetCursorPos(uint8_t* row, uint8_t* col);
void _DisplayProcessMessage(Message_e message, uint32_t* status);
bool _DisplayQuery(SysInt_e info, void* output);
int _DisplayPutChar(int c);
void _DisplayGetSize(uint8_t* rows, uint8_t* cols);
/* After focus, use the LCD origin for applets that manage their own panes. */
void _DisplayUseUnpaddedOrigin(void);
void _ConsoleInputReset(void);
int _ConsoleGetChar(void);

#endif
