#include "os3k.h"

bool FormatInt32(int32_t value, uint32_t radix, char* buffer) {
    if(radix < 10 || radix > 36) {
        return false;
    }
    _OS3K_FormatInt32(value, radix, buffer);
    return true;
}
