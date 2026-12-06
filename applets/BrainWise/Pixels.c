#include "Pixels.h"
#include <string.h>
#ifndef __m68k__
static uint8_t host_storage[896];
static uint8_t* render_storage = host_storage;
#else
static uint8_t* render_storage;
#endif
#define boss_key ((char*)(render_storage + 576))
static unsigned boss_frame;
static bool boss_valid;
void bw_boss_cache_reset(void) {
    boss_valid = false;
}

void bw_render_bind(uint8_t* storage) {
    render_storage = storage;
    bw_boss_cache_reset();
}

uint8_t* bw_render_payload_scratch(void) {
    return render_storage;
}

uint8_t* bw_render_scratch(void) {
    return render_storage + 632;
}

uint8_t* bw_boss_cache_begin(const char* key, unsigned frame, bool* build) {
    *build = !boss_valid || boss_frame != frame || strcmp(key, boss_key);
    if(*build) {
        strcpy(boss_key, key);
        boss_frame = frame;
        boss_valid = true;
        memset(render_storage, 0, 576);
    }
    return render_storage;
}

void bw_boss_cache_expand(unsigned width, unsigned height, unsigned scale) {
    if(scale == 1) return;
    /* Expand backwards so destination writes cannot destroy unread source bits. */
    for(int y = height - 1; y >= 0; --y)
        for(int x = width - 1; x >= 0; --x) {
            bool on = render_storage[(y / 8) * width + x] & (1u << (y & 7));
            for(unsigned dy = 0; dy < scale; ++dy)
                for(unsigned dx = 0; dx < scale; ++dx) {
                    unsigned pixel_y = y * scale + dy, pixel_x = x * scale + dx,
                             offset = pixel_y / 8 * width * scale + pixel_x;
                    uint8_t mask = 1u << (pixel_y & 7);
                    if(on)
                        render_storage[offset] |= mask;
                    else
                        render_storage[offset] &= ~mask;
                }
        }
}

/* Original 5x7 pixel alphabet, stored as rows. No runtime font dependency. */
static const uint8_t digit_glyphs[10][7] = {
    {14, 17, 19, 21, 25, 17, 14}, {4, 12, 4, 4, 4, 4, 14},  {14, 17, 1, 2, 4, 8, 31},
    {30, 1, 1, 14, 1, 1, 30},     {2, 6, 10, 18, 31, 2, 2}, {31, 16, 16, 30, 1, 1, 30},
    {14, 16, 16, 30, 17, 17, 14}, {31, 1, 2, 4, 8, 8, 8},   {14, 17, 17, 14, 17, 17, 14},
    {14, 17, 17, 15, 1, 1, 14}};
static const uint8_t uppercase_glyphs[26][7] = {
    {14, 17, 17, 31, 17, 17, 17}, {30, 17, 17, 30, 17, 17, 30}, {14, 17, 16, 16, 16, 17, 14},
    {30, 17, 17, 17, 17, 17, 30}, {31, 16, 16, 30, 16, 16, 31}, {31, 16, 16, 30, 16, 16, 16},
    {14, 17, 16, 23, 17, 17, 15}, {17, 17, 17, 31, 17, 17, 17}, {14, 4, 4, 4, 4, 4, 14},
    {7, 2, 2, 2, 18, 18, 12},     {17, 18, 20, 24, 20, 18, 17}, {16, 16, 16, 16, 16, 16, 31},
    {17, 27, 21, 21, 17, 17, 17}, {17, 25, 21, 19, 17, 17, 17}, {14, 17, 17, 17, 17, 17, 14},
    {30, 17, 17, 30, 16, 16, 16}, {14, 17, 17, 17, 21, 18, 13}, {30, 17, 17, 30, 20, 18, 17},
    {15, 16, 16, 14, 1, 1, 30},   {31, 4, 4, 4, 4, 4, 4},       {17, 17, 17, 17, 17, 17, 14},
    {17, 17, 17, 17, 17, 10, 4},  {17, 17, 17, 21, 21, 21, 10}, {17, 17, 10, 4, 10, 17, 17},
    {17, 17, 10, 4, 4, 4, 4},     {31, 1, 2, 4, 8, 16, 31}};
