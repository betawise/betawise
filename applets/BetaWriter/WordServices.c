#include "WordServices.h"
#include <stddef.h>
#include <string.h>

typedef struct {
    uint32_t length;
    const char* input;
    uint32_t capacity, written;
    void* output;
} SpellRequest;
typedef struct {
    const char* word;
    int8_t length;
    uint8_t padding;
    ThesaurusGroup* entries;
    int16_t capacity;
    int16_t* count;
} GroupRequest;
typedef struct {
    const ThesaurusGroup* entry;
    char* buffer;
    int16_t capacity;
    int16_t* count;
    uint8_t delimiter, padding;
} RelatedRequest;
typedef struct {
    const ThesaurusGroup* entry;
    char* buffer;
    int8_t capacity;
    uint8_t padding;
    uint8_t* length;
} HeadwordRequest;
_Static_assert(sizeof(SpellRequest) == 20, "SpellCheck request ABI");
_Static_assert(sizeof(ThesaurusGroup) == 10, "Thesaurus entry ABI");
_Static_assert(sizeof(GroupRequest) == 16, "Thesaurus lookup ABI");
_Static_assert(sizeof(RelatedRequest) == 16, "Thesaurus related words ABI");
_Static_assert(sizeof(HeadwordRequest) == 14, "Thesaurus headword ABI");

int WordServiceFind(uint16_t identity, uint32_t* provider) {
    *provider = AppletFindById(identity);
    if(!*provider) return 1;
    return AppletGetDisableMask(*provider) ? 2 : 0;
}
static int Send(uint32_t provider, unsigned selector, void* request, uint32_t* status) {
    *status = UINT32_MAX;
    return AppletSendMessage(provider, (Message_e)selector, (uint32_t)request, status)
               ? 0
               : TEXT_ERROR_FILE;
}
int WordServiceSpell(uint32_t provider, unsigned selector, const char* word, uint8_t* result) {
    /* The vendor service switches native file folders, which may open/grow its
     * user dictionary. Refuse the ROM's destructive low-memory fallback. */
    if(FileGetFreeSpace() < WRITER_CREATE_HEADROOM) return TEXT_ERROR_NO_SPACE;
    uint32_t status;
    SpellRequest request = {strlen(word), word, 1, 0, result};
    int error = Send(provider, selector, &request, &status);
    return error ? error : status || request.written != 1 ? TEXT_ERROR_INVALID_TEXT : 0;
}
int WordServiceSuggestions(uint32_t provider, const char* word, char* buffer, uint32_t capacity) {
    if(FileGetFreeSpace() < WRITER_CREATE_HEADROOM) return TEXT_ERROR_NO_SPACE;
    const char* borrowed = NULL;
    SpellRequest request = {strlen(word), word, sizeof(borrowed), 0, &borrowed};
    uint32_t status, used = 0;
    int error = Send(provider, MSG_SPELLCHECK_SUGGEST, &request, &status);
    if(error) return error;
    if(status || request.written != 4 || !borrowed) return TEXT_ERROR_INVALID_TEXT;
    /* The provider owns this list and can replace it on the next query. Copy
     * before returning to editing or invoking another dictionary operation. */
    while(used + 1 < capacity && borrowed[used]) {
        buffer[used] = borrowed[used];
        ++used;
    }
    buffer[used] = 0;
    return borrowed[used] ? WRITER_ERROR_WORD_LIST_SIZE : 0;
}
int WordServiceGroups(uint32_t provider, const char* word, ThesaurusGroup* groups, int16_t* count) {
    char normalized[WORD_LIMIT + 1];
    uint32_t length = strlen(word);
    if(length > WORD_LIMIT) return TEXT_ERROR_INVALID_TEXT;
    for(uint32_t index = 0; index <= length; ++index)
        normalized[index] = tolower((uint8_t)word[index]);
    GroupRequest request = {normalized, length, 0, groups, WORD_GROUP_LIMIT, count};
    uint32_t status;
    *count = 0;
    int error = Send(provider, MSG_THESAURUS_FIND_GROUPS, &request, &status);
    return error                                                    ? error
           : status != 1 || *count < 0 || *count > WORD_GROUP_LIMIT ? TEXT_ERROR_INVALID_TEXT
                                                                    : 0;
}
int WordServiceHeadword(uint32_t provider, const ThesaurusGroup* group, char* word) {
    uint8_t length = 0;
    HeadwordRequest request = {group, word, WORD_LIMIT, 0, &length};
    uint32_t status;
    int error = Send(provider, MSG_THESAURUS_GET_HEADWORD, &request, &status);
    if(error || status != 1 || length > WORD_LIMIT) return error ? error : TEXT_ERROR_INVALID_TEXT;
    word[length] = 0;
    return 0;
}
int WordServiceRelated(uint32_t provider, const ThesaurusGroup* group, char* buffer,
                       uint16_t capacity, int16_t* count) {
    if(!capacity || capacity > INT16_MAX) return TEXT_ERROR_INVALID_TEXT;
    RelatedRequest request = {group, buffer, capacity, count, 0, 0};
    uint32_t status;
    *count = 0;
    int error = Send(provider, MSG_THESAURUS_GET_RELATED_WORDS, &request, &status);
    return error                       ? error
           : status == 0               ? WRITER_ERROR_WORD_LIST_SIZE
           : status != 1 || *count < 0 ? TEXT_ERROR_INVALID_TEXT
                                       : 0;
}
int WordServiceAntonym(uint32_t provider, const ThesaurusGroup* source, ThesaurusGroup* result) {
    struct {
        const ThesaurusGroup* source;
        ThesaurusGroup* result;
    } request = {source, result};
    uint32_t status;
    int error = Send(provider, MSG_THESAURUS_GET_ANTONYM_GROUP, &request, &status);
    return error ? -error : status == 1;
}
