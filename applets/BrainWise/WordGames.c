#include "WordGames.h"
#include "PracticeMenu.h"
#include <string.h>
/* Original small practice vocabulary. Each row is one deliberately narrow
 * synonym sense; no third-party word list or vendor data is embedded. */
static const char* const builtin_synonym_groups[][5] = {
    {"happy", "glad", "joyful", "merry", "cheerful"},
    {"cold", "chilly", "icy", "frosty", "freezing"},
    {"quick", "fast", "rapid", "swift", "speedy"},
    {"large", "big", "huge", "enormous", "gigantic"},
    {"quiet", "silent", "hushed", "noiseless", "soundless"},
    {"brave", "bold", "daring", "fearless", "courageous"}};
static unsigned next_random_word_index(BWGame* game, unsigned word_count) {
    uint32_t random_state = game->random ? game->random : 1;
    random_state ^= random_state << 13;
    random_state ^= random_state >> 17;
    random_state ^= random_state << 5;
    game->random = random_state;
    return random_state % word_count;
}

bool bw_words_add(BWWordGame* words, const char* word, unsigned length) {
    char normalized[BW_WORD_LENGTH + 1];
    if(length < 2 || length > BW_WORD_LENGTH || words->count == BW_WORD_POOL) return false;
    for(unsigned word_index = 0; word_index < length; ++word_index) {
        unsigned character = (uint8_t)word[word_index];
        if(character >= 'A' && character <= 'Z') character += 'a' - 'A';
        if(character < 'a' || character > 'z') return false;
        normalized[word_index] = character;
    }
    normalized[length] = 0;
    for(unsigned word_index = 0; word_index < words->count; ++word_index)
        if(!strcmp(normalized, words->pool[word_index])) return false;
    strcpy(words->pool[words->count++], normalized);
    return true;
}

static bool add_key_token(BWWordGame* words, const char* text) {
    for(unsigned word_index = 0; word_index < words->count; ++word_index)
        if(!strcmp(words->pool[word_index], text)) return false;
    if(words->count == BW_WORD_POOL) return false;
    strcpy(words->pool[words->count++], text);
    return true;
}

static void load_key_practice(BWWordGame* words, BWGame* game) {
    static const char* const names[] = {"Home row", "All letters", "Numbers", "Symbols",
                                        "Mixed keys"};
    const char* alphabet;
    unsigned practice_kind = game->topic - 2, length = game->difficulty + 1;
    if(practice_kind == 0)
        alphabet = game->difficulty == 0 ? "asdfjkl;" : "asdfghjkl;";
    else if(practice_kind == 1)
        alphabet = game->difficulty == 0 ? "abcdefghijklmnopqrstuvwxyz"
                                         : "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ";
    else if(practice_kind == 2)
        alphabet = "0123456789";
    else if(practice_kind == 3)
        alphabet = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~";
    else
        alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!\"#$%&'()*+,-./"
                   ":;<=>?@[\\]^_`{|}~";
    unsigned alphabet_size = strlen(alphabet), token_count = alphabet_size;
    for(unsigned word_index = 1; word_index < length; ++word_index)
        token_count *= alphabet_size;
    words->source = 3;
    words->count = 0;
    words->group_index = 0xffff;
    strcpy(words->group_name, names[practice_kind]);
    strcpy(words->group_name + strlen(words->group_name), length == 1   ? " - single keys"
                                                          : length == 2 ? " - pairs"
                                                                        : " - triples");
    unsigned first = next_random_word_index(game, token_count),
             stride = token_count > 24 ? token_count / 24 : 1;
    for(unsigned word_index = 0; word_index < token_count && words->count < BW_WORD_POOL;
        ++word_index) {
        unsigned encoded_token = (first + word_index * stride) % token_count;
        char text[4];
        for(unsigned character_index = 0; character_index < length; ++character_index) {
            text[character_index] = alphabet[encoded_token % alphabet_size];
            encoded_token /= alphabet_size;
        }
        text[length] = 0;
        add_key_token(words, text);
    }
    words->related = words->count;
}

