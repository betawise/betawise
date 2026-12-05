#include "os3k_display_internal.h"

/* The inspected dispatchers leave A0 pointing to the getter's code.
 * Capture it explicitly, independently of the C pointer-return ABI. Keep
 * the A-line in its separate stub: the dispatcher returns to its caller. */
extern void _OS3K_errno(void);

int *_OS3K_errno_location(void) {
    register const uint16_t *entry __asm__("a0");
    __asm__ volatile ("jsr (%1)"
                      : "=a" (entry)
                      : "a" (_OS3K_errno)
                      : "d0", "d1", "a1", "cc", "memory");
    uintptr_t cell = ((uint32_t)entry[1] << 16) | entry[2];
    return (int *)cell;
}

/* Newlib headers use this pointer API. Keep it on the same firmware cell. */
extern int *__errno(void) __attribute__((alias("_OS3K_errno_location")));

bool FormatInt32(int32_t value, uint32_t radix, char* buffer) {
    if(radix < 10 || radix > 36) {
        return false;
    }
    _OS3K_FormatInt32(value, radix, buffer);
    return true;
}

int getchar(void) { return _ConsoleGetChar(); }

int fputc(int c, FILE* stream) {
    if(stream != stdout) {
        return _OS3K_fputc(c, stream);
    }
    return _ConsolePutChar(c);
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
