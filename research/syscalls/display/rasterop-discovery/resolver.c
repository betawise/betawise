/* Research prototype: read-only discovery, not linked into the SDK.
 * The caller supplies vector 10's value, *(const uint16_t * const *)0x28.
 * No ROM code is executed here. Supported raster operations remain 1..6.
 */
#include <stdint.h>

#ifndef RASTER_SIGNATURE_WORDS
#define RASTER_SIGNATURE_WORDS 4
#endif
#ifndef RASTER_FIXED_DELTA
#define RASTER_FIXED_DELTA 0
#endif

static int rom_address(uintptr_t address, unsigned bytes)
{
    return !(address & 1) && address - 0x400000u <= 0x400000u - bytes;
}

static int raster_signature(uintptr_t address)
{
    const uint16_t *p = (const uint16_t *)address;
    return rom_address(address, 8)
        && *(const uint32_t *)p == 0x48e71f08u
#if RASTER_SIGNATURE_WORDS == 3
        && p[2] == 0x3e2f;
#else
        && *(const uint32_t *)(p + 2) == 0x3e2f001eu;
#endif
}

uintptr_t find_raster_op(const uint16_t *handler)
{
    const uint32_t *table;
    uintptr_t address;
#if !RASTER_FIXED_DELTA
    const uint16_t *cursor;
    uintptr_t found = 0;
    unsigned i;
#endif

    /* Recognize the complete dispatcher except its table address and the
     * index-mask width (0x03fc or 0x07fc). Do not assume a patched handler.
     */
    if (!rom_address((uintptr_t)handler, 26)
        || *(const uint32_t *)handler != 0x206f0002u
        || *(const uint32_t *)(handler + 2) != 0x30100280u
        || handler[4] != 0 || (handler[5] & 0xfbff) != 0x03fc
        || handler[6] != 0x41f9
        || *(const uint32_t *)(handler + 9) != 0xd1c05c8fu
        || *(const uint32_t *)(handler + 11) != 0x20504ed0u)
        return 0;

    table = *(const uint32_t * const *)(handler + 7);
    if (!rom_address((uintptr_t)table, 20 * 4))
        return 0;
    address = table[19];
    if (address)                         /* Public A04C export. */
        return rom_address(address, 8) ? address : 0;

#if RASTER_FIXED_DELTA
    address = table[18] + 0x642;         /* Layout-dependent comparison. */
    return raster_signature(address) ? address : 0;
#else
    cursor = (const uint16_t *)table[6]; /* Public SetCursorMode target. */
    if (!rom_address((uintptr_t)cursor, 128))
        return 0;
    for (i = 0; i < 63; ++i) {          /* Include word displacement. */
        if (cursor[i] != 0x6100)         /* 68000 BSR.W */
            continue;
        address = (uintptr_t)(cursor + i + 1) + (int16_t)cursor[i + 1];
        if (!raster_signature(address))
            continue;
        if (found && found != address)  /* Never choose an ambiguous hit. */
            return 0;
        found = address;
    }
    return found;
#endif
}
