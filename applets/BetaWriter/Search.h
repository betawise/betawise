#ifndef BETAWRITER_SEARCH_H
#define BETAWRITER_SEARCH_H
#include "Dialogs.h"
typedef struct {
    char query[WRITER_FIELD_LIMIT + 1], replacement[WRITER_FIELD_LIMIT + 1];
    uint32_t match_start, match_end, replacements;
    uint16_t file_id;
    uint8_t case_sensitive, whole_words, have_query, have_match, bulk_active;
} WriterSearch;
extern WriterSearch g_search;
int32_t SearchFindNext(bool wrap, bool from_start);
int32_t SearchReplaceMatch(void);
void SearchBeginAll(void);
void SearchKeepAwake(void);
int32_t SearchStepAll(void);
void SearchCancel(void);
#endif
