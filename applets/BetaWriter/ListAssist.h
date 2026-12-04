#ifndef BETAWRITER_LIST_ASSIST_H
#define BETAWRITER_LIST_ASSIST_H
#include "EditorInternal.h"
typedef struct {
    uint32_t length;
    uint8_t kind;
} ListPrefix;
ListPrefix ListAssistDescribe(const TextView* view, uint32_t line_start);
#endif
