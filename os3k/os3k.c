#include "os3k_display_internal.h"

void _OS3K_ClearScreen(void);
void _OS3K_SetCursor(uint8_t, uint8_t, CursorMode_e);
void _OS3K_GetCursorPos(uint8_t*, uint8_t*);

/* Local defaults keep every link target rebasable, including on the native
 * OS3K linker. Optional modules replace these hooks only when extracted for
 * an API they implement. Basic drawing never extracts those modules. */
__attribute__((weak)) void _DisplayProcessMessage(Message_e message, uint32_t* status) {
    (void)message; (void)status;
}
__attribute__((weak)) void _ConsoleReset(void) {}
__attribute__((weak)) void _ConsoleInputReset(void) {}
__attribute__((weak)) bool _DisplayQuery(SysInt_e info, void* output) {
    (void)info; (void)output;
    return false;
}
__attribute__((weak)) void _DisplayClearScreen(void) { _OS3K_ClearScreen(); }
__attribute__((weak)) void _DisplaySetCursor(uint8_t row, uint8_t col, CursorMode_e mode) {
    _OS3K_SetCursor(row, col, mode);
}
__attribute__((weak)) void _DisplayGetCursorPos(uint8_t* row, uint8_t* col) {
    _OS3K_GetCursorPos(row, col);
}

__attribute__((weak)) void BwProcessMessage(Message_e message, uint32_t param, uint32_t* status) {
    _DisplayProcessMessage(message, status);
    if(message == MSG_SETFOCUS) _ConsoleReset();
    ProcessMessage(message, param, status);
}

void ClearScreen(void) { _DisplayClearScreen(); }
void SetCursor(uint8_t row, uint8_t col, CursorMode_e mode) {
    _DisplaySetCursor(row, col, mode);
}
void GetCursorPos(uint8_t* row, uint8_t* col) { _DisplayGetCursorPos(row, col); }

bool CallSysInt(uint32_t unused_zero, SysInt_e info, void* data) {
    if(_DisplayQuery(info, data)) return true;
    return _OS3K_CallSysInt(unused_zero, info, data);
}
