#include "NumberHunt.h"
#include "MathDefenseDisplay.h"
#include <string.h>

static uint32_t next_seed(uint32_t seed) {
    seed ^= seed << 13;
    seed ^= seed >> 17;
    seed ^= seed << 5;
    return seed ? seed : 1;
}
typedef struct {
    uint16_t answer;
    char text[12];
} PowerForm;
static const PowerForm power_forms[] = {
    {16, "2^4"},       {16, "4^2"},       {16, "2^2^2"},    {16, "(2^2)^2"},  {64, "2^6"},
    {64, "4^3"},       {64, "8^2"},       {64, "(2^3)^2"},  {64, "(2^2)^3"},  {81, "3^4"},
    {81, "9^2"},       {81, "3^2^2"},     {81, "(3^2)^2"},  {256, "2^8"},     {256, "4^4"},
    {256, "16^2"},     {256, "2^2^3"},    {256, "4^2^2"},   {256, "(2^2)^4"}, {256, "(2^4)^2"},
    {625, "5^4"},      {625, "25^2"},     {625, "5^2^2"},   {625, "(5^2)^2"}, {729, "3^6"},
    {729, "9^3"},      {729, "27^2"},     {729, "(3^3)^2"}, {729, "(3^2)^3"}, {4096, "2^12"},
    {4096, "4^6"},     {4096, "8^4"},     {4096, "16^3"},   {4096, "64^2"},   {4096, "(2^2)^6"},
    {4096, "(2^3)^4"}, {4096, "(2^4)^3"}, {512, "2^9"},     {512, "8^3"},     {512, "2^3^2"},
    {512, "(2^3)^3"},  {4, "2^2"},        {8, "2^3"},       {9, "3^2"},       {27, "3^3"},
    {25, "5^2"},       {125, "5^3"},      {36, "6^2"},      {216, "6^3"},     {1296, "6^4"},
    {49, "7^2"},       {343, "7^3"},      {2401, "7^4"},    {6561, "9^4"},    {32, "2^5"},
    {100, "10^2"},     {121, "11^2"},     {144, "12^2"},
};
static bool store_cell(BWHuntCell* cell, const char* text) {
    BWMath math;
    uint32_t answer;
    if(strlen(text) >= sizeof(cell->expression) || (BW_AS3000 && strlen(text) > 7) ||
       !bw_parse(&math, text) || !bw_answer(&math, &answer))
        return false;
    unsigned width = math.nodes[math.root].width,
             height = math.nodes[math.root].ascent + math.nodes[math.root].descent;
    if(width > 33 || height > 19) return false;
    strcpy(cell->expression, text);
    cell->answer = answer;
    cell->width = width;
    cell->height = height;
    return true;
}

static bool board_contains_expression(const BWHunt* hunt, unsigned count, const char* text) {
    for(unsigned cell_index = 0; cell_index < count; ++cell_index)
        if(!strcmp(text, hunt->cells[cell_index].expression)) return true;
    return false;
}

static void append_number(char* text, unsigned value) {
    char digits[12];
    bw_uint(digits, value);
    strcat(text, digits);
}

static void fallback_cell(BWHunt* hunt, const BWGame* game, unsigned index) {
    /* Each topic has at least 28 distinct fitting canonical forms. */
    _Static_assert(BW_HUNT_CELLS <= 28, "canonical board domain");
    for(unsigned value = 0; value < 256; ++value) {
        unsigned first_operand = 1 + value % 9, second_operand = 1 + (value / 9) % 9,
                 divisor = 2 + value % 7;
        char text[24] = {0}, op[2] = {'+', 0};
        if(game->topic == BW_FRACTIONS) {
            if(game->difficulty == 0) {
                append_number(text, divisor * (1 + (value / 7) % 9));
                strcat(text, "/");
                append_number(text, divisor);
            } else if(game->difficulty == 1) {
                first_operand = 1 + (value / 7) % (divisor - 1);
                append_number(text, first_operand);
                strcat(text, "/");
                append_number(text, divisor);
                strcat(text, "+");
                append_number(text, divisor - first_operand);
                strcat(text, "/");
                append_number(text, divisor);
            } else {
                strcpy(text, "1/");
                append_number(text, divisor);
                strcat(text, "*");
                append_number(text, divisor * (1 + (value / 7) % 9));
            }
        } else {
            if(game->topic == BW_SUB) {
                if(first_operand < second_operand) {
                    unsigned temporary_operand = first_operand;
                    first_operand = second_operand;
                    second_operand = temporary_operand;
                }
                op[0] = '-';
            } else if(game->topic == BW_MULT)
                op[0] = '*';
            else if(game->topic == BW_DIV) {
                first_operand *= second_operand;
                op[0] = '/';
            }
            append_number(text, first_operand);
            strcat(text, op);
            append_number(text, second_operand);
        }
        if(!board_contains_expression(hunt, index, text) && store_cell(&hunt->cells[index], text))
            return;
    }
}

