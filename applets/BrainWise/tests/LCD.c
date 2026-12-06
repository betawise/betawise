/* Host-only LCD model. Production has no full-screen RAM allocation. */
#include "MathDefenseDisplay.h"
#include <assert.h>
#include <string.h>
uint8_t test_panel[BW_WIDTH * 8];
uint32_t test_blits, test_clears, test_pixels;
void bw_lcd_bitmap(unsigned x, unsigned y, unsigned w, unsigned h, const uint8_t* bits) {
    unsigned pixel_x, pixel_y;
    assert(w && h && x + w <= BW_WIDTH && y + h <= BW_HEIGHT);
    ++test_blits;
    test_pixels += w * h;
    for(pixel_y = 0; pixel_y < h; ++pixel_y)
        for(pixel_x = 0; pixel_x < w; ++pixel_x) {
            unsigned dst = ((y + pixel_y) / 8) * BW_WIDTH + x + pixel_x;
            uint8_t bit = 1u << ((y + pixel_y) & 7);
            if(bits[(pixel_y / 8) * w + pixel_x] & (1u << (pixel_y & 7)))
                test_panel[dst] |= bit;
            else
                test_panel[dst] &= ~bit;
        }
}

void bw_lcd_clear(unsigned x, unsigned y, unsigned w, unsigned h) {
    uint8_t zero[BW_WIDTH] = {0};
    ++test_clears;
    while(h) {
        unsigned rows = h > 8 ? 8 : h;
        bw_lcd_bitmap(x, y, w, rows, zero);
        y += rows;
        h -= rows;
    }
}

void bw_lcd_capture(unsigned x, unsigned y, unsigned w, unsigned h, uint8_t* bits) {
    unsigned pixel_x, pixel_y;
    assert(w && h && x + w <= BW_WIDTH && y + h <= BW_HEIGHT);
    memset(bits, 0, w * ((h + 7) / 8));
    for(pixel_y = 0; pixel_y < h; ++pixel_y)
        for(pixel_x = 0; pixel_x < w; ++pixel_x)
            if(test_panel[((y + pixel_y) / 8) * BW_WIDTH + x + pixel_x] &
               (1u << ((y + pixel_y) & 7)))
                bits[(pixel_y / 8) * w + pixel_x] |= 1u << (pixel_y & 7);
}
