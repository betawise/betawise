/* Execute against the original ROM, without display or saved-session state. */
#include "os3k.h"
extern int raw_errno(void) __asm__("_OS3K_errno");
extern int *__errno(void);

int errno_probe(volatile uint32_t *result) {
    int saved = raw_errno();
    int *first = _OS3K_errno_location();
    int status = 0;
    result[1] = (uintptr_t)first;
    result[2] = (uint32_t)saved;
    if (__errno() != first || &errno != first) { status = 1; goto done; }
    for (unsigned i = 0; i < 6; ++i) {
        int value = i == 0 ? 0 : i == 1 ? 12 : i == 2 ? 34 :
                    i == 3 ? -1 : i == 4 ? 0x12345678 : (int)0x80000000u;
        errno = value;
        if (raw_errno() != value || errno != value || *first != value) {
            status = 2 + i; goto done;
        }
        if (_OS3K_errno_location() != first) { status = 8; goto done; }
        ++result[3];
    }
    *first = 73;
    errno += 5;
    if (raw_errno() != 78) { status = 9; goto done; }
    result[4] = raw_errno();
done:
    *first = saved;
    if (raw_errno() != saved) status = 10;
    result[0] = status;
    return status;
}
