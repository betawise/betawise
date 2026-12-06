#ifndef BETAWRITER_WORD_SERVICES_H
#define BETAWRITER_WORD_SERVICES_H
#include "Documents.h"
#define WORD_LIMIT 50
#define WORD_GROUP_LIMIT 64
#ifndef WRITER_WORD_RESULT_BYTES
#define WRITER_WORD_RESULT_BYTES 1024
#endif
#define WORD_RESULT_BYTES WRITER_WORD_RESULT_BYTES
#define WORD_CHOICE_LIMIT 128

typedef struct {
    uint32_t offset, headword;
    int8_t word_class;
    uint8_t padding;
} ThesaurusGroup;
int WordServiceFind(uint16_t identity, uint32_t* provider);
int WordServiceSpell(uint32_t provider, unsigned selector, const char* word, uint8_t* result);
int WordServiceSuggestions(uint32_t provider, const char* word, char* buffer, uint32_t capacity);
int WordServiceGroups(uint32_t provider, const char* word, ThesaurusGroup* groups, int16_t* count);
int WordServiceHeadword(uint32_t provider, const ThesaurusGroup* group, char* word);
int WordServiceRelated(uint32_t provider, const ThesaurusGroup* group, char* buffer,
                       uint16_t capacity, int16_t* count);
int WordServiceAntonym(uint32_t provider, const ThesaurusGroup* source, ThesaurusGroup* result);
#endif
