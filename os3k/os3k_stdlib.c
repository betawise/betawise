#include "os3k_display_internal.h"

int fputc(int c, FILE* stream) {
    if(stream != stdout) {
        return _OS3K_fputc(c, stream);
    }
    return _DisplayPutChar(c);
}

int fputs(const char* str, FILE* stream) {
    char c;
    int res;
    while((c = *str++)) {
        res = fputc((uint8_t)c, stream);
        if(res < 0) {
            return res;
        }
    }
    return 0;
}

int putchar(int c) {
    return fputc(c, stdout);
}

int puts(const char* str) {
    return fputs(str, stdout);
}
