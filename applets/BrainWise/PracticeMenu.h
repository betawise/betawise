#ifndef BRAINWISE_PRACTICE_MENU_H
#define BRAINWISE_PRACTICE_MENU_H
#include "MathDefense.h"
#include "os3k_display.h"
typedef enum { BW_ACTIVITY_DEFENSE, BW_ACTIVITY_HUNT, BW_ACTIVITY_COUNT } BWActivity;
enum { BW_MENU_GAME, BW_MENU_TOPIC, BW_MENU_LEVEL, BW_MENU_START, BW_MENU_ROWS };
void bw_practice_font(const FontHeader_t *font);
void bw_practice_move(BWGame *game,int direction);
void bw_practice_tab(BWGame *game);
void bw_practice_menu(const BWGame *game,BWCanvas *canvas);
#endif
