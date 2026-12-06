#include "MathDefense.h"
#include "PracticeMenu.h"
#include <string.h>
const char* const bw_topics[BW_TOPICS] = {"Addition",  "Subtraction", "Multiplication", "Division",
                                          "Fractions", "Powers",      "Mixed"};
static uint32_t next_random_number(BWGame* game, unsigned upper_bound) {
    uint32_t random_state = game->random;
    random_state ^= random_state << 13;
    random_state ^= random_state >> 17;
    random_state ^= random_state << 5;
    game->random = random_state;
    return random_state % upper_bound;
}

static void append_text(char* out, const char* text) {
    while(*out)
        ++out;
    while((*out++ = *text++)) {
    }
}

static void append_number(char* out, uint32_t value) {
    char text[12];
    bw_uint(text, value);
    append_text(out, text);
}

static void format_binary_expression(char* text, unsigned left_operand, char operation,
                                     unsigned right_operand) {
    char operator_text[2] = {operation, 0};
    text[0] = 0;
    append_number(text, left_operand);
    append_text(text, operator_text);
    append_number(text, right_operand);
}

unsigned bw_defense_stage(const BWGame* game) {
    return game->wave > 8 ? 8 : game->wave;
}

unsigned bw_motion_period(const BWGame* game) {
    unsigned base = game->difficulty == 0 ? 180 : game->difficulty == 1 ? 120 : 80;
    return base - base * bw_defense_stage(game) / 16;
}

unsigned bw_spawn_period(const BWGame* game) {
    return 3000 - 200 * bw_defense_stage(game);
}

unsigned bw_defense_points(const BWGame* game) {
    return 10 * (game->difficulty + 1) + 5 * bw_defense_stage(game);
}

unsigned bw_boss_bonus(const BWGame* game) {
    return 100 * (game->difficulty + 1) * (bw_defense_stage(game) + 1);
}

bool bw_answers_conflict(const char* first_answer, const char* second_answer) {
    while(*first_answer && *second_answer) {
        if(*first_answer++ != *second_answer++) return false;
    }
    return true;
}

