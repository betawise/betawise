#ifndef BRAINWISE_MATH_DEFENSE_H
#define BRAINWISE_MATH_DEFENSE_H
#include "MathExpression.h"
typedef enum {
    BW_ADD,
    BW_SUB,
    BW_MULT,
    BW_DIV,
    BW_FRACTIONS,
    BW_POWERS,
    BW_MIXED,
    BW_TOPICS
} BWTopic;
typedef enum { BW_MENU, BW_PLAY, BW_PAUSE, BW_OVER } BWMode;
#ifndef BW_AS3000
#define BW_AS3000 0
#endif
#define BW_ENEMY_WIDTH 48
#define BW_ENEMY_HEIGHT 24
#define BW_ENEMY_BYTES (BW_ENEMY_WIDTH * (BW_ENEMY_HEIGHT / 8))
#define BW_MAX_ENEMIES 4
#ifndef BW_CACHE_BITMAPS
#define BW_CACHE_BITMAPS 1
#endif
#ifndef BW_DIALOG_CACHE
#define BW_DIALOG_CACHE 0
#endif
#ifndef BW_SCREEN_SPRITES
#define BW_SCREEN_SPRITES 0
#endif
typedef struct {
    char expression[BW_EXPR_LEN], answer[5];
    uint16_t x, width, height;
    uint8_t active; /* 0 empty, 1 live, 2 exploding. */
    uint16_t explosion_ms;
#if BW_DIALOG_CACHE
    uint8_t* bitmap;
#elif BW_CACHE_BITMAPS
    uint8_t bitmap[BW_ENEMY_BYTES];
#endif
} BWEnemy;
typedef struct {
    uint32_t magic, random, score, hits, misses, elapsed, motion, spawn, lock;
    BWEnemy enemies[BW_MAX_ENEMIES];
    char input[5];
    uint8_t mode, topic, difficulty, menu_row, lives, lanes, input_length, beam_lane, activity;
    uint16_t beam_x, beam_ms;
    uint8_t wave, wave_hits, boss; /* 0 facts, 1 shields, 2 core, 3 bonus, 4 wave card. */
    uint16_t boss_ms;
    uint16_t round;
} BWGame;
#define BW_SIDEBAR 54
#define BW_MAGIC 0x42524149UL
extern const char* const bw_topics[BW_TOPICS];
void bw_game_init(BWGame* game, uint32_t seed);
void bw_game_start(BWGame* game);
void bw_game_tick(BWGame* game, uint32_t milliseconds);
void bw_game_char(BWGame* game, char character);
void bw_game_arrow(BWGame* game, int direction);
void bw_game_pause(BWGame* game);
void bw_game_render(const BWGame* game, BWCanvas* canvas);
void bw_game_cache(BWGame* game, uint8_t* storage);
void bw_enemy_effect(const BWEnemy* enemy, BWCanvas* canvas, int x, int y);
bool bw_enemy_render(const BWEnemy* enemy, uint8_t* bitmap);
void bw_enemy_draw(const BWEnemy* enemy, BWCanvas* canvas, int x, int y);
unsigned bw_beam_end(const BWGame* game);
unsigned bw_defense_stage(const BWGame* game);
unsigned bw_motion_period(const BWGame* game);
unsigned bw_spawn_period(const BWGame* game);
unsigned bw_defense_points(const BWGame* game);
unsigned bw_boss_bonus(const BWGame* game);
bool bw_answers_conflict(const char* a, const char* b);
bool bw_generate(BWGame* game, BWEnemy* enemy);
#endif
