#include "os3k_stdlib.h"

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
