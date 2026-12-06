#ifndef BRAINWISE_PIXELS_H
#define BRAINWISE_PIXELS_H
#include <stdint.h>
#include <stdbool.h>
#define BW_WIDTH 264
#define BW_HEIGHT 64
/* Native DrawBitmap band packing: bit zero is the top of each eight rows. */
/* A bounded bitmap view, not an owned screen buffer. Origin lets the same
 * painter render a sprite, sidebar region, or one borrowed screen band. */
typedef struct {
    uint8_t* bits;
    uint16_t width, height;
    int16_t x, y;
} BWCanvas;
/* 0..575: activity cache; 576..631 cache key; 632..895: drawing band. */
void bw_render_bind(uint8_t* storage);
uint8_t* bw_render_scratch(void);
/* Readback backend only: regular sprites have no persistent cache there. */
uint8_t* bw_render_payload_scratch(void);
void bw_boss_cache_reset(void);
uint8_t* bw_boss_cache_begin(const char* key, unsigned frame, bool* build);
void bw_boss_cache_expand(unsigned width, unsigned height, unsigned scale);
void bw_canvas(BWCanvas* canvas, uint8_t* bits, unsigned width, unsigned height, int x, int y);
void bw_clear(BWCanvas* canvas);
void bw_pixel(BWCanvas* canvas, int x, int y);
void bw_line(BWCanvas* canvas, int x, int y, int width);
void bw_rect(BWCanvas* canvas, int x, int y, int width, int height);
void bw_text(BWCanvas* canvas, int x, int y, const char* text, unsigned scale);
void bw_ui_text(BWCanvas* canvas, int x, int y, const char* text);
void bw_small_text(BWCanvas* canvas, int x, int y, const char* text);
void bw_parenthesis(BWCanvas* canvas, int x, int y, unsigned height, bool closing, unsigned small);
void bw_heart(BWCanvas* canvas, int x, int y);
void bw_glyph(BWCanvas* canvas, int x, int y, char character, unsigned small);
void bw_uint(char* out, uint32_t value);
void bw_erase(BWCanvas* canvas, int x, int y, int width, int height);
void bw_invert(BWCanvas* canvas, int x, int y, int width, int height);
void bw_bitmap(BWCanvas* canvas, int x, int y, unsigned width, unsigned height,
               const uint8_t* bits);
void bw_boss_art(BWCanvas* canvas);
void bw_boss_title(BWCanvas* canvas, const char* title);
void bw_boss_timer(BWCanvas* canvas, unsigned remaining, unsigned total);
void bw_boss_beam(BWCanvas* canvas, int y, int end);
void bw_wave_card(BWCanvas* canvas, unsigned wave, const char* group, bool paused);
#endif
