#ifndef BRAINWISE_PIXELS_H
#define BRAINWISE_PIXELS_H
#include <stdint.h>
#include <stdbool.h>
#define BW_WIDTH 264
#define BW_HEIGHT 64
/* Native DrawBitmap band packing: bit zero is the top of each eight rows. */
/* A bounded bitmap view, not an owned screen buffer. Origin lets the same
 * painter render a sprite, sidebar region, or one screen band on the stack. */
typedef struct {
 uint8_t *bits;
 uint16_t width,height;
 int16_t x,y;
} BWCanvas;
void bw_canvas(BWCanvas *c,uint8_t *bits,unsigned w,unsigned h,int x,int y);
void bw_clear(BWCanvas *c);
void bw_pixel(BWCanvas *c, int x, int y);
void bw_line(BWCanvas *c, int x, int y, int w);
void bw_rect(BWCanvas *c, int x, int y, int w, int h);
void bw_text(BWCanvas *c, int x, int y, const char *s, unsigned scale);
void bw_ui_text(BWCanvas *c,int x,int y,const char *s);
void bw_small_text(BWCanvas *c,int x,int y,const char *s);
void bw_parenthesis(BWCanvas *c,int x,int y,unsigned h,bool closing,unsigned small);
void bw_heart(BWCanvas *c,int x,int y);
void bw_glyph(BWCanvas *c, int x, int y, char ch, unsigned small);
void bw_uint(char *out, uint32_t n);
void bw_erase(BWCanvas *c,int x,int y,int w,int h);
void bw_invert(BWCanvas *c,int x,int y,int w,int h);
void bw_bitmap(BWCanvas *c,int x,int y,unsigned w,unsigned h,const uint8_t *bits);
#endif