static void load_word_group(BWWordGame* words, BWGame* game, bool hunter) {
    if(!hunter && game->topic >= 2) {
        load_key_practice(words, game);
        return;
    }
    unsigned previous = words->group_index, previous_source = words->source;
    words->count = 0;
    words->source = 0;
    if(game->topic) {
        unsigned count = bw_thesaurus_count();
        for(unsigned attempt = 0; count && attempt < 24; ++attempt) {
            char provider_words[1536];
            int16_t provider_word_count = 0;
            unsigned word_offset = 0;
            words->count = 0;
            unsigned index = next_random_word_index(game, count);
            if(previous_source == 1 && count > 1 && index == previous) index = (index + 1) % count;
            if(!bw_thesaurus_group(index, provider_words, sizeof(provider_words),
                                   &provider_word_count) ||
               provider_word_count < 1)
                continue;
            bool complete = true;
            for(int word_index = 0; word_index < provider_word_count; ++word_index) {
                unsigned start = word_offset;
                while(word_offset < sizeof(provider_words) && provider_words[word_offset])
                    ++word_offset;
                if(word_offset == sizeof(provider_words)) {
                    complete = false;
                    break;
                }
                bw_words_add(words, provider_words + start, word_offset - start);
                ++word_offset;
            }
            if(complete && words->count >= 4) {
                words->source = 1;
                words->group_index = index;
                if(!bw_thesaurus_heading(index, words->group_name))
                    strcpy(words->group_name, words->pool[0]);
                break;
            }
        }
        if(words->source != 1) {
            words->count = 0;
            words->source = 2;
        }
    }
    if(words->source != 1) {
        unsigned first = next_random_word_index(game, 6);
        if(previous_source != 1 && first == previous) first = (first + 1) % 6;
        words->group_index = first;
        strcpy(words->group_name, hunter ? builtin_synonym_groups[first][0] : "Built-in word mix");
        for(unsigned word_index = 0; word_index < (hunter ? 1 : 6); ++word_index)
            for(unsigned character_index = 0; character_index < 5; ++character_index) {
                const char* word =
                    builtin_synonym_groups[(first + word_index) % 6][character_index];
                bw_words_add(words, word, strlen(word));
            }
    }
    words->related = words->count;
}

unsigned bw_words_period(const BWGame* game) {
    unsigned base = game->difficulty == 0 ? 1000 : game->difficulty == 1 ? 700 : 450;
    return base - base * bw_defense_stage(game) / 16;
}

unsigned bw_words_spawn_period(const BWGame* game) {
    return 2400 - 100 * bw_defense_stage(game);
}

unsigned bw_words_effect_deadline(const BWWordGame* words, const BWGame* game) {
    if(game->boss == 4) return game->boss_ms;
    unsigned delay = 2000;
    if(game->boss == 1) delay = game->boss_ms < 250 ? game->boss_ms : 250;
    if(game->lock) delay = (game->lock - 1) % 60 + 1;
    if(game->beam_ms && game->beam_ms < delay) delay = game->beam_ms;
    for(unsigned word_index = 0; word_index < 3; ++word_index)
        if(words->explosion_ms[word_index]) {
            unsigned next = (words->explosion_ms[word_index] - 1) % 80 + 1;
            if(next < delay) delay = next;
        }
    return delay;
}

static bool spawn_word(BWWordGame* words, BWGame* game, unsigned lane) {
    if(!words->count) return false;
    unsigned used = 0;
    for(uint32_t bits = words->used_words; bits; bits >>= 1)
        used += bits & 1;
    if(used >= 10) return false;
    unsigned first = next_random_word_index(game, words->count);
    /* First prefer different initial letters. If a theme lacks three different
     * initials, permit shared initials but never a complete-word prefix pair. */
    for(unsigned pass = 0; pass < 2; ++pass)
        for(unsigned candidate_offset = 0; candidate_offset < words->count; ++candidate_offset) {
            unsigned chosen = (first + candidate_offset) % words->count;
            const char* word = words->pool[chosen];
            bool conflict = false;
            if(words->used_words & (1UL << chosen)) continue;
            for(unsigned word_index = 0; word_index < 3; ++word_index)
                if(words->enemies[word_index].active) {
                    const char* other = words->pool[words->enemies[word_index].word];
                    if(bw_answers_conflict(word, other) || (!pass && word[0] == other[0]))
                        conflict = true;
                }
            if(words->length && !strncmp(word, words->input, words->length)) conflict = true;
            if(!conflict) {
                words->enemies[lane] = (BWWordEnemy){chosen, BW_WORD_COLUMNS - strlen(word), 1};
                words->used_words |= 1UL << chosen;
                words->error &= ~(1u << lane);
                if(!words->error) game->lock = 0;
                if(game->beam_ms && game->beam_lane == lane) game->beam_ms = 0;
                return true;
            }
        }
    return false;
}

