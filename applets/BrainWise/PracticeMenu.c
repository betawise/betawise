#include "PracticeMenu.h"
#include <string.h>

static const FontHeader_t* menu_font;
static const FontHeader_t* title_font;
const char* bw_activity_name(unsigned activity) {
    static const char* const names[] = {"Math Defender", "Number Hunter", "Word Defense",
                                        "Word Hunter"};
    return names[activity < BW_ACTIVITY_COUNT ? activity : 0];
}

const char* bw_practice_name(const BWGame* game) {
    static const char* const names[] = {"Built-in", "Thesaurus", "Home row",  "Letters",
                                        "Numbers",  "Symbols",   "Mixed keys"};
    return game->activity >= BW_ACTIVITY_WORD_DEFENSE ? names[game->topic] : bw_topics[game->topic];
}

void bw_practice_title_font(const FontHeader_t* font) {
    title_font = font && font->height == 16 && font->max_width == 6 ? font : 0;
}

void bw_practice_font(const FontHeader_t* font) {
    menu_font = font && font->height == 9 && font->max_width <= 16 ? font : 0;
}

void bw_practice_move(BWGame* game, int direction) {
    if(game->mode != BW_MENU) return;
    if(direction < 0 && game->menu_row)
        --game->menu_row;
    else if(direction > 0 && game->menu_row + 1 < BW_MENU_ROWS)
        ++game->menu_row;
}

void bw_practice_tab(BWGame* game) {
    if(game->mode == BW_MENU) game->menu_row = (game->menu_row + 1) % BW_MENU_ROWS;
}

static void draw_menu_text(BWCanvas* canvas, int x, int y, int limit, const char* text) {
    if(!menu_font) {
        bw_ui_text(canvas, x, y + 1, text);
        return;
    }
    while(*text) {
        unsigned character = (uint8_t)*text++, width = menu_font->width_table
                                                           ? menu_font->width_table[character]
                                                           : menu_font->max_width;
        unsigned offset = menu_font->offset_table ? menu_font->offset_table[character]
                                                  : character * menu_font->max_bytes;
        if(x + (int)width > limit) break;
        bw_bitmap(canvas, x, y, width, menu_font->height, menu_font->bitmap_data + offset);
        x += width;
    }
}

static void draw_selector_arrow(BWCanvas* canvas, int x, int y, bool right) {
    unsigned column, row_offset;
    for(column = 0; column < 4; ++column) {
        unsigned radius = right ? 3 - column : column;
        for(row_offset = 0; row_offset < radius * 2 + 1; ++row_offset)
            bw_pixel(canvas, x + column, y + 3 - radius + row_offset);
    }
}

static void draw_topic_icon(BWCanvas* canvas, unsigned topic, int x, int y) {
    if(topic == BW_FRACTIONS) {
        bw_glyph(canvas, x + 3, y, '1', 1);
        bw_line(canvas, x, y + 6, 9);
        bw_glyph(canvas, x + 3, y + 8, '2', 1);
    } else if(topic == BW_POWERS) {
        bw_glyph(canvas, x, y + 5, '2', 0);
        bw_glyph(canvas, x + 6, y, '3', 1);
    } else if(topic == BW_DIV) {
        bw_pixel(canvas, x + 3, y + 2);
        bw_line(canvas, x + 1, y + 6, 5);
        bw_pixel(canvas, x + 3, y + 10);
    } else if(topic == BW_MIXED) {
        bw_glyph(canvas, x, y + 3, '+', 1);
        bw_glyph(canvas, x + 5, y + 3, '*', 1);
    } else
        bw_glyph(canvas, x + 2, y + 3, topic == BW_ADD ? '+' : topic == BW_SUB ? '-' : '*', 0);
}

