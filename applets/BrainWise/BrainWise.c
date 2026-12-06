#include "os3k.h"
#include "MathDefense.h"
#include "MathDefenseDisplay.h"
#include "PracticeMenu.h"
#include "NumberHunt.h"
#include "WordGames.h"
#if BW_AS3000
#include "AS3000Display.h"
#endif

APPLET_HEADER_BEGIN
    APPLET_ID(0xA1B2)
    APPLET_NAME("BrainWise")
#if !BW_AS3000
    APPLET_FLAGS(APPLET_FLAG_NEO_REQUIRED)
#endif
    APPLET_INFO("Math and word games - BetaWise")
    APPLET_VERSION(BETAWISE_VERSION_MAJOR, BETAWISE_VERSION_MINOR, BETAWISE_VERSION_REVISION)
    APPLET_LANGUAGE_EN_US
APPLET_HEADER_END

/* Public symbols also permit passive native-harness inspection. */
BWGame brain;
BWHunt hunt;
BWWordGame words;
static uint32_t words_drawn;
static uint8_t words_mode;
static BWView brain_view;
static uint32_t last_tick;
static bool focused;
/* One-shot flags wake the foreground; timer interrupts never draw or use A5. */
static TimerId_t update_timer;
static volatile uint8_t timer_event;
static bool timer_armed;
static void maintain_timer(void) {
    unsigned period = bw_motion_period(&brain);
    unsigned delay = BW_AS3000 ? 200 : period > brain.motion ? period - brain.motion : 1;
    unsigned until_spawn =
        bw_spawn_period(&brain) > brain.spawn ? bw_spawn_period(&brain) - brain.spawn : 1;
    if(timer_armed) TimerCancel(update_timer);
    timer_armed = false;
    timer_event = 0;
    if(!focused || brain.mode != BW_PLAY) return;
    if(brain.activity >= BW_ACTIVITY_WORD_DEFENSE) {
        if(brain.activity == BW_ACTIVITY_WORD_HUNT) return;
        if(brain.boss == 4) {
            timer_armed = TimerStart(brain.boss_ms, &timer_event, 0, &update_timer) == TIMER_OK;
            return;
        }
        if(brain.boss) {
            timer_armed = TimerStart(bw_words_effect_deadline(&words, &brain), &timer_event, 0,
                                     &update_timer) == TIMER_OK;
            return;
        }
        period = bw_words_period(&brain);
        delay = period > brain.motion ? period - brain.motion : 1;
        until_spawn = bw_words_spawn_period(&brain) > brain.spawn
                          ? bw_words_spawn_period(&brain) - brain.spawn
                          : 1;
        if(until_spawn < delay) delay = until_spawn;
        unsigned effect = bw_words_effect_deadline(&words, &brain);
        if(effect < delay) delay = effect;
        timer_armed = TimerStart(delay, &timer_event, 0, &update_timer) == TIMER_OK;
        return;
    }
    if(brain.activity == BW_ACTIVITY_HUNT) {
        if(!hunt.hop_ms && !hunt.chomp_ms) return;
        delay = 50;
        if(hunt.hop_ms && hunt.hop_ms < delay) delay = hunt.hop_ms;
        if(hunt.chomp_ms && hunt.chomp_ms < delay) delay = hunt.chomp_ms;
        timer_armed = TimerStart(delay, &timer_event, 0, &update_timer) == TIMER_OK;
        return;
    }
    if(brain.boss == 4) {
        timer_armed = TimerStart(brain.boss_ms, &timer_event, 0, &update_timer) == TIMER_OK;
        return;
    }
    if(brain.boss) {
        delay = 100;
        if(brain.boss_ms && brain.boss_ms < delay) delay = brain.boss_ms;
    }
    if(brain.lock && brain.lock < delay) delay = brain.lock;
    if(brain.beam_ms && brain.beam_ms < delay) delay = brain.beam_ms;
    if(until_spawn < delay) delay = until_spawn;
    for(unsigned i = 0; i < brain.lanes; ++i)
        if(brain.enemies[i].active == 2) {
            unsigned until_frame = (brain.enemies[i].explosion_ms - 1) % 80 + 1;
            if(until_frame < delay) delay = until_frame;
        }
    timer_armed = TimerStart(delay, &timer_event, 0, &update_timer) == TIMER_OK;
}

void bw_lcd_bitmap(unsigned x, unsigned y, unsigned width, unsigned height, const uint8_t* bits) {
    DrawBitmap(x, y, width, height, bits);
}

void bw_lcd_capture(unsigned x, unsigned y, unsigned width, unsigned height, uint8_t* bits) {
    RasterOp(x, y, width, height, bits, ROP_CAPTURE);
}