static bool spawn_word_in_random_lane(BWWordGame* words, BWGame* game) {
    unsigned free[3], count = 0;
    for(unsigned word_index = 0; word_index < 3; ++word_index)
        if(!words->enemies[word_index].active) free[count++] = word_index;
    return count ? spawn_word(words, game, free[next_random_word_index(game, count)]) : false;
}

static void start_defense_wave(BWWordGame* words, BWGame* game, bool advance) {
    if(advance) {
        if(game->wave < 8) ++game->wave;
        if(words->round < 255) ++words->round;
    } else
        words->round = 1;
    words->used_words = 0;
    words->length = words->error = 0;
    words->input[0] = 0;
    game->motion = game->spawn = game->lock = 0;
    game->wave_hits = 0;
    game->beam_ms = 0;
    memset(words->enemies, 0, sizeof(words->enemies));
    memset(words->explosion_ms, 0, sizeof(words->explosion_ms));
    load_word_group(words, game, false);
    spawn_word_in_random_lane(words, game);
    ++words->revision;
}

static void show_wave_complete(BWWordGame* words, BWGame* game) {
    start_defense_wave(words, game, true);
    memset(words->enemies, 0, sizeof(words->enemies));
    words->used_words = 0;
    game->boss = 4;
    game->boss_ms = 1500;
}

static bool start_word_boss(BWWordGame* words, BWGame* game) {
    if(words->source == 3 || words->used_words == 0) return false;
    unsigned used = 0, chosen = BW_WORD_POOL, longest = 5;
    for(uint32_t bits = words->used_words; bits; bits >>= 1)
        used += bits & 1;
    if(used < 10) return false;
    for(unsigned word_index = 0; word_index < words->count; ++word_index)
        if(!(words->used_words & (1UL << word_index)) &&
           strlen(words->pool[word_index]) > longest) {
            chosen = word_index;
            longest = strlen(words->pool[word_index]);
        }
    if(chosen == BW_WORD_POOL) return false;
    words->used_words |= 1UL << chosen;
    words->enemies[1] = (BWWordEnemy){chosen, 5, 1};
    game->boss = 1;
    game->boss_ms = 12000 - 2000 * game->difficulty;
    game->lock = 0;
    words->error = 0;
    ++words->revision;
    return true;
}

static void build_synonym_board(BWWordGame* words, BWGame* game) {
    load_word_group(words, game, true);
    words->matches = words->eaten = 0;
    words->cursor = words->error = 0;
    ++words->round;
    if(words->count > 16) words->count = 16;
    words->related = words->count;
    /* Three group mates; the clue itself never appears as a selectable answer. */
    for(unsigned word_index = 0; word_index < 3; ++word_index)
        words->cells[word_index] = word_index + 1;
    words->matches = 7;
    unsigned added = 3;
    for(unsigned word_index = 0; word_index < 30 && added < 9; ++word_index) {
        const char* word = builtin_synonym_groups[word_index / 5][word_index % 5];
        unsigned before = words->count;
        if(words->source == 1 && bw_thesaurus_match(words->pool[0], word) != 0) continue;
        if(bw_words_add(words, word, strlen(word))) words->cells[added++] = before;
    }
    /* A pathological provider can reject every decoy. Fall back explicitly to
     * reviewed built-in groups rather than label an uncertain word "wrong". */
    if(added < 9) {
        unsigned topic = game->topic, round = words->round;
        game->topic = 0;
        build_synonym_board(words, game);
        game->topic = topic;
        words->round = round;
        words->source = 2;
        return;
    }
    for(unsigned word_index = 8; word_index > 0; --word_index) {
        unsigned other_cell = next_random_word_index(game, word_index + 1),
                 saved_cell = words->cells[word_index];
        words->cells[word_index] = words->cells[other_cell];
        words->cells[other_cell] = saved_cell;
        bool first_is_match = (words->matches >> word_index) & 1,
             second_is_match = (words->matches >> other_cell) & 1;
        if(first_is_match != second_is_match)
            words->matches ^= (1u << word_index) | (1u << other_cell);
    }
    ++words->revision;
}

