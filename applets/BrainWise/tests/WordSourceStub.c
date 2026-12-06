/* Host-only provider fixture. Native acceptance uses the installed original. */
#include "WordGames.h"
#include <string.h>
unsigned test_word_provider;
static const char fixture[] = "happy\0glad\0joyful\0merry\0cheerful\0";
unsigned bw_thesaurus_count(void) {
    return test_word_provider ? 1 : 0;
}

bool bw_thesaurus_heading(unsigned index, char* out) {
    (void)index;
    strcpy(out, "happy");
    return true;
}

bool bw_thesaurus_group(unsigned index, char* out, unsigned capacity, int16_t* count) {
    (void)index;
    if((test_word_provider != 1 && test_word_provider != 4) || capacity < sizeof(fixture))
        return false;
    memcpy(out, fixture, sizeof(fixture));
    *count = 5;
    return true;
}

int bw_thesaurus_match(const char* query, const char* candidate) {
    (void)query;
    const char* fixture_word = fixture;
    while(*fixture_word) {
        if(!strcmp(fixture_word, candidate)) return 1;
        fixture_word += strlen(fixture_word) + 1;
    }
    return test_word_provider == 4 ? -1 : 0;
}
