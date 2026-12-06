#ifndef BETAWRITER_PACKED_WORDS_H
#define BETAWRITER_PACKED_WORDS_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#define PACKED_WORD_STORAGE 896
#define PACKED_WORD_LIMIT 50
#define PACKED_WORD_COUNT 128

typedef struct {
    uint16_t count, bits;
    uint8_t data[PACKED_WORD_STORAGE - 4];
} PackedWords;
typedef struct {
    uint16_t ordinal, position;
} PackedWordCursor;
enum PackedWordResult { PACKED_WORD_OK, PACKED_WORD_INVALID, PACKED_WORD_FULL };
/* expected < 0 reads a NUL-terminated newline-separated suggestion list.
 * Otherwise read exactly expected NUL-terminated words within source_capacity.
 * Failure clears the header: callers must never display a partial list. */
int PackedWordsEncode(PackedWords* output, const char* source, size_t source_capacity,
                      int expected);
int PackedWordsRead(const PackedWords* list, unsigned ordinal, char* text, size_t capacity);
/* Reset the cursor when rebuilding a list. Sequential reads retain the next
 * word/bit position; backward reads restart automatically. */
int PackedWordsReadFrom(const PackedWords* list, PackedWordCursor* cursor, unsigned ordinal,
                        char* text, size_t capacity);
#endif
