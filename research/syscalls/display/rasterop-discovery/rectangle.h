#ifndef RESEARCH_RECTANGLE_H
#define RESEARCH_RECTANGLE_H
#include <stdint.h>
/* Valid physical RAM rectangles only; no scrolling or cursor management. */
enum { RECT_CLEAR, RECT_SET, RECT_INVERT };
#if defined(RECT_CAPTURE) || defined(RECT_STIPPLE)
/* Mode 3 captures packed pixels, or stipples in a RECT_STIPPLE build. */
void rectangle_pixels(uint16_t x,uint16_t y,uint16_t w,uint16_t h,uint16_t mode,uint8_t *bitmap);
#elif defined(RECT_INVERT_ONLY)
void invert_rectangle(uint16_t x,uint16_t y,uint16_t w,uint16_t h);
#else
void rectangle(uint16_t x,uint16_t y,uint16_t w,uint16_t h,uint16_t mode);
static inline void clear_rectangle(uint16_t x,uint16_t y,uint16_t w,uint16_t h) { rectangle(x,y,w,h,RECT_CLEAR); }
static inline void set_rectangle(uint16_t x,uint16_t y,uint16_t w,uint16_t h) { rectangle(x,y,w,h,RECT_SET); }
static inline void invert_rectangle(uint16_t x,uint16_t y,uint16_t w,uint16_t h) { rectangle(x,y,w,h,RECT_INVERT); }
#endif
#endif