void bw_lcd_clear(unsigned x, unsigned y, unsigned width, unsigned height) {
    uint8_t* blank = bw_render_scratch();
    memset(blank, 0, BW_WIDTH);
    while(height) {
        unsigned rows = height > 8 ? 8 : height;
        DrawBitmap(x, y, width, rows, blank);
        y += rows;
        height -= rows;
    }
}

static uint8_t* workspace(void) {
    size_t capacity;
    return BorrowForegroundStorage(&capacity);
}

static void rebuild_cache(void) {
    size_t capacity;
    uint8_t* storage = BorrowForegroundStorage(&capacity);
    if(!storage || capacity < 896) {
        focused = false;
        bw_render_bind(0);
        return;
    }
    bw_render_bind(storage);
#if BW_AS3000
    bw_as_bind(storage + 736);
    if(brain.activity == BW_ACTIVITY_HUNT) bw_hunt_cache(&hunt, &brain, storage);
#else
    if(brain.activity >= BW_ACTIVITY_WORD_DEFENSE) {
        bw_game_cache(&brain, 0);
        return;
    }
    if(brain.activity == BW_ACTIVITY_HUNT) bw_hunt_cache(&hunt, &brain, storage);
#if BW_DIALOG_CACHE
    else
        bw_game_cache(&brain, storage);
#endif
#endif
}

static void redraw(void) {
    if(!focused) return;
    if(!brain.boss || brain.mode == BW_MENU) bw_boss_cache_reset();
    if(brain.activity >= BW_ACTIVITY_WORD_DEFENSE && brain.mode != BW_MENU) {
        if(words_drawn != words.revision || words_mode != brain.mode) {
#if BW_AS3000
            char rows[4][40];
            bw_words_rows(&words, &brain, rows);
            bw_as_rows(rows);
            brain_view.initialized = 1;
#else
            uint8_t* band = bw_render_scratch();
            BWCanvas canvas;
            for(unsigned y = 0; y < 64; y += 8) {
                bw_canvas(&canvas, band, BW_WIDTH, 8, 0, y);
                bw_words_render(&words, &brain, &canvas);
                bw_lcd_bitmap(0, y, BW_WIDTH, 8, band);
            }
#endif
            words_drawn = words.revision;
            words_mode = brain.mode;
        }
        maintain_timer();
        return;
    }
    words_mode = BW_MENU;
#if BW_AS3000
    brain_view.initialized = 0;
    bw_as_draw(&brain, &hunt);
    brain_view.initialized = 1;
#else
    if(brain.activity == BW_ACTIVITY_HUNT && brain.mode != BW_MENU)
        bw_hunt_draw(&hunt, &brain);
    else
        bw_view_draw(&brain_view, &brain, false);
#endif
    maintain_timer();
}

static void character(char character) {
    if(brain.activity >= BW_ACTIVITY_WORD_DEFENSE) {
        if(brain.mode == BW_MENU && character == '\t') {
            bw_practice_tab(&brain);
            return;
        }
        bw_words_char(&words, &brain, character);
        return;
    }
    if(brain.activity != BW_ACTIVITY_HUNT) {
        if(brain.mode == BW_MENU && (character == '\r' || character == '\n')) rebuild_cache();
        bw_game_char(&brain, character);
        return;
    }
    if((brain.mode == BW_MENU && (character == '\r' || character == '\n')) ||
       (brain.mode == BW_OVER && (character == '\r' || character == '\n'))) {
        bw_game_cache(&brain, 0);
        bw_hunt_start(&hunt, &brain, workspace());
        return;
    }
    if(brain.mode == BW_PLAY) {
        if(character == ' ' || character == '\r' || character == '\n')
            bw_hunt_collect(&hunt, &brain);
        else if(character == 27)
            bw_game_pause(&brain);
    } else
        bw_game_char(&brain, character);
}

static void tick(uint32_t elapsed) {
#if BW_AS3000
    brain_view.initialized = 0;
#endif
    if(brain.activity >= BW_ACTIVITY_WORD_DEFENSE)
        bw_words_tick(&words, &brain, elapsed);
    else if(brain.activity == BW_ACTIVITY_DEFENSE)
        bw_game_tick(&brain, elapsed);
    else
        bw_hunt_tick(&hunt, &brain, elapsed);
}