void bw_words_start(BWWordGame* words, BWGame* game) {
    uint32_t revision = words->revision + 1;
    memset(words, 0, sizeof(*words));
    words->revision = revision;
    words->group_index = 0xffff;
    game->mode = BW_PLAY;
    game->lives = 3;
    game->score = game->hits = game->misses = game->elapsed = 0;
    game->motion = game->spawn = game->lock = 0;
    game->wave = game->wave_hits = game->boss = 0;
    game->beam_ms = game->boss_ms = 0;
    game->input[0] = 0;
    game->input_length = 0;
    if(game->activity == BW_ACTIVITY_WORD_HUNT)
        build_synonym_board(words, game);
    else
        start_defense_wave(words, game, false);
}

void bw_words_tick(BWWordGame* words, BWGame* game, uint32_t milliseconds) {
    if(game->mode != BW_PLAY || game->activity == BW_ACTIVITY_WORD_HUNT) return;
    if(milliseconds > 2000) milliseconds = 2000;
    if(game->boss == 4) {
        game->boss_ms = game->boss_ms > milliseconds ? game->boss_ms - milliseconds : 0;
        if(!game->boss_ms) {
            game->boss = 0;
            spawn_word_in_random_lane(words, game);
            ++words->revision;
        }
        return;
    }
    if(game->lock) {
        unsigned old = (game->lock - 1) / 60;
        game->lock = game->lock > milliseconds ? game->lock - milliseconds : 0;
        if(!game->lock) {
            words->error = 0;
            ++words->revision;
        } else if((game->lock - 1) / 60 != old)
            ++words->revision;
    }
    if(game->beam_ms) {
        game->beam_ms = game->beam_ms > milliseconds ? game->beam_ms - milliseconds : 0;
        if(!game->beam_ms) ++words->revision;
    }
    for(unsigned word_index = 0; word_index < 3; ++word_index)
        if(words->explosion_ms[word_index]) {
            unsigned old = (words->explosion_ms[word_index] - 1) / 80;
            words->explosion_ms[word_index] = words->explosion_ms[word_index] > milliseconds
                                                  ? words->explosion_ms[word_index] - milliseconds
                                                  : 0;
            if(!words->explosion_ms[word_index]) {
                words->enemies[word_index].active = 0;
                ++words->revision;
            } else if((words->explosion_ms[word_index] - 1u) / 80u != old)
                ++words->revision;
        }
    game->elapsed += milliseconds;
    game->motion += milliseconds;
    game->spawn += milliseconds;
    if(game->boss == 1 || game->boss == 2) {
        if(game->boss == 1) {
            game->boss_ms = game->boss_ms > milliseconds ? game->boss_ms - milliseconds : 0;
            ++words->revision;
            if(!game->boss_ms) {
                if(game->lives) --game->lives;
                if(!game->lives)
                    game->mode = BW_OVER;
                else
                    show_wave_complete(words, game);
            }
        } else if(!words->enemies[1].active)
            show_wave_complete(words, game);
        return;
    }
    unsigned period = bw_words_period(game), steps = game->motion / period;
    game->motion %= period;
    if(steps) {
        for(unsigned word_index = 0; word_index < 3; ++word_index)
            if(words->enemies[word_index].active == 1) {
                if(words->enemies[word_index].column <= steps) {
                    if(words->length && !strncmp(words->pool[words->enemies[word_index].word],
                                                 words->input, words->length)) {
                        words->length = words->error = 0;
                        words->input[0] = 0;
                    }
                    words->enemies[word_index].active = 0;
                    if(game->lives) --game->lives;
                } else
                    words->enemies[word_index].column -= steps;
            }
        if(!game->lives) {
            game->mode = BW_OVER;
            words->length = 0;
            words->input[0] = 0;
        }
        ++words->revision;
    }
    if(game->mode == BW_PLAY && game->spawn >= bw_words_spawn_period(game)) {
        game->spawn = 0;
        spawn_word_in_random_lane(words, game);
        ++words->revision;
    }
    if(game->mode == BW_PLAY) {
        bool active = false;
        for(unsigned word_index = 0; word_index < 3; ++word_index)
            if(words->enemies[word_index].active) active = true;
        if(!active) {
            unsigned used = 0;
            for(uint32_t bits = words->used_words; bits; bits >>= 1)
                used += bits & 1;
            if((used >= 10 || used >= words->count) && !start_word_boss(words, game))
                show_wave_complete(words, game);
        }
    }
}

