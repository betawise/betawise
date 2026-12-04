#ifndef BETAWRITER_EDITOR_FEATURES_H
#define BETAWRITER_EDITOR_FEATURES_H
#include "Documents.h"
void EditorFeaturesReset(void);
int32_t EditorFeaturesReplaceSelection(const uint8_t* bytes, uint32_t length);
int32_t EditorFeaturesRestyle(void);
bool EditorFeaturesHandle(Message_e message, uint32_t parameter, int32_t* status);
#endif