void ProcessMessage(Message_e message, uint32_t parameter, uint32_t* status) {
    uint32_t now;
#if !BW_AS3000
    uint32_t width = 0;
    FontHeader_t* small = 0;
#endif
    *status = 0;
    switch(message) {
    case MSG_INIT:
        bw_game_init(&brain, 1);
        bw_view_reset(&brain_view);
        break;
    case MSG_GET_ID:
        *status = 0xA1B2;
        break;
    case MSG_SETFOCUS:
        focused = true;
        ClearScreen();
        SetCursorMode(CURSOR_MODE_HIDE);
#if !BW_AS3000
        CallSysInt(0, SYS_INT_GET_LCD_WIDTH, &width);
        if(width != BW_WIDTH) {
            focused = false;
            PutString("BrainWise requires a Neo.");
            break;
        }
#if BW_SCREEN_SPRITES
        width = 0;
        CallSysInt(0, SYS_INT_8000, &width);
        if(!width) {
            focused = false;
            PutString("Screen sprites need Neo 3.15.");
            break;
        }
#endif
        CallSysInt(0, SYS_INT_GET_SMALL_FONT_PTR, &small);
        bw_practice_font(small);
        small = 0;
        CallSysInt(0, SYS_INT_GET_SYSTEM_FONT_PTR, &small);
        bw_practice_title_font(small);
#endif
        rebuild_cache();
        bw_view_reset(&brain_view);
        ++words.revision;
        last_tick = GetUptimeMilliseconds();
        if(!brain.hits && brain.mode == BW_MENU) brain.random = last_tick ? last_tick : 1;
        redraw();
        break;
    case MSG_KILLFOCUS:
#if BW_AS3000
        bw_as_bind(0);
#endif
        focused = false;
        bw_render_bind(0);
        maintain_timer();
        bw_game_pause(&brain);
        bw_game_cache(&brain, 0);
        hunt.cells = 0;
        break;
    case MSG_REFRESH:
        if(focused) {
            rebuild_cache();
            bw_view_reset(&brain_view);
            ++words.revision;
            redraw();
        }
        break;
    case MSG_IDLE:
        if(!focused || brain.mode != BW_PLAY) break;
        if(!timer_event) break;
        timer_armed = false;
        timer_event = 0;
        now = GetUptimeMilliseconds();
        tick(now - last_tick);
        last_tick = now;
        redraw();
        break;
    case MSG_KEY:
        if(!focused) break;
        if(parameter & KEY_MOD_KEY_UP) break;
        now = GetUptimeMilliseconds();
        tick(now - last_tick);
        last_tick = now;
        if(brain.activity == BW_ACTIVITY_WORD_HUNT && brain.mode == BW_PLAY &&
           ((parameter & 0xff) == KEY_UP || (parameter & 0xff) == KEY_DOWN ||
            (parameter & 0xff) == KEY_LEFT || (parameter & 0xff) == KEY_RIGHT)) {
            bw_words_move(&words, &brain,
                          (parameter & 0xff) == KEY_LEFT    ? -1
                          : (parameter & 0xff) == KEY_RIGHT ? 1
                                                            : 0,
                          (parameter & 0xff) == KEY_UP     ? -1
                          : (parameter & 0xff) == KEY_DOWN ? 1
                                                           : 0);
        } else if(brain.activity == BW_ACTIVITY_HUNT && brain.mode == BW_PLAY &&
                  ((parameter & 0xff) == KEY_UP || (parameter & 0xff) == KEY_DOWN ||
                   (parameter & 0xff) == KEY_LEFT || (parameter & 0xff) == KEY_RIGHT)) {
            bw_hunt_move(&hunt, &brain,
                         (parameter & 0xff) == KEY_LEFT    ? -1
                         : (parameter & 0xff) == KEY_RIGHT ? 1
                                                           : 0,
                         (parameter & 0xff) == KEY_UP     ? -1
                         : (parameter & 0xff) == KEY_DOWN ? 1
                                                          : 0);
        } else if((parameter & 0xff) == KEY_UP || (parameter & 0xff) == KEY_DOWN) {
            bw_practice_move(&brain, (parameter & 0xff) == KEY_UP ? -1 : 1);
        } else if((parameter & 0xff) == KEY_LEFT)
            bw_game_arrow(&brain, -1);
        else if((parameter & 0xff) == KEY_RIGHT)
            bw_game_arrow(&brain, 1);
        else if((parameter & 0xff) == KEY_ESC)
            character(27);
        else if((parameter & 0xff) == KEY_BACKSPACE)
            character('\b');
        else
            break;
        last_tick = GetUptimeMilliseconds();
        redraw();
        break;
    case MSG_CHAR:
        if(!focused) break;
        now = GetUptimeMilliseconds();
        tick(now - last_tick);
        last_tick = now;
        character((char)parameter);
        last_tick = GetUptimeMilliseconds();
        redraw();
        break;
    default:
        break;
    }
}