static bool power_matches_difficulty(const char* text, unsigned difficulty) {
    unsigned carets = 0, base = 0, exponent = 0;
    const char* digit = text;
    for(; *digit; ++digit) {
        if(*digit == '^') ++carets;
        if(difficulty < 2 && (*digit == '(' || *digit == ')')) return false;
    }
    if(difficulty < 2 && carets != 1) return false;
    if(difficulty) return true;
    digit = text;
    while(*digit >= '0' && *digit <= '9')
        base = base * 10 + *digit++ - '0';
    ++digit;
    while(*digit >= '0' && *digit <= '9')
        exponent = exponent * 10 + *digit++ - '0';
    return base <= 9 && exponent <= 4;
}

static unsigned evaluate_power(unsigned base, unsigned exponent) {
    unsigned value = 1;
    while(exponent--)
        value *= base;
    return value;
}

static void build_mixed_board(BWHunt* hunt) {
    /* Enumerate bounded equivalent forms, rather than hoping random questions
     * collide on the target. The same seed reconstructs the same borrowed data.
     * Keep six matches at most, with at least twelve decoys on Neo. */
    static const uint16_t targets[] = {2, 4, 8, 16};
    unsigned count = 0, matches = 0;
    uint32_t random = hunt->seed;
    hunt->target = BW_AS3000 ? 4 : targets[hunt->seed % 4];
    {
        char text[24] = "8*2^-1";
        if(!BW_AS3000) {
            unsigned exponent = 1, value = hunt->target;
            while(value > 1) {
                ++exponent;
                value /= 2;
            }
            strcpy(text, "2^");
            append_number(text, exponent);
            strcat(text, "*2^-1");
        }
        if(store_cell(&hunt->cells[count], text)) {
            ++count;
            ++matches;
        }
    }
    /* Preserve ordinary arithmetic in Mixed as well as exponent identities. */
    for(unsigned cell_index = 0; cell_index < 2; ++cell_index) {
        char text[24] = {0};
        append_number(text, cell_index ? hunt->target * 2 : hunt->target / 2);
        strcat(text, cell_index ? "-" : "+");
        append_number(text, cell_index ? hunt->target : hunt->target / 2);
        if(store_cell(&hunt->cells[count], text)) {
            ++count;
            ++matches;
        }
    }
    for(unsigned cell_index = 0; cell_index < 3; ++cell_index)
        for(unsigned value = 0; value < 81; ++value) {
            unsigned first_operand = 1 + (value + hunt->seed) % 9,
                     second_operand = 1 + ((value + hunt->seed) / 9) % 9;
            unsigned answer = cell_index == 0   ? first_operand + second_operand
                              : cell_index == 1 ? (first_operand > second_operand
                                                       ? first_operand - second_operand
                                                       : second_operand - first_operand)
                                                : first_operand * second_operand;
            char text[24] = {0}, operation_text[2] = {cell_index == 0   ? '+'
                                                      : cell_index == 1 ? '-'
                                                                        : '*',
                                                      0};
            if(answer == hunt->target) continue;
            append_number(text, cell_index == 1 && first_operand < second_operand ? second_operand
                                                                                  : first_operand);
            strcat(text, operation_text);
            append_number(text, cell_index == 1 && first_operand < second_operand ? first_operand
                                                                                  : second_operand);
            if(!board_contains_expression(hunt, count, text) &&
               store_cell(&hunt->cells[count], text)) {
                ++count;
                break;
            }
        }
    for(unsigned pass = 0; pass < 2; ++pass)
        for(unsigned value = 0; value < 192 && count < BW_HUNT_CELLS; ++value) {
            unsigned tuple = (value / 4 + hunt->seed % 48) % 48;
            unsigned first_operand = 2 + tuple / 16, positive_exponent = 2 + (tuple / 4) % 4,
                     negative_exponent = 1 + tuple % 4, style = value % 4;
            char text[24] = {0};
            if(negative_exponent >= positive_exponent) continue;
            unsigned answer = evaluate_power(first_operand, positive_exponent - negative_exponent);
            if((answer == hunt->target) != (pass == 0) || (pass == 0 && matches == 6)) continue;
            if(style == 0) {
                append_number(text, first_operand);
                strcat(text, "^");
                append_number(text, positive_exponent);
                strcat(text, "*");
                append_number(text, first_operand);
                strcat(text, "^-");
                append_number(text, negative_exponent);
            } else if(style == 1) {
                append_number(text, evaluate_power(first_operand, positive_exponent));
                strcat(text, "*");
                append_number(text, first_operand);
                strcat(text, "^-");
                append_number(text, negative_exponent);
            } else if(style == 2) {
                if(negative_exponent != 1) continue;
                strcpy(text, "1/");
                append_number(text, first_operand);
                strcat(text, "*");
                append_number(text, first_operand);
                strcat(text, "^");
                append_number(text, positive_exponent);
            } else {
                append_number(text, evaluate_power(first_operand, positive_exponent));
                strcat(text, "/");
                append_number(text, evaluate_power(first_operand, negative_exponent));
            }
            if(!board_contains_expression(hunt, count, text) &&
               store_cell(&hunt->cells[count], text)) {
                ++count;
                if(pass == 0) ++matches;
            }
        }
    /* All four target domains have >=6 fitting matches and >=12 decoys.
     * The AS3000 uses the short integer/fraction forms that fit seven chars. */
    for(unsigned cell_index = BW_HUNT_CELLS - 1; cell_index; cell_index--) {
        random = next_seed(random);
        unsigned other_index = random % (cell_index + 1);
        BWHuntCell saved_cell = hunt->cells[cell_index];
        hunt->cells[cell_index] = hunt->cells[other_index];
        hunt->cells[other_index] = saved_cell;
    }
}

