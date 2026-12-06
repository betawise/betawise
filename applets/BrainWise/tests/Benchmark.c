/* Test-only packaged-app benchmark; excluded from normal release builds. */
#include "MathDefenseDisplay.h"
#include <string.h>
BWGame bench_game;
static BWView bench_view;
#define MARKER (*(volatile uint16_t*)0x3f100)
#define ITERATION (*(volatile uint16_t*)0x3f104)
void bw_benchmark(unsigned scenario, unsigned repeats) {
    static const char* const expressions[3][4] = {{"7*8", "12+9", "99-37", "8*9"},
                                                  {"8/10*20", "3/4*8", "1/3*9", ""},
                                                  {"2^(3^2)", "(2^3)^2", "3^4", ""}};
    unsigned scenario_kind = scenario / 2, movement_step = scenario % 2 + 1, lane, iteration;
    BWMath math;
    bw_game_init(&bench_game, 1);
    bw_view_reset(&bench_view);
    bench_game.mode = BW_PLAY;
    bench_game.lives = 3;
    bench_game.lanes = scenario_kind ? 3 : 4;
    for(lane = 0; lane < bench_game.lanes; ++lane) {
        BWEnemy* enemy = &bench_game.enemies[lane];
        uint32_t answer;
        strcpy(enemy->expression, expressions[scenario_kind][lane]);
        if(!bw_parse(&math, enemy->expression) || !bw_answer(&math, &answer)) {
            MARKER = 0xffff;
            return;
        }
        enemy->width = math.nodes[math.root].width;
        enemy->height = math.nodes[math.root].ascent + math.nodes[math.root].descent;
        bw_uint(enemy->answer, answer);
        enemy->x = BW_WIDTH - enemy->width - 1;
        enemy->active = 1;
#if BW_CACHE_BITMAPS
        {
            BWCanvas canvas;
            bw_canvas(&canvas, enemy->bitmap, enemy->width, enemy->height, 0, 0);
            bw_clear(&canvas);
            bw_math_draw(&math, &canvas, 0, 0);
        }
#endif
    }
    bw_view_draw(&bench_view, &bench_game, true);
    for(iteration = 0; iteration < repeats; ++iteration) {
        for(lane = 0; lane < bench_game.lanes; ++lane)
            bench_game.enemies[lane].x -= movement_step;
        ITERATION = iteration;
        MARKER = 0x10;
        bw_view_draw(&bench_view, &bench_game, false);
        MARKER = 0x11;
    }
    MARKER = 2;
}