static void draw_topic_preview(BWCanvas* canvas, unsigned topic) {
    draw_menu_text(canvas, 202, 23, 260, "Practice");
    switch(topic) {
    case BW_ADD:
        bw_text(canvas, 221, 38, "+", 2);
        break;
    case BW_SUB:
        bw_text(canvas, 221, 38, "-", 2);
        break;
    case BW_MULT:
        bw_text(canvas, 221, 38, "*", 2);
        break;
    case BW_DIV:
        bw_line(canvas, 219, 42, 14);
        bw_line(canvas, 219, 43, 14);
        bw_line(canvas, 225, 35, 2);
        bw_line(canvas, 225, 36, 2);
        bw_line(canvas, 225, 49, 2);
        bw_line(canvas, 225, 50, 2);
        break;
    case BW_FRACTIONS:
        bw_glyph(canvas, 224, 34, '1', 0);
        bw_line(canvas, 219, 43, 15);
        bw_glyph(canvas, 224, 46, '2', 0);
        break;
    case BW_POWERS:
        bw_text(canvas, 217, 40, "2", 2);
        bw_glyph(canvas, 229, 34, '3', 0);
        break;
    default:
        bw_text(canvas, 210, 38, "+", 2);
        bw_text(canvas, 226, 38, "*", 2);
        break;
    }
}

void bw_practice_menu(const BWGame* game, BWCanvas* canvas) {
    unsigned row;
    const char* value;
    if(title_font) {
        const char* title = "BrainWise";
        unsigned x = 4;
        while(*title) {
            unsigned character = (uint8_t)*title++;
            bw_bitmap(canvas, x, 0, 6, 16,
                      title_font->bitmap_data + character * title_font->max_bytes);
            x += 6;
        }
    } else
        bw_text(canvas, 4, 1, "BrainWise", 2);
    bw_invert(canvas, 0, 0, BW_WIDTH, 16);
    for(row = 0; row < BW_MENU_ROWS; ++row) {
        int y = 18 + 15 * row;
        bool left, right;
        draw_menu_text(canvas, 5, y + 2, 62,
                       row == BW_MENU_GAME ? "Game"
                       : row == BW_MENU_TOPIC
                           ? (game->activity >= BW_ACTIVITY_WORD_DEFENSE ? "Words" : "Practice")
                           : "Level");
        if(row == BW_MENU_GAME) {
            value = bw_activity_name(game->activity);
            left = game->activity > 0;
            right = game->activity + 1 < BW_ACTIVITY_COUNT;
        } else if(row == BW_MENU_TOPIC) {
            value = bw_practice_name(game);
            left = game->topic > 0;
            right = game->topic + 1 < (game->activity == BW_ACTIVITY_WORD_HUNT ? 2 : BW_TOPICS);
        } else {
            value = game->difficulty == 0   ? "Starter"
                    : game->difficulty == 1 ? "Standard"
                                            : "Challenge";
            left = game->difficulty > 0;
            right = game->difficulty < 2;
        }
        draw_menu_text(canvas, 73, y + 2, 166, value);
        if(left) draw_selector_arrow(canvas, 64, y + 3, false);
        if(right) draw_selector_arrow(canvas, 181, y + 3, true);
        if(row == BW_MENU_TOPIC && game->activity < BW_ACTIVITY_WORD_DEFENSE)
            draw_topic_icon(canvas, game->topic, 168, y);
        if(row == game->menu_row) bw_invert(canvas, 1, y, 188, 14);
    }
    for(row = 18; row < 63; ++row)
        bw_pixel(canvas, 193, row);
    if(game->activity >= BW_ACTIVITY_WORD_DEFENSE) {
        draw_menu_text(canvas, 202, 23, 263,
                       game->activity == BW_ACTIVITY_WORD_HUNT ? "Synonyms" : "Typing");
        draw_menu_text(canvas, 202, 39, 263,
                       game->activity == BW_ACTIVITY_WORD_HUNT ? "Find mates"
                       : game->topic >= 2                      ? "Type keys"
                                                               : "Type words");
    } else
        draw_topic_preview(canvas, game->topic);
}