bool bw_generate(BWGame* game, BWEnemy* enemy) {
    BWMath math;
    uint32_t answer;
    unsigned first_operand, second_operand, divisor, quotient, topic = game->topic,
                                                               level = game->difficulty;
    if(topic == BW_MIXED && level == 2 && next_random_number(game, 3) == 0) {
        first_operand = 2 + next_random_number(game, 3);
        second_operand = 2 + next_random_number(game, 4);
        if(next_random_number(game, 2)) {
            format_binary_expression(enemy->expression, first_operand, '^', second_operand);
            append_text(enemy->expression, "*");
            append_number(enemy->expression, first_operand);
            append_text(enemy->expression, "^-");
            append_number(enemy->expression, 1 + next_random_number(game, second_operand - 1));
        } else {
            format_binary_expression(enemy->expression, 1, '/', first_operand);
            append_text(enemy->expression, "*");
            append_number(enemy->expression, first_operand);
            append_text(enemy->expression, "^");
            append_number(enemy->expression, second_operand);
        }
        goto validate;
    }
    if(topic == BW_MIXED) topic = next_random_number(game, 6);
    first_operand = 1 + next_random_number(game, level == 0 ? 9 : level == 1 ? 12 : 99);
    second_operand = 1 + next_random_number(game, level == 0 ? 9 : level == 1 ? 12 : 99);
    switch(topic) {
    case BW_ADD:
        format_binary_expression(enemy->expression, first_operand, '+', second_operand);
        break;
    case BW_SUB:
        format_binary_expression(
            enemy->expression, first_operand > second_operand ? first_operand : second_operand, '-',
            first_operand > second_operand ? second_operand : first_operand);
        break;
    case BW_MULT:
        if(level == 2) {
            first_operand = 2 + next_random_number(game, 19);
            second_operand = 2 + next_random_number(game, 19);
        }
        format_binary_expression(enemy->expression, first_operand, '*', second_operand);
        break;
    case BW_DIV:
        format_binary_expression(enemy->expression, first_operand * second_operand, '/',
                                 second_operand);
        break;
    case BW_FRACTIONS:
        divisor = 2 + next_random_number(game, level == 0 ? 6 : level == 1 ? 7 : 11);
        quotient = 1 + next_random_number(game, 9);
        if(level == 0)
            format_binary_expression(enemy->expression, quotient * divisor, '/', divisor);
        else if(level == 1) {
            first_operand = 1 + next_random_number(game, divisor - 1);
            format_binary_expression(enemy->expression, first_operand, '/', divisor);
            append_text(enemy->expression, "+");
            append_number(enemy->expression, quotient * divisor - first_operand);
            append_text(enemy->expression, "/");
            append_number(enemy->expression, divisor);
        } else {
            first_operand = 1 + next_random_number(game, divisor - 1);
            format_binary_expression(enemy->expression, first_operand, '/', divisor);
            append_text(enemy->expression, "*");
            append_number(enemy->expression, divisor * quotient);
        }
        break;
    case BW_POWERS: {
        unsigned mode = level == 2 ? next_random_number(game, 4) : 0, max_exp = 1;
        uint32_t value;
        if(mode < 2) {
            first_operand = 2 + next_random_number(game, level == 0 ? 8 : level == 1 ? 11 : 15);
            value = first_operand;
            while(max_exp < (level == 0   ? 4
                             : level == 1 ? 6
                                          : 12) &&
                  value <= 9999 / first_operand) {
                value *= first_operand;
                ++max_exp;
            }
            second_operand = 2 + next_random_number(game, max_exp - 1);
            format_binary_expression(enemy->expression, first_operand, '^', second_operand);
        } else if(mode == 2) {
            first_operand = 2 + next_random_number(game, 2);
            format_binary_expression(enemy->expression, first_operand, '^', 2);
            append_text(enemy->expression, "^");
            append_number(enemy->expression, 2 + next_random_number(game, 2));
        } else {
            first_operand = 2 + next_random_number(game, 8);
            value = first_operand;
            while(max_exp < 12 && value <= 9999 / first_operand) {
                value *= first_operand;
                ++max_exp;
            }
            second_operand = max_exp >= 6 ? 2 + next_random_number(game, 2) : 2;
            divisor = 2 + next_random_number(game, max_exp / second_operand - 1);
            enemy->expression[0] = '(';
            enemy->expression[1] = 0;
            append_number(enemy->expression, first_operand);
            append_text(enemy->expression, "^");
            append_number(enemy->expression, second_operand);
            append_text(enemy->expression, ")^");
            append_number(enemy->expression, divisor);
        }
        break;
    }
    default:
        return false;
    }
validate:
    if(!bw_parse(&math, enemy->expression) || !bw_answer(&math, &answer)) return false;
    enemy->width = math.nodes[math.root].width;
    enemy->height = math.nodes[math.root].ascent + math.nodes[math.root].descent;
    if(enemy->width > BW_ENEMY_WIDTH || enemy->height > BW_ENEMY_HEIGHT ||
       enemy->height > 64 / game->lanes - 2)
        return false;
#if BW_CACHE_BITMAPS || BW_DIALOG_CACHE
#if BW_DIALOG_CACHE
    if(enemy->bitmap)
#endif
    {
        BWCanvas canvas;
        bw_canvas(&canvas, enemy->bitmap, enemy->width, enemy->height, 0, 0);
        bw_clear(&canvas);
        bw_math_draw(&math, &canvas, 0, 0);
    }
#endif
    bw_uint(enemy->answer, answer);
    return true;
}

bool bw_enemy_render(const BWEnemy* enemy, uint8_t* bits) {
    BWMath math;
    BWCanvas canvas;
    if(!bw_math_layout(&math, enemy->expression)) return false;
    bw_canvas(&canvas, bits, enemy->width, enemy->height, 0, 0);
    bw_clear(&canvas);
    bw_math_draw(&math, &canvas, 0, 0);
    return true;
}

void bw_game_cache(BWGame* game, uint8_t* storage) {
#if BW_DIALOG_CACHE
    unsigned enemy_index;
    for(enemy_index = 0; enemy_index < BW_MAX_ENEMIES; ++enemy_index) {
        BWEnemy* enemy = &game->enemies[enemy_index];
        enemy->bitmap = storage ? storage + enemy_index * BW_ENEMY_BYTES : 0;
        if(enemy->bitmap && enemy->active) bw_enemy_render(enemy, enemy->bitmap);
    }
#else
    (void)game;
    (void)storage;
#endif
}