static const uint8_t small_digit_glyphs[10][5] = {
    {7, 5, 5, 5, 7}, {2, 6, 2, 2, 7}, {7, 1, 7, 4, 7}, {7, 1, 7, 1, 7}, {5, 5, 7, 1, 1},
    {7, 4, 7, 1, 7}, {7, 4, 7, 5, 7}, {7, 1, 1, 1, 1}, {7, 5, 7, 5, 7}, {7, 5, 7, 1, 7}};
static const uint8_t lowercase_glyphs[26][7] = {
    {0, 0, 14, 1, 15, 17, 15},  {16, 16, 30, 17, 17, 17, 30}, {0, 0, 14, 16, 16, 17, 14},
    {1, 1, 15, 17, 17, 17, 15}, {0, 0, 14, 17, 31, 16, 14},   {6, 9, 8, 28, 8, 8, 8},
    {0, 15, 17, 17, 15, 1, 14}, {16, 16, 30, 17, 17, 17, 17}, {4, 0, 12, 4, 4, 4, 14},
    {2, 0, 6, 2, 2, 18, 12},    {16, 16, 18, 20, 24, 20, 18}, {12, 4, 4, 4, 4, 4, 14},
    {0, 0, 26, 21, 21, 21, 21}, {0, 0, 30, 17, 17, 17, 17},   {0, 0, 14, 17, 17, 17, 14},
    {0, 0, 30, 17, 30, 16, 16}, {0, 0, 15, 17, 15, 1, 1},     {0, 0, 22, 25, 16, 16, 16},
    {0, 0, 15, 16, 14, 1, 30},  {8, 8, 28, 8, 8, 9, 6},       {0, 0, 17, 17, 17, 19, 13},
    {0, 0, 17, 17, 17, 10, 4},  {0, 0, 17, 17, 21, 21, 10},   {0, 0, 17, 10, 4, 10, 17},
    {0, 0, 17, 17, 15, 1, 14},  {0, 0, 31, 2, 4, 8, 31}};
/* Only the small label letters currently needed: P A n o i t s w e r. */
static const uint8_t small_label_glyphs[10][5] = {
    {6, 5, 6, 4, 4}, {2, 5, 7, 5, 5}, {0, 6, 5, 5, 5}, {0, 2, 5, 5, 2}, {2, 0, 2, 2, 2},
    {2, 7, 2, 2, 3}, {0, 3, 6, 1, 6}, {0, 5, 5, 7, 7}, {0, 2, 5, 6, 3}, {0, 6, 5, 4, 4}};
static unsigned small_glyph_row(char character, unsigned y) {
    const char* label_characters = "PAnoitswer";
    unsigned index;
    if(character >= '0' && character <= '9') return small_digit_glyphs[character - '0'][y];
    for(index = 0; label_characters[index]; ++index)
        if(character == label_characters[index]) return small_label_glyphs[index][y];
    if(character == ':') return y == 1 || y == 3 ? 2 : 0;
    return 0;
}