static void build_power_board(BWHunt* hunt, const BWGame* game) {
    enum { COUNT = sizeof(power_forms) / sizeof(power_forms[0]) };
    static const uint16_t targets[] = {16, 64, 81, 256, 625, 729, 4096, 512};
    uint8_t order[COUNT];
    uint32_t random = hunt->seed;
    unsigned cell_index, other_index, filled_cells = 0;
    hunt->target = targets[hunt->seed % (game->difficulty == 0   ? 3
                                         : game->difficulty == 1 ? 7
                                                                 : 8)];
    for(cell_index = 0; cell_index < COUNT; ++cell_index)
        order[cell_index] = cell_index;
    for(cell_index = COUNT - 1; cell_index; cell_index--) {
        random = next_seed(random);
        other_index = random % (cell_index + 1);
        uint8_t saved_cell = order[cell_index];
        order[cell_index] = order[other_index];
        order[other_index] = saved_cell;
    }
    for(unsigned pass = 0; pass < 2; ++pass)
        for(cell_index = 0; cell_index < COUNT && filled_cells < BW_HUNT_CELLS; ++cell_index) {
            const PowerForm* form = &power_forms[order[cell_index]];
            if((form->answer == hunt->target) != (pass == 0) ||
               !power_matches_difficulty(form->text, game->difficulty))
                continue;
            if(store_cell(&hunt->cells[filled_cells], form->text)) ++filled_cells;
        }
    for(cell_index = BW_HUNT_CELLS - 1; cell_index; cell_index--) {
        random = next_seed(random);
        other_index = random % (cell_index + 1);
        BWHuntCell saved_cell = hunt->cells[cell_index];
        hunt->cells[cell_index] = hunt->cells[other_index];
        hunt->cells[other_index] = saved_cell;
    }
}

void bw_hunt_cache(BWHunt* hunt, const BWGame* game, uint8_t* storage) {
    unsigned cell_index;
    BWGame generator = *game;
    hunt->cells = (BWHuntCell*)storage;
    if(!storage || !hunt->seed) return;
    if(game->topic == BW_POWERS) {
        build_power_board(hunt, game);
        return;
    }
    if(game->topic == BW_MIXED && game->difficulty == 2) {
        build_mixed_board(hunt);
        return;
    }
    generator.random = hunt->seed;
    generator.lanes = 3;
    for(cell_index = 0; cell_index < BW_HUNT_CELLS; ++cell_index) {
        BWEnemy enemy = {0};
        BWHuntCell* cell = &hunt->cells[cell_index];
        unsigned attempt;
        /* Retry deterministic candidates until the expression fits one grid cell. */
        for(attempt = 0; attempt < 256; ++attempt) {
            if(!bw_generate(&generator, &enemy)) continue;
            if(board_contains_expression(hunt, cell_index, enemy.expression)) continue;
            if(enemy.width <= 33 && enemy.height <= 19 &&
               strlen(enemy.expression) < sizeof(cell->expression) &&
               (!BW_AS3000 || strlen(enemy.expression) <= 7))
                break;
        }
        if(attempt == 256) {
            fallback_cell(hunt, game, cell_index);
            continue;
        }
        strcpy(cell->expression, enemy.expression);
        cell->answer = 0;
        for(const char* digit = enemy.answer; *digit; ++digit)
            cell->answer = cell->answer * 10 + *digit - '0';
        cell->width = enemy.width;
        cell->height = enemy.height;
    }
    hunt->target = hunt->cells[(hunt->seed >> 8) % BW_HUNT_CELLS].answer;
}

