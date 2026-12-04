#ifndef BETAWRITER_NATIVE_EDITOR_H
#define BETAWRITER_NATIVE_EDITOR_H
#include "Documents.h"
int NativeEditorRefresh(TextEditor_t* editor);
int NativeEditorHandleMessage(TextEditor_t* editor, uint32_t message, uint32_t parameter,
                              uint32_t event_context, int32_t* status);
#endif
