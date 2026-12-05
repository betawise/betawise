#include "os3k_stdlib.h"
#include "os3k_dialog.h"

/* Firmware-owned RAM access, kept separate from stream I/O dependencies. */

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

void *BorrowForegroundStorage(size_t *capacity) {
    uint8_t length;
    register uint8_t *entry __asm__("a0");
    DialogInit(true, 1, 4, 40);
    DialogAddItem("", 0, ' ', 0, KEY_NONE, (size_t)-1);
    /* Capture secondary A0, not the authoritative D0 string return. Push
     * promoted arguments explicitly; no C pointer-return convention assumed. */
    __asm__ volatile ("move.l %[length],-(%%sp)\n\t"
                      "move.l #1,-(%%sp)\n\t"
                      "jsr (%[getter])\n\t"
                      "addq.l #8,%%sp"
                      : "=a" (entry)
                      : [getter] "a" (DialogGetItemText), [length] "a" (&length)
                      : "d0", "d1", "a1", "cc", "memory");
    uint8_t *storage = entry;
    /* Keep control/exit-key state valid while table bytes contain cache data. */
    DialogInit(true, 1, 4, 40);
    *capacity = 896;
    return storage;
}