static void start_next_board(BWHunt* hunt, BWGame* game) {
    uint8_t* storage = (uint8_t*)hunt->cells;
    hunt->seed = game->random ? game->random : 1;
    game->random = next_seed(hunt->seed);
    hunt->eaten = 0;
    hunt->cursor = 0;
    ++hunt->round;
    bw_hunt_cache(hunt, game, storage);
}

void bw_hunt_start(BWHunt* hunt, BWGame* game, uint8_t* storage) {
    memset(hunt, 0, sizeof(*hunt));
    hunt->cells = (BWHuntCell*)storage;
    game->boss = game->wave = game->wave_hits = 0;
    game->boss_ms = 0;
    game->mode = BW_PLAY;
    game->lives = 3;
    game->score = game->hits = game->misses = 0;
    game->lock = game->elapsed = game->motion = game->spawn = 0;
    game->beam_ms = 0;
    game->input[0] = 0;
    game->input_length = 0;
    for(unsigned cell_index = 0; cell_index < BW_MAX_ENEMIES; ++cell_index)
        game->enemies[cell_index].active = 0;
    start_next_board(hunt, game);
}

void bw_hunt_move(BWHunt* hunt, const BWGame* game, int dx, int dy) {
    int x = hunt->cursor % BW_HUNT_COLS, y = hunt->cursor / BW_HUNT_COLS;
    if(game->mode != BW_PLAY) return;
    x += dx;
    y += dy;
    if(x >= 0 && x < BW_HUNT_COLS && y >= 0 && y < BW_HUNT_ROWS) {
        hunt->origin = hunt->cursor;
        hunt->cursor = y * BW_HUNT_COLS + x;
        hunt->hop_ms = 100;
        hunt->facing = dx > 0 ? 0 : dy > 0 ? 1 : dx < 0 ? 2 : 3;
    }
}

void bw_hunt_collect(BWHunt* hunt, BWGame* game) {
    unsigned cell_index;
    if(game->mode != BW_PLAY || hunt->chomp_ms || (hunt->eaten & (1UL << hunt->cursor))) return;
    hunt->hop_ms = 0;
    hunt->chomp_cell = hunt->cursor;
    hunt->chomp_ms = 240;
    hunt->feedback = 1;
    if(hunt->cells[hunt->cursor].answer != hunt->target) {
        hunt->feedback = 2;
        ++game->misses;
        if(!--game->lives) game->mode = BW_OVER;
        return;
    }
    hunt->eaten |= 1UL << hunt->cursor;
    ++game->hits;
    game->score += 10 * (game->difficulty + 1);
    for(cell_index = 0; cell_index < BW_HUNT_CELLS; ++cell_index)
        if(!(hunt->eaten & (1UL << cell_index)) && hunt->cells[cell_index].answer == hunt->target)
            return;
    hunt->feedback = 3;
}

void bw_hunt_tick(BWHunt* hunt, BWGame* game, uint32_t milliseconds) {
    if(game->mode != BW_PLAY) return;
    hunt->hop_ms = hunt->hop_ms > milliseconds ? hunt->hop_ms - milliseconds : 0;
    if(hunt->chomp_ms) {
        hunt->chomp_ms = hunt->chomp_ms > milliseconds ? hunt->chomp_ms - milliseconds : 0;
        if(!hunt->chomp_ms) {
            if(hunt->feedback == 3) start_next_board(hunt, game);
            hunt->feedback = 0;
        }
    }
}

