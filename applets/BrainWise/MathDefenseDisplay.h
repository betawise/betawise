#ifndef BRAINWISE_MATH_DEFENSE_DISPLAY_H
#define BRAINWISE_MATH_DEFENSE_DISPLAY_H
#include "MathDefense.h"

typedef struct {
    uint16_t x, y, width, height;
    uint8_t active, effect;
} BWBox;
typedef struct {
    BWBox previous[BW_MAX_ENEMIES];
    uint32_t score;
    char input[5];
    uint8_t initialized, mode, lanes, lives, locked, beam_lane, beam_active;
    uint16_t beam_x;
    uint8_t boss;
} BWView;

void bw_view_reset(BWView* view);
void bw_view_draw(BWView* view, const BWGame* game, bool force);
/* Supplied by the native applet, or the host LCD test double. Coordinates
 * are already clipped to the 264x64 play surface. Blits replace white too. */
void bw_lcd_bitmap(unsigned x, unsigned y, unsigned width, unsigned height, const uint8_t* bits);
void bw_lcd_clear(unsigned x, unsigned y, unsigned width, unsigned height);
void bw_lcd_capture(unsigned x, unsigned y, unsigned width, unsigned height, uint8_t* bits);
#endif
