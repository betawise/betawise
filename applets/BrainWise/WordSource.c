/* Read-only installed English Thesaurus protocol; never copy its dictionary
 * into the applet. Provider initialization belongs to the firmware lifecycle. */
#include "os3k.h"
#include "WordGames.h"
#include <stddef.h>
#include <string.h>
typedef struct {
    uint32_t offset, id;
    int8_t word_class;
    uint8_t padding;
} ThesaurusGroup;
typedef struct {
    int16_t index;
    ThesaurusGroup* entry;
} ThesaurusEnumeration;
typedef struct {
    const ThesaurusGroup* entry;
    char* out;
    int16_t capacity;
    int16_t* count;
    uint8_t delimiter, padding;
} ThesaurusRelatedWords;
typedef struct {
    const char* word;
    int8_t length;
    uint8_t padding;
    ThesaurusGroup* out;
    int16_t capacity;
    int16_t* count;
} ThesaurusLookup;
_Static_assert(sizeof(ThesaurusGroup) == 10, "Thesaurus group ABI");
_Static_assert(sizeof(ThesaurusEnumeration) == 6, "Thesaurus enumeration ABI");
_Static_assert(sizeof(ThesaurusRelatedWords) == 16, "Thesaurus related ABI");
_Static_assert(sizeof(ThesaurusLookup) == 16, "Thesaurus lookup ABI");
typedef struct {
    const ThesaurusGroup* entry;
    char* out;
    int8_t capacity;
    uint8_t padding;
    uint8_t* length;
} ThesaurusHeading;
_Static_assert(sizeof(ThesaurusHeading) == 14, "Thesaurus heading ABI");
static unsigned find_thesaurus_provider(void) {
    uint32_t provider = AppletFindById(0xa017);
    /* Keep compiler-generated word stores and the native name-copy destination
     * even-aligned on the 68000, including its trailing NUL. */
    char name[38] __attribute__((aligned(2))) = {0};
    if(!provider || !AppletGetName(provider, name)) return 0;
    if(strcmp(name, "Thesaurus Small USA") && strcmp(name, "Thesaurus Large USA")) return 0;
    return provider;
}

static bool send_thesaurus_request(unsigned provider, unsigned selector, void* request,
                                   uint32_t* status) {
    *status = 0;
    return AppletSendMessage(provider, (Message_e)selector, (uint32_t)request, status);
}

unsigned bw_thesaurus_count(void) {
    unsigned provider = find_thesaurus_provider();
    uint32_t count;
    return provider && send_thesaurus_request(provider, 2, 0, &count) && count > 0 && count < 32768
               ? count
               : 0;
}

bool bw_thesaurus_group(unsigned index, char* out, unsigned capacity, int16_t* count) {
    unsigned provider = find_thesaurus_provider();
    ThesaurusGroup entry;
    uint32_t status;
    ThesaurusEnumeration request = {(int16_t)index, &entry};
    ThesaurusRelatedWords related = {&entry, out, (int16_t)capacity, count, 0, 0};
    *count = 0;
    if(!provider || index >= 32768 || capacity > 32767) return false;
    if(!send_thesaurus_request(provider, 1, &request, &status) || status != 1) return false;
    return send_thesaurus_request(provider, 5, &related, &status) && status == 1 && *count > 0;
}

bool bw_thesaurus_heading(unsigned index, char* out) {
    unsigned provider = find_thesaurus_provider();
    ThesaurusGroup entry;
    uint32_t status;
    uint8_t length = 0;
    ThesaurusEnumeration request = {(int16_t)index, &entry};
    ThesaurusHeading heading = {&entry, out, 40, 0, &length};
    out[0] = 0;
    if(!provider || index >= 32768 || !send_thesaurus_request(provider, 1, &request, &status) ||
       status != 1 || !send_thesaurus_request(provider, 3, &heading, &status) || status != 1 ||
       length > 40)
        return false;
    for(unsigned character_index = 0; character_index < length; ++character_index)
        if((uint8_t)out[character_index] < 32 || (uint8_t)out[character_index] > 126) {
            out[0] = 0;
            return false;
        }
    out[length] = 0;
    return length != 0;
}

static bool lookup_word_groups(unsigned provider, const char* word, ThesaurusGroup* groups,
                               int16_t* count) {
    unsigned length = strlen(word);
    uint32_t status;
    ThesaurusLookup request = {word, (int8_t)length, 0, groups, 64, count};
    *count = 0;
    return length <= 50 && send_thesaurus_request(provider, 0, &request, &status) && status == 1 &&
           *count >= 0 && *count <= 64;
}

int bw_thesaurus_match(const char* query, const char* candidate) {
    ThesaurusGroup query_groups[64], candidate_groups[64];
    int16_t query_group_count, candidate_group_count;
    unsigned provider = find_thesaurus_provider();
    if(!provider || !lookup_word_groups(provider, query, query_groups, &query_group_count) ||
       !lookup_word_groups(provider, candidate, candidate_groups, &candidate_group_count))
        return -1;
    for(int query_group_index = 0; query_group_index < query_group_count; ++query_group_index)
        for(int candidate_group_index = 0; candidate_group_index < candidate_group_count;
            ++candidate_group_index)
            if(query_groups[query_group_index].offset ==
               candidate_groups[candidate_group_index].offset)
                return 1;
    return 0;
}
