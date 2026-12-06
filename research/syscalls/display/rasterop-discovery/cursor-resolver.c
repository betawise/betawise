/* Research only. Read-only decoding of reviewed Neo SetCursor/A-line forms.
 * Return zero if firmware/field layout is unrecognized. No version table.
 */
#include <stdint.h>

static inline int rom_address(uintptr_t address, unsigned bytes)
{
    return !(address & 1) && address - 0x400000u <= 0x400000u - bytes;
}

static inline __attribute__((always_inline)) uintptr_t decode_cursor(const uint16_t *code)
{
    uintptr_t cursor;
    if (!rom_address((uintptr_t)code, 98)
        || *(const uint32_t *)code != 0x48e72318u /* save D2,D6,D7,A3,A4 */
        || code[2] != 0x267c                    /* movea.l #cursor,a3 */
        || *(const uint32_t *)(code+5) != 0x1c2f001bu
        || *(const uint32_t *)(code+7) != 0x1e2f001fu
        || code[9] != 0x2853)                   /* movea.l (a3),a4: font */
        return 0;
    cursor = *(const uint32_t *)(code+3);
    if ((cursor & 1) || cursor - 0x100u > 0x80000u - 16u - 0x100u)
        return 0;
    /* Verify the fields our renderer writes, not only the embedded pointer. */
    if (code[34] != 0x33c0 || *(const uint32_t *)(code+35) != cursor+10
        || code[46] != 0x33c0 || *(const uint32_t *)(code+47) != cursor+12)
        return 0;
    return cursor;
}

uintptr_t cursor_from_set_cursor(const uint16_t *code)
{
    return decode_cursor(code);
}

uintptr_t cursor_from_handler(const uint16_t *handler)
{
    const uint32_t *table;
    if (!rom_address((uintptr_t)handler, 26)
        || *(const uint32_t *)handler != 0x206f0002u
        || *(const uint32_t *)(handler+2) != 0x30100280u
        || handler[4] != 0 || (handler[5] & 0xfbff) != 0x03fc
        || handler[6] != 0x41f9
        || *(const uint32_t *)(handler+9) != 0xd1c05c8fu
        || *(const uint32_t *)(handler+11) != 0x20504ed0u)
        return 0;
    table = *(const uint32_t * const *)(handler+7);
    if (!rom_address((uintptr_t)table, 8))
        return 0;
    return decode_cursor((const uint16_t *)(uintptr_t)table[1]);
}