static bool check_typed_word(BWWordGame* words, BWGame* game) {
    bool prefix = false;
    for(unsigned word_index = 0; word_index < 3; ++word_index)
        if(words->enemies[word_index].active == 1) {
            const char* word = words->pool[words->enemies[word_index].word];
            if(!strcmp(word, words->input)) {
                game->beam_lane = word_index;
                game->beam_x = words->enemies[word_index].column;
                game->beam_ms = 160;
                words->enemies[word_index].active = 2;
                words->explosion_ms[word_index] = 320;
                words->length = 0;
                words->input[0] = 0;
                words->error = 0;
                ++game->hits;
                game->score += bw_defense_points(game);
                if(game->boss == 1) {
                    game->score += bw_boss_bonus(game);
                    game->boss = 2;
                } else
                    ++game->wave_hits;
                return true;
            }
            if(!strncmp(word, words->input, words->length)) prefix = true;
        }
    return !words->length || prefix;
}

void bw_words_char(BWWordGame* words, BWGame* game, char character) {
    ++words->revision;
    if(character == 27) {
        if(game->mode == BW_PLAY)
            game->mode = BW_PAUSE;
        else
            game->mode = BW_MENU;
        return;
    }
    if(game->mode == BW_MENU || game->mode == BW_OVER) {
        if(character == '\r' || character == '\n') bw_words_start(words, game);
        return;
    }
    if(game->mode == BW_PAUSE) {
        if(character == ' ' || character == '\r' || character == '\n') game->mode = BW_PLAY;
        return;
    }
    if(game->boss == 4) {
        if(character == ' ' || character == '\r' || character == '\n') {
            game->boss = 0;
            game->boss_ms = 0;
            spawn_word_in_random_lane(words, game);
            ++words->revision;
        }
        return;
    }
    if(game->activity == BW_ACTIVITY_WORD_HUNT) {
        if(character != ' ' && character != '\r' && character != '\n') return;
        if((words->eaten >> words->cursor) & 1) return;
        if((words->matches >> words->cursor) & 1) {
            words->eaten |= 1u << words->cursor;
            ++game->hits;
            game->score += 10 * (game->difficulty + 1);
            words->error = 0;
            if((words->eaten & words->matches) == words->matches) build_synonym_board(words, game);
        } else {
            words->error = 1;
            ++game->misses;
            if(game->lives) --game->lives;
            if(!game->lives) game->mode = BW_OVER;
        }
        return;
    }
    if(character == ' ' && words->length == 0) {
        game->mode = BW_PAUSE;
        return;
    }
    if(game->boss == 2) return;
    if(character == '\b') {
        if(words->length) words->input[--words->length] = 0;
        words->error = 0;
        game->lock = 0;
        return;
    }
    if(words->source != 3 && character >= 'A' && character <= 'Z') character += 'a' - 'A';
    if(character >= 33 && character <= 126 && words->length < BW_WORD_LENGTH) {
        words->input[words->length++] = character;
        words->input[words->length] = 0;
        if(check_typed_word(words, game)) {
            if(!words->error) game->lock = 0;
        } else {
            words->input[--words->length] = 0;
            ++game->misses;
            words->error = 0;
            for(unsigned word_index = 0; word_index < 3; ++word_index)
                if(words->enemies[word_index].active == 1 &&
                   !strncmp(words->pool[words->enemies[word_index].word], words->input,
                            words->length))
                    words->error |= 1u << word_index;
            game->lock = words->error ? 360 : 0;
        }
    }
}