void bw_enemy_effect(const BWEnemy* enemy, BWCanvas* canvas, int x, int y) {
    unsigned pixel_x, pixel_y, phase;
    if(enemy->active != 2) return;
    phase = (320 - enemy->explosion_ms) / 80;
    for(pixel_y = 0; pixel_y < enemy->height; ++pixel_y)
        for(pixel_x = 0; pixel_x < enemy->width; ++pixel_x) {
            int dx = 2 * (int)pixel_x + 1 - enemy->width,
                row_offset = 2 * (int)pixel_y + 1 - enemy->height;
            unsigned ax = dx < 0 ? -dx : dx, ay = row_offset < 0 ? -row_offset : row_offset;
            bool on =
                phase == 0 ||
                (phase == 1 &&
                 ax + ay <= (enemy->width > enemy->height ? enemy->width : enemy->height) / 2) ||
                (phase == 2 && (ax <= 1 || ay <= 1 || (ax > ay ? ax - ay : ay - ax) <= 1)) ||
                (phase == 3 && ((pixel_x * 3 + pixel_y * 5) & 7) == 0);
            if(on) bw_invert(canvas, x + pixel_x, y + pixel_y, 1, 1);
        }
}

void bw_enemy_draw(const BWEnemy* enemy, BWCanvas* canvas, int x, int y) {
#if BW_CACHE_BITMAPS || BW_DIALOG_CACHE
    bw_bitmap(canvas, x, y, enemy->width, enemy->height, enemy->bitmap);
#else
    BWMath math;
    if(x + enemy->width <= canvas->x || x >= canvas->x + canvas->width ||
       y + enemy->height <= canvas->y || y >= canvas->y + canvas->height)
        return;
    if(bw_math_layout(&math, enemy->expression)) bw_math_draw(&math, canvas, x, y);
#endif
}

unsigned bw_beam_end(const BWGame* game) {
    unsigned end = game->beam_x;
    if(game->beam_lane < game->lanes && game->enemies[game->beam_lane].active &&
       game->enemies[game->beam_lane].x < end)
        end = game->enemies[game->beam_lane].x;
    return end;
}

static bool spawn_enemy(BWGame* game, unsigned lane) {
    BWEnemy candidate = {0};
    unsigned attempt, other_lane;
    bool conflict;
#if BW_DIALOG_CACHE
    candidate.bitmap = game->enemies[lane].bitmap;
#endif
    for(attempt = 0; attempt < 128; ++attempt) {
        if(!bw_generate(game, &candidate)) continue;
        conflict = false;
        for(other_lane = 0; other_lane < game->lanes; ++other_lane)
            if(game->enemies[other_lane].active == 1 &&
               bw_answers_conflict(candidate.answer, game->enemies[other_lane].answer))
                conflict = true;
        /* Do not turn a partially entered answer into a different auto-zap target. */
        if(game->input_length && bw_answers_conflict(candidate.answer, game->input))
            conflict = true;
        if(conflict) continue;
        candidate.x = BW_WIDTH - candidate.width - 1;
        candidate.active = 1;
        game->enemies[lane] = candidate;
        return true;
    }
    return false; /* A crowded small answer domain retries later, never violates targeting. */
}

static void spawn_in_random_lane(BWGame* game) {
    unsigned free[BW_MAX_ENEMIES], count = 0;
    for(unsigned enemy_index = 0; enemy_index < game->lanes; ++enemy_index)
        if(!game->enemies[enemy_index].active) free[count++] = enemy_index;
    if(count) spawn_enemy(game, free[next_random_number(game, count)]);
}

void bw_game_init(BWGame* game, uint32_t seed) {
    memset(game, 0, sizeof(*game));
    game->magic = BW_MAGIC;
    game->random = seed ? seed : 1;
    game->lanes = 3;
    game->menu_row = BW_MENU_TOPIC;
}

