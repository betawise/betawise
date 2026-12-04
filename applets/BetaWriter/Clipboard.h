#ifndef BETAWRITER_CLIPBOARD_H
#define BETAWRITER_CLIPBOARD_H
#include "EditorInternal.h"
/* Copy/Cut output is encoded on entry and plain source on return. */
int ClipboardCopyPlain(void);
bool ClipboardPreviewActive(void);
int ClipboardRestore(void);
int ClipboardStagePreview(void);
int ClipboardReplaceControls(uint32_t position, uint32_t removed, const uint8_t* bytes,
                             uint32_t length);
#endif
