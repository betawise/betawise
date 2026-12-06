#include "PackedWords.h"

static const uint8_t alphabet[] = "\0abcdefghijklmnopqrstuvwxyz -'.";
_Static_assert(sizeof(PackedWords) == PACKED_WORD_STORAGE, "Borrowed word cache layout");

static bool WriteBits(PackedWords* output, unsigned value, unsigned count) {
    if(output->bits + count > sizeof(output->data) * 8) return false;
    while(count) {
        unsigned bit = output->bits, available = 8 - (bit & 7);
        unsigned take = count < available ? count : available;
        if(!(bit & 7)) output->data[bit >> 3] = 0;
        count -= take;
        output->data[bit >> 3] |= ((value >> count) & ((1u << take) - 1)) << (available - take);
        output->bits += take;
    }
    return true;
}
static bool WriteByte(PackedWords* output, uint8_t value) {
    for(unsigned code = 0; code < 31; ++code)
        if(alphabet[code] == value) return WriteBits(output, code, 5);
    return WriteBits(output, 31, 5) && WriteBits(output, value, 8);
}
int PackedWordsEncode(PackedWords* output, const char* source, size_t source_capacity,
                      int expected) {
    unsigned length = 0;
    int error = PACKED_WORD_INVALID;
    output->count = output->bits = 0;
    if(expected > PACKED_WORD_COUNT || expected < -1) return error;
    if(!expected) return PACKED_WORD_OK;
    for(size_t offset = 0; offset < source_capacity; ++offset) {
        uint8_t value = (uint8_t)source[offset];
        if(!value && expected < 0 && !length) return PACKED_WORD_OK;
        bool separator = !value || (expected < 0 && value == '\n');
        if(separator) {
            if(!length || output->count == PACKED_WORD_COUNT) break;
            if(!WriteByte(output, 0)) {
                error = PACKED_WORD_FULL;
                break;
            }
            ++output->count;
            length = 0;
            if(expected >= 0 ? output->count == (unsigned)expected : !value) return PACKED_WORD_OK;
        } else {
            if(++length > PACKED_WORD_LIMIT) break;
            if(!WriteByte(output, value)) {
                error = PACKED_WORD_FULL;
                break;
            }
        }
    }
    output->count = output->bits = 0;
    return error;
}
static bool ReadBits(const PackedWords* list, unsigned* position, unsigned count, unsigned* value) {
    if(list->bits > sizeof(list->data) * 8 || *position + count > list->bits) return false;
    *value = 0;
    while(count) {
        unsigned bit = *position, available = 8 - (bit & 7);
        unsigned take = count < available ? count : available;
        *value =
            (*value << take) | ((list->data[bit >> 3] >> (available - take)) & ((1u << take) - 1));
        *position += take;
        count -= take;
    }
    return true;
}
int PackedWordsReadFrom(const PackedWords* list, PackedWordCursor* cursor, unsigned ordinal,
                        char* text, size_t capacity) {
    if(ordinal < cursor->ordinal) cursor->ordinal = cursor->position = 0;
    unsigned position = cursor->position, length = 0;
    if(!capacity) return PACKED_WORD_INVALID;
    text[0] = 0;
    if(list->count > PACKED_WORD_COUNT || ordinal >= list->count) return PACKED_WORD_INVALID;
    for(unsigned word = cursor->ordinal; word <= ordinal;) {
        unsigned code, value;
        if(!ReadBits(list, &position, 5, &code)) break;
        if(code == 31) {
            if(!ReadBits(list, &position, 8, &value)) break;
        } else
            value = alphabet[code];
        if(!value) {
            if(word == ordinal) {
                text[length] = 0;
                cursor->ordinal = word + 1;
                cursor->position = position;
                return PACKED_WORD_OK;
            }
            ++word;
            length = 0;
        } else {
            if(++length > PACKED_WORD_LIMIT) break;
            if(word == ordinal) {
                if(length >= capacity) break;
                text[length - 1] = value;
            }
        }
    }
    text[0] = 0;
    cursor->ordinal = cursor->position = 0;
    return PACKED_WORD_INVALID;
}
int PackedWordsRead(const PackedWords* list, unsigned ordinal, char* text, size_t capacity) {
    PackedWordCursor cursor = {0, 0};
    return PackedWordsReadFrom(list, &cursor, ordinal, text, capacity);
}