static void start_wave(BWGame* game) {
    game->boss = 0;
    game->boss_ms = 0;
    game->wave_hits = 0;
    game->lanes = BW_AS3000 ? 3 : game->topic >= BW_DIV ? 3 : 4;
    game->motion = game->spawn = game->lock = 0;
    game->beam_ms = 0;
    game->input_length = 0;
    game->input[0] = 0;
    for(unsigned enemy_index = 0; enemy_index < BW_MAX_ENEMIES; ++enemy_index)
        game->enemies[enemy_index].active = 0;
    spawn_in_random_lane(game);
}

static void start_shield_boss(BWGame* game) {
    game->boss = 1;
    game->boss_ms = 20000;
    game->lanes = 2;
    game->beam_ms = 0;
    game->lock = 0;
    game->input_length = 0;
    game->input[0] = 0;
    for(unsigned enemy_index = 0; enemy_index < BW_MAX_ENEMIES; ++enemy_index)
        game->enemies[enemy_index].active = 0;
    for(unsigned enemy_index = 0; enemy_index < 2; ++enemy_index) {
        spawn_enemy(game, enemy_index);
        game->enemies[enemy_index].x = 96;
    }
}

static void start_boss_core(BWGame* game) {
    BWEnemy* enemy = &game->enemies[0];
    game->boss = 2;
    game->boss_ms = 20000;
    game->lanes = 1;
    game->beam_ms = 0;
    game->lock = 0;
    game->input_length = 0;
    game->input[0] = 0;
    for(unsigned enemy_index = 0; enemy_index < BW_MAX_ENEMIES; ++enemy_index)
        game->enemies[enemy_index].active = 0;
    /* Longer facts stay inside the chosen operand domain. Other topics keep
     * their selected grammar and show a physically larger final expression. */
    for(unsigned attempt = 0; attempt < 64; ++attempt) {
        if(!bw_generate(game, enemy)) continue;
        if(game->topic <= BW_MULT) {
            BWMath math;
            uint32_t answer;
            char text[BW_EXPR_LEN];
            unsigned cap = game->difficulty == 0    ? 9
                           : game->difficulty == 1  ? 12
                           : game->topic == BW_MULT ? 20
                                                    : 99;
            unsigned first_operand = 1 + next_random_number(game, cap),
                     second_operand = 1 + next_random_number(game, cap),
                     third_operand = 1 + next_random_number(game, cap);
            char operation = game->topic == BW_ADD   ? '+'
                             : game->topic == BW_SUB ? '-'
                                                     : '*',
                 tail[2] = {operation, 0};
            if(game->topic == BW_SUB) {
                second_operand = next_random_number(game, first_operand + 1);
                third_operand = next_random_number(game, first_operand - second_operand + 1);
            }
            format_binary_expression(text, first_operand, operation, second_operand);
            append_text(text, tail);
            append_number(text, third_operand);
            if(!bw_parse(&math, text) || !bw_answer(&math, &answer)) continue;
            unsigned width = math.nodes[math.root].width,
                     height = math.nodes[math.root].ascent + math.nodes[math.root].descent;
            if(width > BW_ENEMY_WIDTH || height > BW_ENEMY_HEIGHT) continue;
            strcpy(enemy->expression, text);
            bw_uint(enemy->answer, answer);
            enemy->width = width;
            enemy->height = height;
#if BW_CACHE_BITMAPS || BW_DIALOG_CACHE
            if(!bw_enemy_render(enemy, enemy->bitmap)) continue;
#endif
        }
        enemy->active = 1;
        enemy->x = 68;
        return;
    }
    /* Bounded retry exhaustion keeps a valid same-level ordinary question. */
    spawn_enemy(game, 0);
    enemy->x = 68;
}

void bw_game_start(BWGame* game) {
    game->mode = BW_PLAY;
    game->lives = 3;
    game->score = game->hits = game->misses = 0;
    game->elapsed = 0;
    game->wave = 0;
    game->round = 1;
    start_wave(game);
}