static const char punctuation_characters[] = "\"$%&',;<?@[\\]^`{|}~";
static const uint8_t punctuation_glyphs[][7] = {
    {10, 10, 10, 0, 0, 0, 0},     {4, 15, 20, 14, 5, 30, 4}, {17, 18, 4, 8, 19, 17, 0},
    {12, 18, 20, 8, 21, 18, 13},  {4, 4, 8, 0, 0, 0, 0},     {0, 0, 0, 0, 4, 4, 8},
    {0, 4, 4, 0, 4, 4, 8},        {0, 2, 4, 8, 4, 2, 0},     {14, 17, 1, 2, 4, 0, 4},
    {14, 17, 23, 21, 23, 16, 14}, {14, 8, 8, 8, 8, 8, 14},   {16, 16, 8, 4, 4, 2, 1},
    {14, 2, 2, 2, 2, 2, 14},      {4, 10, 17, 0, 0, 0, 0},   {8, 4, 2, 0, 0, 0, 0},
    {2, 4, 4, 8, 4, 4, 2},        {4, 4, 4, 4, 4, 4, 4},     {8, 4, 4, 2, 4, 4, 8},
    {0, 0, 8, 21, 2, 0, 0},
};
static unsigned glyph_row(char character, unsigned y) {
    if(character >= '0' && character <= '9') return digit_glyphs[character - '0'][y];
    if(character >= 'a' && character <= 'z') return lowercase_glyphs[character - 'a'][y];
    if(character >= 'A' && character <= 'Z') return uppercase_glyphs[character - 'A'][y];
    switch(character) {
    case '+':
        return y == 3 ? 31 : (y >= 1 && y <= 5 ? 4 : 0);
    case '-':
        return y == 3 ? 31 : 0;
    case '*':
        return y == 1 || y == 5 ? 17 : (y == 2 || y == 4 ? 10 : (y == 3 ? 4 : 0));
    case '/':
        return 1u << (y < 2 ? 0 : y < 3 ? 1 : y < 5 ? 2 : y < 6 ? 3 : 4);
    case '(':
        return y == 0 || y == 6 ? 2 : (y == 1 || y == 5 ? 4 : 8);
    case ')':
        return y == 0 || y == 6 ? 8 : (y == 1 || y == 5 ? 4 : 2);
    case '=':
        return y == 2 || y == 4 ? 31 : 0;
    case '>':
        return y == 1 || y == 5 ? 8 : (y == 2 || y == 4 ? 4 : (y == 3 ? 2 : 0));
    case ':':
        return y == 2 || y == 5 ? 4 : 0;
    case '.':
        return y == 6 ? 4 : 0;
    case '_':
        return y == 6 ? 31 : 0;
    case '#':
        return y == 2 || y == 4 ? 31 : 10;
    case '!':
        return y < 4 || y == 6 ? 4 : 0;
    default:
        for(unsigned index = 0; punctuation_characters[index]; ++index)
            if(character == punctuation_characters[index]) return punctuation_glyphs[index][y];
        return 0;
    }
}

void bw_canvas(BWCanvas* canvas, uint8_t* bits, unsigned width, unsigned height, int x, int y) {
    canvas->bits = bits;
    canvas->width = width;
    canvas->height = height;
    canvas->x = x;
    canvas->y = y;
}

void bw_clear(BWCanvas* canvas) {
    unsigned index;
    for(index = 0; index < canvas->width * ((canvas->height + 7u) / 8); ++index)
        canvas->bits[index] = 0;
}

void bw_pixel(BWCanvas* canvas, int x, int y) {
    x -= canvas->x;
    y -= canvas->y;
    if(x >= 0 && x < canvas->width && y >= 0 && y < canvas->height)
        canvas->bits[(y / 8) * canvas->width + x] |= 1u << (y & 7);
}

static void change_rectangle(BWCanvas* canvas, int x, int y, int width, int height,
                             unsigned invert) {
    int pixel_x, pixel_y, left = x > canvas->x ? x : canvas->x, top = y > canvas->y ? y : canvas->y;
    int right = x + width < canvas->x + canvas->width ? x + width : canvas->x + canvas->width;
    int bottom = y + height < canvas->y + canvas->height ? y + height : canvas->y + canvas->height;
    for(pixel_y = top; pixel_y < bottom; ++pixel_y)
        for(pixel_x = left; pixel_x < right; ++pixel_x) {
            int dx = pixel_x - canvas->x, dy = pixel_y - canvas->y;
            unsigned offset = (dy / 8) * canvas->width + dx;
            uint8_t bit = 1u << (dy & 7);
            if(invert)
                canvas->bits[offset] ^= bit;
            else
                canvas->bits[offset] &= ~bit;
        }
}

void bw_erase(BWCanvas* canvas, int x, int y, int width, int height) {
    change_rectangle(canvas, x, y, width, height, 0);
}

void bw_invert(BWCanvas* canvas, int x, int y, int width, int height) {
    change_rectangle(canvas, x, y, width, height, 1);
}

void bw_bitmap(BWCanvas* canvas, int x, int y, unsigned width, unsigned height,
               const uint8_t* bits) {
    int pixel_x, pixel_y, left = x > canvas->x ? x : canvas->x, top = y > canvas->y ? y : canvas->y;
    int right =
        x + (int)width < canvas->x + canvas->width ? x + (int)width : canvas->x + canvas->width;
    int bottom =
        y + (int)height < canvas->y + canvas->height ? y + (int)height : canvas->y + canvas->height;
    for(pixel_y = top; pixel_y < bottom; ++pixel_y)
        for(pixel_x = left; pixel_x < right; ++pixel_x)
            if(bits[((pixel_y - y) / 8) * width + pixel_x - x] & (1u << ((pixel_y - y) & 7)))
                bw_pixel(canvas, pixel_x, pixel_y);
}