void bw_words_move(BWWordGame* words, const BWGame* game, int column_delta, int row_delta) {
    if(game->mode != BW_PLAY) return;
    int x = words->cursor % 3 + column_delta, y = words->cursor / 3 + row_delta;
    if(x >= 0 && x < 3 && y >= 0 && y < 3) {
        words->cursor = y * 3 + x;
        words->error = 0;
        ++words->revision;
    }
}

static void draw_fixed_text(BWCanvas* canvas, int x, int y, const char* word) {
    bw_text(canvas, x, y, word, 1);
}

unsigned bw_words_prefix(const BWWordGame* words, const char* word) {
    unsigned prefix_length = 0;
    while(prefix_length < words->length && word[prefix_length] &&
          word[prefix_length] == words->input[prefix_length])
        ++prefix_length;
    return prefix_length;
}

static unsigned longest_live_prefix(const BWWordGame* words) {
    unsigned best = 0;
    for(unsigned word_index = 0; word_index < 3; ++word_index)
        if(words->enemies[word_index].active == 1) {
            unsigned prefix_length =
                bw_words_prefix(words, words->pool[words->enemies[word_index].word]);
            if(prefix_length > best) best = prefix_length;
        }
    return best;
}

void bw_words_render(const BWWordGame* words, const BWGame* game, BWCanvas* canvas) {
    char number[12];
    bw_clear(canvas);
    if(game->boss == 4) {
        bw_wave_card(canvas, words->round, words->group_name, game->mode == BW_PAUSE);
        return;
    }
    if(game->activity == BW_ACTIVITY_WORD_HUNT) {
        draw_fixed_text(canvas, 1, 0, "Word Hunter");
        draw_fixed_text(canvas, 151, 0, "HP");
        bw_uint(number, game->lives);
        draw_fixed_text(canvas, 169, 0, number);
        draw_fixed_text(canvas, 189, 0, "Pts");
        bw_uint(number, game->score);
        draw_fixed_text(canvas, 213, 0, number);
        draw_fixed_text(canvas, 1, 9,
                        words->source == 1   ? "Thesaurus"
                        : words->source == 2 ? "Fallback"
                                             : "Built-in");
        draw_fixed_text(canvas, 82, 9, "Like:");
        draw_fixed_text(canvas, 118, 9, words->pool[0]);
        for(unsigned lane = 0; lane < 9; ++lane) {
            int x = (lane % 3) * 88, y = 21 + (lane / 3) * 12;
            if(!((words->eaten >> lane) & 1))
                draw_fixed_text(canvas, x + 4, y + 2, words->pool[words->cells[lane]]);
            if(lane == words->cursor) bw_rect(canvas, x, y, 86, 11);
        }
        draw_fixed_text(canvas, 1, 57, words->error ? "Not a synonym" : "Arrows + Space: collect");
    } else {
        unsigned best = longest_live_prefix(words);
        for(unsigned y = 0; y < 64; ++y)
            bw_pixel(canvas, BW_SIDEBAR - 1, y);
        bw_ui_text(canvas, 1, 1, "Defender");
        for(unsigned lane = 0; lane < game->lives; ++lane)
            bw_heart(canvas, 4 + lane * 16, 14);
        bw_ui_text(canvas, 1, 25, "Score");
        bw_uint(number, game->score);
        bw_ui_text(canvas, 3, 35, number);
        bw_ui_text(canvas, 1, 45, "Wave");
        bw_uint(number, words->round);
        bw_ui_text(canvas, 29, 45, number);
        bw_ui_text(canvas, 1, 55,
                   words->source == 1   ? "Thes."
                   : words->source == 2 ? "Fallback"
                   : words->source == 3 ? "Keys"
                                        : "Built-in");
        if(game->boss == 1 || game->boss == 2) {
            bw_boss_art(canvas);
            bw_boss_title(canvas, "Core");
        }
        for(unsigned lane = 0; lane < 3; ++lane) {
            int center = lane * 21 + 10;
            if(!game->boss) bw_rect(canvas, BW_SIDEBAR + 1, center - 3, 4, 7);
            if(words->enemies[lane].active) {
                const char* word = words->pool[words->enemies[lane].word];
                unsigned scale = (game->boss == 1 || game->boss == 2) ? 2 : 1;
                int x = scale == 2 ? 68 + (140 - (int)strlen(word) * 12) / 2
                                   : BW_WORD_ORIGIN + words->enemies[lane].column * 6;
                int y = scale == 2 ? 28 : center - 4 * scale;
                unsigned prefix = bw_words_prefix(words, word);
                if(scale == 2) {
                    bool cache_missing;
                    uint8_t* bitmap = bw_boss_cache_begin(word, 0, &cache_missing);
                    if(cache_missing) {
                        BWCanvas payload;
                        bw_canvas(&payload, bitmap, strlen(word) * 6, 8, 0, 0);
                        bw_text(&payload, 0, 0, word, 1);
                        bw_boss_cache_expand(strlen(word) * 6, 8, 2);
                    }
                    bw_bitmap(canvas, x, y, strlen(word) * 12, 16, bitmap);
                } else
                    bw_text(canvas, x, y, word, 1);

                if(words->enemies[lane].active == 2) {
                    BWEnemy effect = {0};
                    effect.active = 2;
                    effect.width = strlen(word) * 6 * scale;
                    effect.height = 8 * scale;
                    effect.explosion_ms = words->explosion_ms[lane];
                    bw_enemy_effect(&effect, canvas, x, y);
                } else {
                    if(prefix && prefix == best)
                        bw_invert(canvas, x, y, prefix * 6 * scale, 8 * scale);
                    if(game->lock && (words->error & (1u << lane)) &&
                       ((360 - game->lock) / 60) % 2 == 0)
                        bw_rect(canvas, x - 1, y - 1, strlen(word) * 6 * scale + 1, 8 * scale + 2);
                }
            }
        }
        if(game->beam_ms) {
            int y = game->beam_lane * 21 + 10, x = BW_WORD_ORIGIN + game->beam_x * 6;
            if(game->boss) {
                x = 68 +
                    (140 - (int)strlen(words->pool[words->enemies[game->beam_lane].word]) * 12) / 2;
                bw_boss_beam(canvas, 32, x);
            } else
                bw_boss_beam(canvas, y, x);
        }
        if(game->boss == 1) bw_boss_timer(canvas, game->boss_ms, 12000 - 2000 * game->difficulty);
    }
    if(game->mode == BW_PAUSE || game->mode == BW_OVER) {
        if(game->activity == BW_ACTIVITY_WORD_HUNT) {
            bw_erase(canvas, 32, 22, 200, 30);
            bw_rect(canvas, 32, 22, 200, 30);
            draw_fixed_text(canvas, 38, 25,
                            game->mode == BW_PAUSE ? "Paused - Space resumes"
                                                   : "Game over - Enter retries");
            draw_fixed_text(canvas, 38, 39, "Esc: practice menu");
        } else {
            bw_erase(canvas, 76, 14, 181, 37);
            bw_rect(canvas, 76, 14, 181, 37);
            bw_ui_text(canvas, 82, 18, game->mode == BW_PAUSE ? "PAUSED" : "BASE LOST");
            bw_ui_text(canvas, 82, 30, game->mode == BW_PAUSE ? "SPACE RESUME" : "ENTER RETRY");
            bw_ui_text(canvas, 82, 41, "ESC PRACTICE MENU");
        }
    }
}

