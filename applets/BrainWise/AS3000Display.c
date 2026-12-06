#include "os3k.h"
#include "AS3000Display.h"
#include "PracticeMenu.h"
#include <string.h>

/* Last rendered text lives in the unused tail of the borrowed workspace. */
static char* previous_rows;
void bw_as_bind(uint8_t* storage) {
    previous_rows = (char*)storage;
    if(previous_rows) memset(previous_rows, 0xff, 160);
}

static void write_row_text(char* row, unsigned x, const char* text) {
    while(*text && x < 39)
        row[x++] = *text++;
}

static unsigned write_row_number(char* row, unsigned x, uint32_t value) {
    char text[12];
    bw_uint(text, value);
    write_row_text(row, x, text);
    return x + strlen(text);
}

void bw_as_draw(const BWGame* game, const BWHunt* hunt) {
    char rows[4][40];
    unsigned item_index, x;
    memset(rows, ' ', sizeof(rows));
    if(game->mode == BW_MENU) {
        write_row_text(rows[0], 0, game->menu_row == BW_MENU_GAME ? ">Game: " : " Game: ");
        write_row_text(rows[0], 7, bw_activity_name(game->activity));
        write_row_text(rows[1], 0,
                       game->activity >= BW_ACTIVITY_WORD_DEFENSE
                           ? (game->menu_row == BW_MENU_TOPIC ? ">Words: " : " Words: ")
                           : (game->menu_row == BW_MENU_TOPIC ? ">Practice: " : " Practice: "));
        write_row_text(rows[1], 11, bw_practice_name(game));
        write_row_text(rows[2], 0, game->menu_row == BW_MENU_LEVEL ? ">Level: " : " Level: ");
        write_row_text(rows[2], 8,
                       game->difficulty == 0   ? "Starter"
                       : game->difficulty == 1 ? "Standard"
                                               : "Challenge");
        write_row_text(rows[3], 0, "BrainWise");
    } else {
        if(game->activity == BW_ACTIVITY_HUNT) {
            write_row_text(rows[0], 0, "Hunter Find:");
            x = write_row_number(rows[0], 12, hunt->target);
            write_row_text(rows[0], x, " HP:");
            x = write_row_number(rows[0], x + 4, game->lives);
            write_row_text(rows[0], x, " Pts:");
            write_row_number(rows[0], x + 5, game->score);
            for(item_index = 0; item_index < BW_HUNT_CELLS; ++item_index) {
                unsigned row = 1 + item_index / BW_HUNT_COLS,
                         col = (item_index % BW_HUNT_COLS) * 10;
                rows[row][col] = item_index == hunt->cursor ? '[' : ' ';
                if(!(hunt->eaten & (1UL << item_index)))
                    write_row_text(rows[row], col + 1, hunt->cells[item_index].expression);
                rows[row][col + 8] = item_index == hunt->cursor ? ']' : ' ';
                if(hunt->chomp_ms && hunt->chomp_cell == item_index &&
                   (hunt->eaten & (1UL << item_index)))
                    rows[row][col + 4] = ((240 - hunt->chomp_ms) / 60) & 1 ? 'C' : 'o';
            }
        } else if(game->boss == 4) {
            write_row_text(rows[0], 0, game->mode == BW_PAUSE ? "Paused" : "Wave complete");
            write_row_text(rows[1], 0, "Next wave ");
            write_row_number(rows[1], 10, game->round);
            write_row_text(rows[2], 0, "Group: ");
            write_row_text(rows[2], 7, bw_topics[game->topic]);
            write_row_text(rows[3], 0, game->mode == BW_PAUSE ? "Space: resume" : "Enter: start");
        } else if(game->boss) {
            write_row_text(rows[0], 0, "Defender Boss ");
            x = write_row_number(rows[0], 14, bw_defense_stage(game) + 1);
            write_row_text(rows[0], x, " HP:");
            x = write_row_number(rows[0], x + 4, game->lives);
            write_row_text(rows[0], x, " Pts:");
            write_row_number(rows[0], x + 5, game->score);
            write_row_text(rows[1], 0,
                           game->boss == 1   ? "Shields - type answers"
                           : game->boss == 2 ? "Core - type answer"
                                             : "Bonus:");
            if(game->boss == 3) write_row_number(rows[1], 7, bw_boss_bonus(game));
            for(item_index = 0; item_index < game->lanes; ++item_index)
                if(game->enemies[item_index].active)
                    write_row_text(rows[2 + item_index], 1, game->enemies[item_index].expression);
        } else {
            write_row_text(rows[0], 0, "Defender HP:");
            x = write_row_number(rows[0], 12, game->lives);
            write_row_text(rows[0], x, " Pts:");
            x = write_row_number(rows[0], x + 5, game->score);
            write_row_text(rows[0], x, " Ans:");
            write_row_text(rows[0], x + 5,
                           game->lock       ? "WAIT"
                           : game->input[0] ? game->input
                                            : "_");
            x += 5 + strlen(game->lock ? "WAIT" : game->input[0] ? game->input : "_");
            write_row_text(rows[0], x, " W:");
            write_row_number(rows[0], x + 3, bw_defense_stage(game) + 1);
            for(item_index = 0; item_index < game->lanes; ++item_index) {
                const BWEnemy* enemy = &game->enemies[item_index];
                rows[item_index + 1][0] = '>';
                if(enemy->active) {
                    unsigned length = strlen(enemy->expression);
                    x = 2 + (enemy->x > 60 ? enemy->x - 60 : 0) * (37 - length) / 204;
                    if(game->beam_ms && game->beam_lane == item_index)
                        for(unsigned column_index = 1; column_index < x; ++column_index)
                            rows[item_index + 1][column_index] = '-';
                    write_row_text(rows[item_index + 1], x, enemy->expression);
                }
            }
        }
        if((game->mode == BW_PAUSE || game->mode == BW_OVER) && game->boss != 4) {
            memset(rows[1], ' ', 120);
            write_row_text(rows[1], 0,
                           game->mode == BW_PAUSE ? "Paused - Space resumes"
                                                  : "Game over - Enter retries");
            write_row_text(rows[2], 0, "Escape: practice menu");
        }
    }
    bw_as_rows(rows);
}

void bw_as_rows(char rows[4][40]) {
    char text[40];
    unsigned row_index;
    for(row_index = 0; row_index < 4; ++row_index)
        if(!previous_rows || memcmp(previous_rows + 40 * row_index, rows[row_index], 40)) {
            ClearRowCols(row_index + 1, 1, 40);
            SetCursor(row_index + 1, 1, CURSOR_MODE_HIDE);
            memcpy(text, rows[row_index], 39);
            text[39] = 0;
            PutStringRaw(text);
            if(previous_rows) memcpy(previous_rows + 40 * row_index, rows[row_index], 40);
        }
    SetCursorMode(CURSOR_MODE_HIDE);
}