void bw_line(BWCanvas* canvas, int x, int y, int width) {
    int index;
    for(index = 0; index < width; ++index)
        bw_pixel(canvas, x + index, y);
}

void bw_rect(BWCanvas* canvas, int x, int y, int width, int height) {
    int index;
    bw_line(canvas, x, y, width);
    bw_line(canvas, x, y + height - 1, width);
    for(index = 1; index < height - 1; ++index) {
        bw_pixel(canvas, x, y + index);
        bw_pixel(canvas, x + width - 1, y + index);
    }
}

void bw_text(BWCanvas* canvas, int x, int y, const char* text, unsigned scale) {
    unsigned glyph_y, glyph_x, scale_y, scale_x, bits;
    if(y + 7 * (int)scale <= canvas->y || y >= canvas->y + canvas->height) return;
    while(*text) {
        for(glyph_y = 0; glyph_y < 7; ++glyph_y) {
            bits = glyph_row(*text, glyph_y);
            for(glyph_x = 0; glyph_x < 5; ++glyph_x)
                if(bits & (16u >> glyph_x))
                    for(scale_y = 0; scale_y < scale; ++scale_y)
                        for(scale_x = 0; scale_x < scale; ++scale_x)
                            bw_pixel(canvas, x + glyph_x * scale + scale_y,
                                     y + glyph_y * scale + scale_x);
        }
        ++text;
        x += 6 * scale;
    }
}

void bw_glyph(BWCanvas* canvas, int x, int y, char character, unsigned small) {
    unsigned glyph_y, glyph_x, row_bits;
    if(!small) {
        char text[2] = {character, 0};
        bw_text(canvas, x, y, text, 1);
        return;
    }
    for(glyph_y = 0; glyph_y < 5; ++glyph_y) {
        row_bits =
            character >= '0' && character <= '9' ? small_digit_glyphs[character - '0'][glyph_y] : 0;
        if(character == '+') row_bits = glyph_y == 2 ? 7 : (glyph_y == 1 || glyph_y == 3 ? 2 : 0);
        if(character == '-') row_bits = glyph_y == 2 ? 7 : 0;
        if(character == '*') row_bits = glyph_y == 1 || glyph_y == 3 ? 5 : (glyph_y == 2 ? 2 : 0);
        if(character == '(') row_bits = glyph_y == 0 || glyph_y == 4 ? 1 : 2;
        if(character == ')') row_bits = glyph_y == 0 || glyph_y == 4 ? 4 : 2;
        for(glyph_x = 0; glyph_x < 3; ++glyph_x)
            if(row_bits & (4u >> glyph_x)) bw_pixel(canvas, x + glyph_x, y + glyph_y);
    }
}

void bw_ui_text(BWCanvas* canvas, int x, int y, const char* text) {
    unsigned glyph_y, glyph_x, used, left, right;
    if(y + 7 <= canvas->y || y >= canvas->y + canvas->height) return;
    while(*text) {
        used = 0;
        for(glyph_y = 0; glyph_y < 7; ++glyph_y)
            used |= glyph_row(*text, glyph_y);
        if(!used) {
            x += 3;
            ++text;
            continue;
        }
        left = 0;
        while(!(used & (16u >> left)))
            ++left;
        right = 4;
        while(!(used & (16u >> right)))
            --right;
        if(*text >= '0' && *text <= '9') {
            left = 0;
            right = 4;
        }
        for(glyph_y = 0; glyph_y < 7; ++glyph_y)
            for(glyph_x = left; glyph_x <= right; ++glyph_x)
                if(glyph_row(*text, glyph_y) & (16u >> glyph_x))
                    bw_pixel(canvas, x + glyph_x - left, y + glyph_y);
        x += right - left + 2;
        ++text;
    }
}

