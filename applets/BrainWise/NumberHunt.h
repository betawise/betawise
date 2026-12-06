#ifndef BRAINWISE_NUMBER_HUNT_H
#define BRAINWISE_NUMBER_HUNT_H
#include "MathDefense.h"
enum {
    BW_HUNT_COLS = BW_AS3000 ? 4 : 6,
    BW_HUNT_ROWS = 3,
    BW_HUNT_CELLS = BW_HUNT_COLS * BW_HUNT_ROWS
};
typedef struct {
    char expression[24];
    uint16_t answer;
    uint8_t width, height;
} BWHuntCell;
typedef struct {
    BWHuntCell* cells;
    uint32_t seed, eaten;
    uint16_t target;
    uint8_t cursor, round;
    uint16_t hop_ms, chomp_ms;
    uint8_t origin, facing, chomp_cell, feedback;
} BWHunt;
void bw_hunt_cache(BWHunt* hunt, const BWGame* game, uint8_t* storage);
void bw_hunt_start(BWHunt* hunt, BWGame* game, uint8_t* storage);
void bw_hunt_move(BWHunt* hunt, const BWGame* game, int dx, int dy);
void bw_hunt_tick(BWHunt* hunt, BWGame* game, uint32_t milliseconds);
void bw_hunt_collect(BWHunt* hunt, BWGame* game);
void bw_hunt_render(const BWHunt* hunt, const BWGame* game, BWCanvas* canvas);
void bw_hunt_draw(const BWHunt* hunt, const BWGame* game);
#endif
