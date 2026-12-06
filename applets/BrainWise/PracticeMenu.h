#ifndef BRAINWISE_PRACTICE_MENU_H
#define BRAINWISE_PRACTICE_MENU_H
#include "MathDefense.h"
#include "os3k_display.h"
typedef enum {
    BW_ACTIVITY_DEFENSE,
    BW_ACTIVITY_HUNT,
    BW_ACTIVITY_WORD_DEFENSE,
    BW_ACTIVITY_WORD_HUNT,
    BW_ACTIVITY_COUNT
} BWActivity;
const char* bw_activity_name(unsigned activity);
const char* bw_practice_name(const BWGame* game);
enum { BW_MENU_GAME, BW_MENU_TOPIC, BW_MENU_LEVEL, BW_MENU_ROWS };
void bw_practice_font(const FontHeader_t* font);
void bw_practice_title_font(const FontHeader_t* font);
void bw_practice_move(BWGame* game, int direction);
void bw_practice_tab(BWGame* game);
void bw_practice_menu(const BWGame* game, BWCanvas* canvas);
#endif
