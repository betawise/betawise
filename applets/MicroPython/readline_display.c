#include "os3k.h"

/* Readline gives character counts, which can span several physical rows.
 * The console's backspace handles row boundaries and pending right-edge wrap.
 * Erase exactly the old tail, then return to its start, rather than erasing
 * just the current row or moving a horizontally clamped VT100 cursor.
 */
void mp_hal_move_cursor_back(unsigned int count) {
    while(count--) putchar('\b');
}

void mp_hal_erase_line_from_cursor(unsigned int count) {
    unsigned int remaining = count;
    while(remaining--) putchar(' ');
    mp_hal_move_cursor_back(count);
}
