/* Research only: physical LCD RAM coordinates, valid rectangles, no roll.
 * Hide the cursor before drawing; caller owns display access/scroll wrapping.
 * Modes: 0 clear, 1 set, 2 invert. Black is a set RAM bit.
 * RECT_CAPTURE adds mode 3, packed capture into caller-owned storage.
 * RECT_STIPPLE instead adds mode 3, rectangle-relative checkerboard AND.
 * Feature builds share rectangle_pixels(...,mode,bitmap); only capture uses
 * bitmap. Capture reads the LCD without writing it and clears output padding.
 */
#include <stdint.h>
#if defined(RECT_CAPTURE) && defined(RECT_STIPPLE)
#error "Choose capture or stipple for mode 3"
#endif
#ifndef RECT_CHECK_BOUNDS
#define RECT_CHECK_BOUNDS 1
#endif
#ifdef RECT_TEST
void rect_command(uint16_t side, uint8_t value);
uint8_t rect_read(uint16_t side);
void rect_write(uint16_t side, uint8_t value);
#define COMMAND(v) rect_command(side, (v))
#define READ() rect_read(side)
#define WRITE(v) rect_write(side, (v))
#else
#define COMMAND(v) (port[0] = (v))
#define READ() (port[1])
#define WRITE(v) (port[1] = (v))
#endif
#if defined(RECT_CAPTURE) || defined(RECT_STIPPLE)
void rectangle_pixels(uint16_t x, uint16_t y, uint16_t w, uint16_t h,
                      uint16_t mode, uint8_t *bitmap)
#elif defined(RECT_INVERT_ONLY)
void invert_rectangle(uint16_t x, uint16_t y, uint16_t w, uint16_t h)
#else
void rectangle(uint16_t x, uint16_t y, uint16_t w, uint16_t h, uint16_t mode)
#endif
{
#if RECT_CHECK_BOUNDS
    if (x > 264 || y > 65 || w > 264-x || h > 65-y) return;
#ifndef RECT_INVERT_ONLY
#if defined(RECT_CAPTURE) || defined(RECT_STIPPLE)
    if (mode > 3) return;
#ifdef RECT_CAPTURE
    if (mode == 3 && w && h && !bitmap) return;
#endif
#else
    if (mode > 2) return;
#endif
#endif
#endif
#ifdef RECT_CAPTURE
    uint16_t origin_y = y;
#elif defined(RECT_STIPPLE)
    (void)bitmap;
    uint16_t origin_x = x, origin_y = y;
#endif
    while (h) {
        uint16_t rows = 8 - (y & 7);
        if (rows > h) rows = h;
        uint8_t mask = ((1u << rows) - 1) << (y & 7);
#ifndef RECT_INVERT_ONLY
        uint8_t keep = mode == 2 ? 255 : (uint8_t)~mask;
        uint8_t flip = mode == 0 ? 0 : mask;
#endif
#ifdef RECT_CAPTURE
        uint16_t shift = (y-origin_y) & 7;
#endif
        uint16_t column = x, remaining = w;
        while (remaining) {
            uint16_t side = column >= 132;
            uint16_t local = side ? column-132 : column;
            uint16_t count = 132-local;
            if (count > remaining) count = remaining;
#ifndef RECT_TEST
            volatile uint8_t *port = (volatile uint8_t *)(side ? 0x1000000ul : 0x1008000ul);
#endif
            COMMAND(0xb0 | (y >> 3));
            COMMAND(0x10 | (local >> 4));
            COMMAND(local & 15);
#ifdef RECT_CAPTURE
            if (mode == 3) (void)READ(); /* Prime normal sequential reads. */
            else
#endif
            COMMAND(0xe0); /* Read/modify/write: reads hold, writes advance. */
            remaining -= count;
            column += count;
#ifdef RECT_CAPTURE
            uint16_t offset = ((y-origin_y) >> 3) * w + column-count-x;
            uint8_t *output = bitmap;
            if (mode == 3) output += offset;
#endif
#ifdef RECT_STIPPLE
            uint16_t stipple_x = column-count-origin_x;
#endif
            do {
#ifdef RECT_CAPTURE
                if (mode == 3) {
                    uint8_t value = (READ() & mask) >> (y & 7);
                    if (shift) *output |= value << shift;
                    else *output = value;
                    if (shift + rows > 8) output[w] = value >> (8-shift);
                    ++output;
                } else {
#endif
                (void)READ(); /* Dummy read required after each data write. */
                uint8_t old = READ();
#ifdef RECT_INVERT_ONLY
                WRITE(old ^ mask);
#else
#ifdef RECT_STIPPLE
                if (mode == 3) {
                    /* Same rectangle-relative checkerboard as BibleWise. */
                    uint8_t pattern = ((stipple_x++ + origin_y) & 1) ? 0x55 : 0xaa;
                    WRITE(old & (pattern | (uint8_t)~mask));
                } else
#endif
                WRITE((old & keep) ^ flip);
#endif
#ifdef RECT_CAPTURE
                }
#endif
            } while (--count);
#ifdef RECT_CAPTURE
            if (mode != 3)
#endif
            COMMAND(0xee);
        }
        y += rows;
        h -= rows;
    }
}