static void check_typed_answer(BWGame* game) {
    unsigned enemy_index, input_length = game->input_length;
    bool prefix = false;
    if(!input_length) return;
    for(enemy_index = 0; enemy_index < game->lanes; ++enemy_index) {
        BWEnemy* enemy = &game->enemies[enemy_index];
        if(enemy->active != 1) continue;
        if(!strcmp(game->input, enemy->answer)) {
            game->score += bw_defense_points(game);
            ++game->hits;
            game->beam_lane = enemy_index;
            game->beam_x = enemy->x;
            game->beam_ms = 160;
            enemy->active = BW_AS3000 ? 0 : 2;
            enemy->explosion_ms = BW_AS3000 ? 0 : 320;
            game->input[0] = 0;
            game->input_length = 0;
            if(game->boss == 2) {
                game->score += bw_boss_bonus(game);
                game->boss = 3;
                game->boss_ms = 800;
            } else if(!game->boss && ++game->wave_hits == 10)
                start_shield_boss(game);
            return;
        }
        if(!strncmp(game->input, enemy->answer, input_length)) prefix = true;
    }
    if(!prefix) {
        ++game->misses;
        game->lock = 550;
        game->input_length = 0;
        game->input[0] = 0;
    }
}

void bw_game_tick(BWGame* game, uint32_t milliseconds) {
    unsigned enemy_index, steps, period;
    if(game->mode != BW_PLAY) return;
    /* Callers pause across suspension; a delayed event cannot cause a time jump. */
    if(game->boss == 4) {
        if(milliseconds > 2000) milliseconds = 2000;
    } else if(milliseconds > 250)
        milliseconds = 250;
    game->elapsed += milliseconds;
    game->lock = game->lock > milliseconds ? game->lock - milliseconds : 0;
    game->beam_ms = game->beam_ms > milliseconds ? game->beam_ms - milliseconds : 0;
    if(game->boss) {
        for(enemy_index = 0; enemy_index < game->lanes; ++enemy_index)
            if(game->enemies[enemy_index].active == 2) {
                BWEnemy* enemy = &game->enemies[enemy_index];
                enemy->explosion_ms =
                    enemy->explosion_ms > milliseconds ? enemy->explosion_ms - milliseconds : 0;
                if(!enemy->explosion_ms) enemy->active = 0;
            }
        game->boss_ms = game->boss_ms > milliseconds ? game->boss_ms - milliseconds : 0;
        if(game->boss == 3) {
            if(!game->boss_ms) {
                if(game->wave < 8) ++game->wave;
                if(game->round < 65535) ++game->round;
                game->boss = 4;
                game->boss_ms = 1500;
            }
            return;
        }
        if(game->boss == 4) {
            if(!game->boss_ms) start_wave(game);
            return;
        }
        if(!game->boss_ms) {
            if(!--game->lives) {
                game->mode = BW_OVER;
                game->input[0] = 0;
                game->input_length = 0;
            } else
                start_shield_boss(game);
            return;
        }
        if(game->boss == 1 && !game->enemies[0].active && !game->enemies[1].active)
            start_boss_core(game);
        return;
    }
    period = bw_motion_period(game);
    game->motion += milliseconds;
    steps = game->motion / period;
    game->motion %= period;
    for(enemy_index = 0; enemy_index < game->lanes; ++enemy_index)
        if(game->enemies[enemy_index].active == 2) {
            BWEnemy* enemy = &game->enemies[enemy_index];
            enemy->explosion_ms =
                enemy->explosion_ms > milliseconds ? enemy->explosion_ms - milliseconds : 0;
            if(!enemy->explosion_ms) enemy->active = 0;
        }
    for(enemy_index = 0; enemy_index < game->lanes; ++enemy_index)
        if(game->enemies[enemy_index].active == 1) {
            if(game->enemies[enemy_index].x <= BW_SIDEBAR + 8 + steps) {
                game->enemies[enemy_index].active = 0;
                if(game->lives) --game->lives;
                if(!game->lives) {
                    game->mode = BW_OVER;
                    game->input_length = 0;
                    game->input[0] = 0;
                    return;
                }
            } else
                game->enemies[enemy_index].x -= steps;
        }
    game->spawn += milliseconds;
    if(game->spawn >= bw_spawn_period(game)) {
        game->spawn = 0;
        spawn_in_random_lane(game);
    }
    /* If an enemy carrying an input prefix reached the base, discard that input. */
    if(game->input_length) {
        bool prefix = false;
        for(enemy_index = 0; enemy_index < game->lanes; ++enemy_index)
            if(game->enemies[enemy_index].active == 1 &&
               !strncmp(game->input, game->enemies[enemy_index].answer, game->input_length))
                prefix = true;
        if(!prefix) {
            game->input_length = 0;
            game->input[0] = 0;
        }
    }
}