void bw_small_text(BWCanvas* canvas, int x, int y, const char* text) {
    unsigned glyph_y, glyph_x, used, left, right;
    if(y + 5 <= canvas->y || y >= canvas->y + canvas->height) return;
    while(*text) {
        used = 0;
        for(glyph_y = 0; glyph_y < 5; ++glyph_y)
            used |= small_glyph_row(*text, glyph_y);
        if(!used) {
            x += 2;
            ++text;
            continue;
        }
        left = 0;
        while(!(used & (4u >> left)))
            ++left;
        right = 2;
        while(!(used & (4u >> right)))
            --right;
        if(*text >= '0' && *text <= '9') {
            left = 0;
            right = 2;
        }
        for(glyph_y = 0; glyph_y < 5; ++glyph_y)
            for(glyph_x = left; glyph_x <= right; ++glyph_x)
                if(small_glyph_row(*text, glyph_y) & (4u >> glyph_x))
                    bw_pixel(canvas, x + glyph_x - left, y + glyph_y);
        x += right - left + 2;
        ++text;
    }
}

void bw_parenthesis(BWCanvas* canvas, int x, int y, unsigned height, bool closing, unsigned small) {
    unsigned pixel_y, width = small ? 3 : 5;
    for(pixel_y = 0; pixel_y < height; ++pixel_y) {
        unsigned column = pixel_y == 0 || pixel_y + 1 == height
                              ? (small ? 2 : 3)
                              : (!small && (pixel_y == 1 || pixel_y + 2 == height) ? 2 : 1);
        if(closing) column = width - 1 - column;
        bw_pixel(canvas, x + column, y + pixel_y);
    }
}

void bw_heart(BWCanvas* canvas, int x, int y) {
    static const uint8_t heart[7] = {0x36, 0x7f, 0x7f, 0x7f, 0x3e, 0x1c, 0x08};
    unsigned pixel_x, pixel_y;
    for(pixel_y = 0; pixel_y < 7; ++pixel_y)
        for(pixel_x = 0; pixel_x < 7; ++pixel_x)
            if(heart[pixel_y] & (0x40u >> pixel_x)) bw_pixel(canvas, x + pixel_x, y + pixel_y);
}

void bw_uint(char* out, uint32_t value) {
    char rev[10];
    unsigned index = 0, j = 0;
    do {
        rev[index++] = (char)('0' + value % 10);
        value /= 10;
    } while(value);
    while(index)
        out[j++] = rev[--index];
    out[j] = 0;
}

void bw_wave_card(BWCanvas* canvas, unsigned wave, const char* group, bool paused) {
    char number[12];
    bw_clear(canvas);
    bw_ui_text(canvas, 12, 3, paused ? "Paused" : "Wave complete");
    bw_ui_text(canvas, 12, 18, "Next wave");
    bw_uint(number, wave);
    bw_ui_text(canvas, 76, 18, number);
    const char* prefix = "Group: ";
    for(unsigned index = 0; index < 7; ++index)
        bw_glyph(canvas, 6 + index * 6, 32, prefix[index], 0);
    for(unsigned index = 0; group[index] && index < 73; ++index) {
        unsigned slot = index + 7;
        bw_glyph(canvas, 6 + (slot % 40) * 6, 32 + (slot / 40) * 10, group[index], 0);
    }
    bw_ui_text(canvas, 12, 55, paused ? "Space: resume" : "Enter: start");
}

/* Shared Defender carrier and boss chrome; payloads supply their own layout. */
void bw_boss_art(BWCanvas* canvas) {
    bw_rect(canvas, 220, 20, 35, 25);
    bw_rect(canvas, 225, 25, 7, 6);
    bw_rect(canvas, 243, 25, 7, 6);
    bw_line(canvas, 228, 38, 19);
    bw_line(canvas, 236, 14, 1);
    bw_rect(canvas, 233, 11, 7, 4);
}

void bw_boss_title(BWCanvas* canvas, const char* title) {
    bw_ui_text(canvas, 84, 1, title);
}

void bw_boss_timer(BWCanvas* canvas, unsigned remaining, unsigned total) {
    bw_rect(canvas, 60, 61, 146, 3);
    bw_line(canvas, 61, 62, 144UL * remaining / total);
}

void bw_boss_beam(BWCanvas* canvas, int y, int end) {
    for(int dy = -1; dy <= 1; ++dy)
        bw_line(canvas, 60, y + dy, end - 60);
}
