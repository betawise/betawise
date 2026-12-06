#include "MathDefenseDisplay.h"
#include <string.h>

/* Full refreshes and UI changes use a borrowed <=264-byte drawing band.
 * During play sprites go straight from their spawn-time cache to the ROM. */
static void paint_region(const BWGame* game, unsigned x, unsigned y, unsigned width,
                         unsigned height) {
    uint8_t* band = bw_render_scratch();
    BWCanvas canvas;
    unsigned end = y + height, rows;
    while(y < end) {
        rows = end - y > 8 ? 8 : end - y;
        bw_canvas(&canvas, band, width, rows, x, y);
        bw_game_render(game, &canvas);
        bw_lcd_bitmap(x, y, width, rows, band);
        y += rows;
    }
}

static BWBox enemy_box(const BWGame* game, unsigned enemy_index) {
    const BWEnemy* enemy = &game->enemies[enemy_index];
    BWBox box = {0};
    if(enemy_index < game->lanes && enemy->active) {
        box.x = enemy->x;
        box.y = enemy_index * (64 / game->lanes) + (64 / game->lanes - enemy->height) / 2;
        box.width = enemy->width;
        box.height = enemy->height;
        box.active = enemy->active;
        box.effect = enemy->active == 2 ? 1 + (320 - enemy->explosion_ms) / 80 : 0;
    }
    return box;
}

static void remember_view(BWView* view, const BWGame* game) {
    unsigned enemy_index;
    for(enemy_index = 0; enemy_index < BW_MAX_ENEMIES; ++enemy_index)
        view->previous[enemy_index] = enemy_box(game, enemy_index);
    view->score = game->score;
    memcpy(view->input, game->input, sizeof(view->input));
    view->boss = game->boss;
    view->mode = game->mode;
    view->lanes = game->lanes;
    view->lives = game->lives;
    view->locked = game->lock != 0;
    view->beam_active = game->beam_ms != 0;
    view->beam_lane = game->beam_lane;
    view->beam_x = bw_beam_end(game);
    view->initialized = 1;
}

void bw_view_reset(BWView* view) {
    memset(view, 0, sizeof(*view));
}

static void draw_beam(const BWGame* game, unsigned height) {
    /* Beam, paint, erasure and sprite scratch share one non-overlapping lifetime. */
    uint8_t* beam = bw_render_scratch();
    unsigned width = bw_beam_end(game) - BW_SIDEBAR - 6;
    memset(beam, 7, width);
    bw_lcd_bitmap(BW_SIDEBAR + 6, game->beam_lane * height + height / 2 - 1, width, 3, beam);
}
#if !BW_SCREEN_SPRITES
static void draw_enemy(const BWEnemy* enemy, BWBox next) {
#if BW_CACHE_BITMAPS || BW_DIALOG_CACHE
    if(enemy->active != 2) {
        bw_lcd_bitmap(next.x, next.y, next.width, next.height, enemy->bitmap);
        return;
    }
#endif
    uint8_t* bitmap = bw_render_scratch();
    BWCanvas canvas;
#if BW_CACHE_BITMAPS || BW_DIALOG_CACHE
    memcpy(bitmap, enemy->bitmap, BW_ENEMY_BYTES);
#else
    if(!bw_enemy_render(enemy, bitmap)) return;
#endif
    /* XOR the burst into borrowed scratch; the spawn-time cache stays raw. */
    bw_canvas(&canvas, bitmap, enemy->width, enemy->height, 0, 0);
    bw_enemy_effect(enemy, &canvas, 0, 0);
    bw_lcd_bitmap(next.x, next.y, next.width, next.height, bitmap);
}
#endif