void bw_game_arrow(BWGame* game, int direction) {
    unsigned selection;
    if(game->mode != BW_MENU) return;
    if(game->menu_row == BW_MENU_GAME) {
        selection = game->activity;
        if(direction < 0 && selection)
            game->activity = selection - 1;
        else if(direction > 0 && selection + 1 < BW_ACTIVITY_COUNT)
            game->activity = selection + 1;
        if((game->activity == BW_ACTIVITY_WORD_HUNT || selection < BW_ACTIVITY_WORD_DEFENSE) &&
           game->activity >= BW_ACTIVITY_WORD_DEFENSE && game->topic > 1)
            game->topic = 0;
    } else if(game->menu_row == BW_MENU_TOPIC) {
        selection = game->topic;
        if(direction < 0 && selection)
            game->topic = selection - 1;
        else if(direction > 0 &&
                selection + 1 < (game->activity == BW_ACTIVITY_WORD_HUNT ? 2 : BW_TOPICS))
            game->topic = selection + 1;
    } else {
        selection = game->difficulty;
        if(direction < 0 && selection)
            game->difficulty = selection - 1;
        else if(direction > 0 && selection < 2)
            game->difficulty = selection + 1;
    }
}

void bw_game_pause(BWGame* game) {
    if(game->mode == BW_PLAY) game->mode = BW_PAUSE;
}

void bw_game_char(BWGame* game, char character) {
    if(character == 27) {
        if(game->mode == BW_PLAY)
            game->mode = BW_PAUSE;
        else if(game->mode == BW_PAUSE || game->mode == BW_OVER)
            game->mode = BW_MENU;
        return;
    }
    if(game->mode == BW_MENU) {
        if(character == '\r' || character == '\n')
            bw_game_start(game);
        else if(character == '\t')
            bw_practice_tab(game);
        return;
    }
    if(game->mode == BW_PAUSE) {
        if(character == ' ' || character == '\r' || character == '\n') game->mode = BW_PLAY;
        return;
    }
    if(game->mode == BW_OVER) {
        if(character == '\r' || character == '\n') bw_game_start(game);
        return;
    }
    if(game->boss == 4) {
        if(character == '\r' || character == '\n' || character == ' ') start_wave(game);
        return;
    }
    if(character == ' ') {
        game->mode = BW_PAUSE;
        return;
    }
    if(character == '\b') {
        if(game->input_length) game->input[--game->input_length] = 0;
        return;
    }
    if(game->lock) return;
    if(character >= '0' && character <= '9' && game->input_length < 4) {
        game->input[game->input_length++] = character;
        game->input[game->input_length] = 0;
        check_typed_answer(game);
    }
}

