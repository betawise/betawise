#ifndef BETAWRITER_SETTINGS_H
#define BETAWRITER_SETTINGS_H
#include "Documents.h"
/* Native 1C/1D request, not the six-byte on-flash resource header. */
typedef struct {
    uint16_t flags, type, id, length;
    const void* data;
} WriterSettingRequest;
void WriterSettings(Message_e message, WriterSettingRequest* request, uint32_t* reply);
#endif