static void draw_hunter(BWCanvas* canvas, int center_x, int center_y, unsigned facing,
                        unsigned open, bool outline) {
    for(int offset_y = -4; offset_y <= 4; ++offset_y)
        for(int offset_x = -4; offset_x <= 4; ++offset_x) {
            int distance_squared = offset_x * offset_x + offset_y * offset_y,
                forward = facing == 0   ? offset_x
                          : facing == 1 ? offset_y
                          : facing == 2 ? -offset_x
                                        : -offset_y;
            int side = (facing & 1) ? offset_x : offset_y;
            bool mouth = open && forward >= 0 && (side < 0 ? -side : side) <= forward;
            bool eye = (facing & 1) ? (offset_x == -2 && offset_y == (facing == 1 ? 1 : -1))
                                    : (offset_y == -2 && offset_x == (facing == 0 ? 1 : -1));
            if(distance_squared <= 18 && (!outline || distance_squared >= 10) && !mouth && !eye)
                bw_invert(canvas, center_x + offset_x, center_y + offset_y, 1, 1);
        }
}

void bw_hunt_render(const BWHunt* hunt, const BWGame* game, BWCanvas* canvas) {
    char number[12];
    unsigned cell_index;
    BWMath math;
    bw_clear(canvas);
    bw_ui_text(canvas, 1, 1, "Hunter");
    for(cell_index = 0; cell_index < 64; ++cell_index)
        bw_pixel(canvas, 53, cell_index);
    for(cell_index = 0; cell_index < game->lives; ++cell_index)
        bw_heart(canvas, 4 + 16 * cell_index, 14);
    bw_ui_text(canvas, 1, 25, "Score");
    bw_uint(number, game->score);
    bw_ui_text(canvas, 3, 35, number);
    bw_ui_text(canvas, 1, 45, "Find:");
    bw_uint(number, hunt->target);
    bw_ui_text(canvas, 3, 55, number);
    for(cell_index = 0; cell_index < BW_HUNT_CELLS; ++cell_index) {
        int x = 54 + (cell_index % BW_HUNT_COLS) * 35, y = (cell_index / BW_HUNT_COLS) * 21;
        const BWHuntCell* cell = &hunt->cells[cell_index];
        if(x + 35 <= canvas->x || x >= canvas->x + canvas->width || y + 21 <= canvas->y ||
           y >= canvas->y + canvas->height)
            continue;
        bw_rect(canvas, x, y, 35, 21);
        if(!(hunt->eaten & (1UL << cell_index)) && bw_math_layout(&math, cell->expression))
            bw_math_draw(&math, canvas, x + (35 - cell->width) / 2, y + (21 - cell->height) / 2);
        if(cell_index == hunt->cursor) bw_invert(canvas, x + 1, y + 1, 33, 19);
    }
    if(hunt->hop_ms) {
        int ox = 54 + (hunt->origin % BW_HUNT_COLS) * 35 + 17,
            oy = (hunt->origin / BW_HUNT_COLS) * 21 + 10;
        int nx = 54 + (hunt->cursor % BW_HUNT_COLS) * 35 + 17,
            ny = (hunt->cursor / BW_HUNT_COLS) * 21 + 10;
        draw_hunter(canvas, ox + (nx - ox) * (100 - hunt->hop_ms) / 100,
                    oy + (ny - oy) * (100 - hunt->hop_ms) / 100, hunt->facing, 1, false);
    }
    if(hunt->chomp_ms) {
        int x = 54 + (hunt->chomp_cell % BW_HUNT_COLS) * 35 + 17,
            y = (hunt->chomp_cell / BW_HUNT_COLS) * 21 + 10;
        draw_hunter(canvas, x, y, hunt->facing, ((240 - hunt->chomp_ms) / 60) & 1,
                    hunt->feedback == 2);
    }
    if(game->mode == BW_PAUSE || game->mode == BW_OVER) {
        bw_erase(canvas, 76, 14, 181, 37);
        bw_rect(canvas, 76, 14, 181, 37);
        bw_ui_text(canvas, 82, 18, game->mode == BW_PAUSE ? "PAUSED" : "BASE LOST");
        bw_ui_text(canvas, 82, 30, game->mode == BW_PAUSE ? "SPACE RESUME" : "ENTER RETRY");
        bw_ui_text(canvas, 82, 41, "ESC PRACTICE MENU");
    }
}

void bw_hunt_draw(const BWHunt* hunt, const BWGame* game) {
    uint8_t* band = bw_render_scratch();
    BWCanvas canvas;
    for(unsigned y = 0; y < 64; y += 8) {
        bw_canvas(&canvas, band, BW_WIDTH, 8, 0, y);
        bw_hunt_render(hunt, game, &canvas);
        bw_lcd_bitmap(0, y, BW_WIDTH, 8, band);
    }
}
