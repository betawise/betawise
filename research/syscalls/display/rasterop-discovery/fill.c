/* Size/behavior experiment only. Valid, on-screen rectangles; no clipping. */
#include <stdint.h>
#include <stdbool.h>

void DrawBitmap(uint16_t x, uint16_t y, uint16_t w, uint16_t h,
                const uint8_t *bitmap);

#ifndef FILL_STRIP_WIDTH
#define FILL_STRIP_WIDTH 32
#endif
#ifndef FILL_STACK
static const uint8_t white_pixels[FILL_STRIP_WIDTH] = {0};
static const uint8_t black_pixels[FILL_STRIP_WIDTH] = {
    [0 ... FILL_STRIP_WIDTH - 1] = 0xff
};

#endif

void fill_rectangle_bitmap(uint16_t x, uint16_t y, uint16_t width,
                           uint16_t height, bool black)
{
#ifdef FILL_STACK
    uint8_t bits[FILL_STRIP_WIDTH];
    for (uint16_t i = 0; i < FILL_STRIP_WIDTH; ++i) bits[i] = black ? 255 : 0;
#else
    const uint8_t *bits = black ? black_pixels : white_pixels;
#endif
    while (height) {
        uint16_t rows = height > 8 ? 8 : height;
        uint16_t remaining = width, column = x;
        while (remaining) {
            uint16_t columns = remaining > FILL_STRIP_WIDTH ? FILL_STRIP_WIDTH : remaining;
            DrawBitmap(column, y, columns, rows, bits);
            column += columns;
            remaining -= columns;
        }
        y += rows;
        height -= rows;
    }
}