static void draw_boss(const BWGame* game, BWCanvas* canvas) {
    char text[12];
    /* A carrier behind the shield connectors; all artwork is procedural. */
    bw_boss_art(canvas);
    if(game->boss == 1) {
        for(unsigned enemy_index = 0; enemy_index < 2; ++enemy_index) {
            const BWEnemy* enemy = &game->enemies[enemy_index];
            int top = enemy_index * 32;
            bw_line(canvas, 186, top + 16, 34);
            if(enemy->active) {
                bw_rect(canvas, 96, top + 1, 90, 29);
                int x = 96 + (90 - enemy->width) / 2, y = top + 1 + (29 - enemy->height) / 2;
                bw_enemy_draw(enemy, canvas, x, y);
                bw_enemy_effect(enemy, canvas, x, y);
            }
        }
    } else {
        const BWEnemy* enemy = &game->enemies[0];
        if(enemy->active) {
            bool cache_missing;
            unsigned frame = enemy->active == 2 ? 1 + (320 - enemy->explosion_ms) / 80 : 0;
            uint8_t* bitmap = bw_boss_cache_begin(enemy->expression, frame, &cache_missing);
            if(cache_missing) {
                BWCanvas fact;
                bw_enemy_render(enemy, bitmap);
                bw_canvas(&fact, bitmap, enemy->width, enemy->height, 0, 0);
                bw_enemy_effect(enemy, &fact, 0, 0);
                bw_boss_cache_expand(enemy->width, enemy->height, 2);
            }
            int x = 68 + (140 - 2 * enemy->width) / 2, y = 12 + (48 - 2 * enemy->height) / 2;
            bw_bitmap(canvas, x, y, 2 * enemy->width, 2 * enemy->height, bitmap);
        }
        bw_boss_title(canvas, game->boss == 3 ? "Bonus" : "Core");
        if(game->boss == 3) {
            bw_uint(text, bw_boss_bonus(game));
            bw_ui_text(canvas, 116, 1, text);
        }
    }
    if(game->boss != 3) bw_boss_timer(canvas, game->boss_ms, 20000);
    if(game->beam_ms) {
        unsigned y = game->beam_lane * (64 / game->lanes) + 32 / game->lanes;
        bw_boss_beam(canvas, y, bw_beam_end(game));
    }
}

void bw_game_render(const BWGame* game, BWCanvas* canvas) {
    char text[12];
    unsigned enemy_index, y, lane_height;
    bw_clear(canvas);
    if(game->mode == BW_MENU) {
        bw_practice_menu(game, canvas);
        return;
    }
    if(game->boss == 4) {
        bw_wave_card(canvas, game->round, bw_topics[game->topic], game->mode == BW_PAUSE);
        return;
    }

    for(enemy_index = 0; enemy_index < 64; ++enemy_index)
        bw_pixel(canvas, BW_SIDEBAR - 1, enemy_index);
    bw_ui_text(canvas, 1, 1, "Defender");
    for(enemy_index = 0; enemy_index < game->lives; ++enemy_index)
        bw_heart(canvas, 4 + enemy_index * 16, 14);
    bw_ui_text(canvas, 1, 25, "Score");
    bw_uint(text, game->score);
    bw_ui_text(canvas, 3, 35, text);
    bw_ui_text(canvas, 1, 45, "Answer");
    bw_rect(canvas, 0, 53, 52, 11);
    bw_ui_text(canvas, 3, 55, game->lock ? "WAIT" : game->input_length ? game->input : "_");
    if(game->lock) bw_invert(canvas, 0, 56, 52, 8);
    if(game->boss)
        draw_boss(game, canvas);
    else {
        for(enemy_index = 0; enemy_index < game->lanes; ++enemy_index) {
            lane_height = 64 / game->lanes;
            y = enemy_index * lane_height + lane_height / 2;
            bw_rect(canvas, BW_SIDEBAR + 1, y - 3, 4, 7);
            if(game->enemies[enemy_index].active) {
                int top = enemy_index * lane_height +
                          (lane_height - game->enemies[enemy_index].height) / 2;
                bw_enemy_draw(&game->enemies[enemy_index], canvas, game->enemies[enemy_index].x,
                              top);
                bw_enemy_effect(&game->enemies[enemy_index], canvas, game->enemies[enemy_index].x,
                                top);
            }
        }
        if(game->beam_ms)
            for(int row_offset = -1; row_offset <= 1; ++row_offset)
                bw_line(canvas, BW_SIDEBAR + 6,
                        (game->beam_lane * (64 / game->lanes)) + (64 / game->lanes) / 2 +
                            row_offset,
                        bw_beam_end(game) - BW_SIDEBAR - 6);
    }
    if(game->mode == BW_PAUSE || game->mode == BW_OVER) {
        /* Opaque modal panel, without disturbing the retained game state. */
        bw_erase(canvas, 76, 14, 181, 37);
        bw_rect(canvas, 76, 14, 181, 37);
        bw_ui_text(canvas, 82, 18, game->mode == BW_PAUSE ? "PAUSED" : "BASE LOST");
        bw_ui_text(canvas, 82, 30, game->mode == BW_PAUSE ? "SPACE RESUME" : "ENTER RETRY");
        bw_ui_text(canvas, 82, 41, "ESC PRACTICE MENU");
    }
}