static bool box_changed(BWBox previous, BWBox next) {
    return previous.x != next.x || previous.y != next.y || previous.width != next.width ||
           previous.height != next.height || previous.effect != next.effect;
}
#if BW_SCREEN_SPRITES
static void move_from_screen(const BWEnemy* enemy, BWBox old, BWBox next) {
    /* Keep captured pixels separate from the erasure band until the final blit. */
    uint8_t* bitmap = bw_render_payload_scratch();
    if(next.active) {
        if(old.active == 1 && enemy->active == 1 && old.y == next.y && old.width == next.width &&
           old.height == next.height && next.x <= old.x)
            bw_lcd_capture(old.x, old.y, old.width, old.height, bitmap);
        else if(!bw_enemy_render(enemy, bitmap))
            return;
        if(enemy->active == 2) {
            BWCanvas canvas;
            bw_canvas(&canvas, bitmap, enemy->width, enemy->height, 0, 0);
            bw_enemy_effect(enemy, &canvas, 0, 0);
        }
    }
    if(old.active && (!next.active || box_changed(old, next))) {
        if(next.active && old.y == next.y && old.width == next.width && old.height == next.height &&
           next.x < old.x && old.x - next.x < old.width)
            bw_lcd_clear(next.x + next.width, old.y, old.x - next.x, old.height);
        else
            bw_lcd_clear(old.x, old.y, old.width, old.height);
    }
    if(next.active) bw_lcd_bitmap(next.x, next.y, next.width, next.height, bitmap);
}
#endif

void bw_view_draw(BWView* view, const BWGame* game, bool force) {
    if(!force && view->initialized && game->boss == 4 && view->boss == 4 &&
       view->mode == game->mode && game->mode != BW_MENU)
        return;
    unsigned enemy_index, height;
    bool changed;
    if(game->boss || view->boss || force || !view->initialized || view->mode != game->mode ||
       view->lanes != game->lanes || game->mode == BW_MENU) {
        paint_region(game, 0, 0, BW_WIDTH, BW_HEIGHT);
        remember_view(view, game);
        return;
    }
    if(game->mode != BW_PLAY) return;
    height = 64 / game->lanes;
    changed = view->beam_active != (game->beam_ms != 0) ||
              (view->beam_active &&
               (view->beam_lane != game->beam_lane || view->beam_x != bw_beam_end(game)));
    for(enemy_index = 0; enemy_index < BW_MAX_ENEMIES; ++enemy_index) {
        BWBox next = enemy_box(game, enemy_index);
        if(view->previous[enemy_index].active != next.active ||
           box_changed(view->previous[enemy_index], next))
            changed = true;
    }
    if(changed) {
        /* Simple layer order on every animation update: erase changed regions,
         * redraw all active sprites, then restore the beam above them. */
        if(view->beam_active)
            bw_lcd_clear(BW_SIDEBAR + 6, view->beam_lane * height + height / 2 - 1,
                         view->beam_x - BW_SIDEBAR - 6, 3);
#if BW_SCREEN_SPRITES
        /* The old beam stopped before the old sprite, so this capture contains
         * only sprite pixels. Capture before erasing its exposed trailing strip. */
        for(enemy_index = 0; enemy_index < BW_MAX_ENEMIES; ++enemy_index)
            move_from_screen(&game->enemies[enemy_index], view->previous[enemy_index],
                             enemy_box(game, enemy_index));
#else
        for(enemy_index = 0; enemy_index < BW_MAX_ENEMIES; ++enemy_index) {
            BWBox old = view->previous[enemy_index], next = enemy_box(game, enemy_index);
            if(!old.active || (!box_changed(old, next) && next.active)) continue;
            if(next.active && old.y == next.y && old.width == next.width &&
               old.height == next.height && next.x < old.x && old.x - next.x < old.width)
                bw_lcd_clear(next.x + next.width, old.y, old.x - next.x, old.height);
            else
                bw_lcd_clear(old.x, old.y, old.width, old.height);
        }
        for(enemy_index = 0; enemy_index < game->lanes; ++enemy_index)
            if(game->enemies[enemy_index].active) {
                BWBox next = enemy_box(game, enemy_index);
                draw_enemy(&game->enemies[enemy_index], next);
            }
#endif
        if(game->beam_ms) draw_beam(game, height);
    }
    if(game->lives != view->lives) paint_region(game, 0, 14, 52, 7);
    if(game->score != view->score) paint_region(game, 0, 35, 52, 7);
    if((game->lock != 0) != view->locked || memcmp(game->input, view->input, sizeof(view->input)))
        paint_region(game, 0, 53, 52, 11);
    remember_view(view, game);
}