static void write_row_text(char* row, unsigned x, const char* text) {
    while(*text && x < 39)
        row[x++] = *text++;
}

void bw_words_rows(const BWWordGame* words, const BWGame* game, char rows[4][40]) {
    char number[12];
    unsigned offset = words->source == 2 ? 9 : 6;
    memset(rows, ' ', 160);
    if(game->boss == 4) {
        write_row_text(rows[0], 0, game->mode == BW_PAUSE ? "Paused" : "Wave complete");
        write_row_text(rows[1], 0, "Next wave ");
        bw_uint(number, words->round);
        write_row_text(rows[1], 10, number);
        write_row_text(rows[2], 0, "Group: ");
        write_row_text(rows[2], 7, words->group_name);
        write_row_text(rows[3], 0, game->mode == BW_PAUSE ? "Space: resume" : "Enter: start");
        if(strlen(words->group_name) > 32) {
            memset(rows[3], ' ', 40);
            write_row_text(rows[3], 0, words->group_name + 32);
        }
        return;
    }
    write_row_text(rows[0], 0,
                   game->boss           ? "Boss"
                   : words->source == 1 ? "Thes"
                   : words->source == 2 ? "Fallback"
                   : words->source == 3 ? "Keys"
                                        : "Words");
    write_row_text(rows[0], offset, "HP:");
    bw_uint(number, game->lives);
    write_row_text(rows[0], offset + 3, number);
    write_row_text(rows[0], offset + 5, "P:");
    bw_uint(number, game->score);
    write_row_text(rows[0], offset + 7, number);
    if(game->activity == BW_ACTIVITY_WORD_HUNT) {
        write_row_text(rows[0], offset + 11, "Like:");
        write_row_text(rows[0], offset + 16, words->pool[0]);
        for(unsigned lane = 0; lane < 9; ++lane) {
            unsigned x = lane % 3 * 13, y = 1 + lane / 3;
            rows[y][x] = lane == words->cursor ? '[' : ' ';
            if(!((words->eaten >> lane) & 1))
                write_row_text(rows[y], x + 1, words->pool[words->cells[lane]]);
            rows[y][x + 11] = lane == words->cursor ? ']' : ' ';
            if(words->error && lane == words->cursor) rows[y][x] = '!';
        }
    } else {
        unsigned best = longest_live_prefix(words);
        write_row_text(rows[0], offset + 11, "Wave:");
        bw_uint(number, words->round);
        write_row_text(rows[0], offset + 16, number);
        for(unsigned lane = 0; lane < 3; ++lane) {
            rows[lane + 1][0] = '>';
            if(words->enemies[lane].active) {
                const char* word = words->pool[words->enemies[lane].word];
                unsigned x = 2 + words->enemies[lane].column;
                unsigned prefix = bw_words_prefix(words, word);
                if(words->enemies[lane].active == 2) {
                    unsigned phase = (320 - words->explosion_ms[lane]) / 80;
                    if(!phase)
                        write_row_text(rows[lane + 1], x, word);
                    else {
                        unsigned width = strlen(word);
                        write_row_text(rows[lane + 1], x + width / 2,
                                       phase == 1   ? "*"
                                       : phase == 2 ? "+"
                                                    : ".");
                    }
                    continue;
                }
                write_row_text(rows[lane + 1], x, word);
                if(prefix == best) {
                    for(unsigned character_index = 0; character_index < prefix; ++character_index)
                        rows[lane + 1][x + character_index] = word[character_index] - 'a' + 'A';
                }
                if(game->lock && (words->error & (1u << lane)) &&
                   ((360 - game->lock) / 60) % 2 == 0) {
                    rows[lane + 1][x - 1] = '[';
                    if(x + strlen(word) < 39) rows[lane + 1][x + strlen(word)] = ']';
                }
            }
        }
        if(game->beam_ms) {
            unsigned x = 2 + game->beam_x;
            for(unsigned character_index = 1; character_index < x; ++character_index)
                rows[game->beam_lane + 1][character_index] = '-';
        }
    }
    if(game->mode == BW_PAUSE || game->mode == BW_OVER) {
        memset(rows[1], ' ', 120);
        write_row_text(rows[1], 0,
                       game->mode == BW_PAUSE ? "Paused - Space resumes"
                                              : "Game over - Enter retries");
        write_row_text(rows[2], 0, "Escape: practice menu");
    }
}
