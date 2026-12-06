#ifndef BRAINWISE_MATH_EXPRESSION_H
#define BRAINWISE_MATH_EXPRESSION_H
#include "Pixels.h"
#include <stdbool.h>
#define BW_NODES 40
#define BW_EXPR_LEN 48
typedef struct {
    int32_t numerator, denominator;
    uint16_t width, ascent, descent;
    int8_t left, right;
    uint8_t kind, small;
} BWNode;
typedef struct {
    BWNode nodes[BW_NODES];
    unsigned used;
    int root;
    const char* input;
    bool error;
} BWMath;
/* Bounded infix: integers, + - * / ^, unary minus, parentheses.
 * Powers bind right-to-left, above unary minus. Slash renders as a fraction.
 * Evaluation uses exact reduced rationals, limited to +/-1,000,000 and
 * denominators <=1,000,000; integer exponents -12..12. Zero cannot have
 * a zero or negative exponent. Negative powers retain exact fractions. */
bool bw_parse(BWMath* math, const char* input);
/* Syntax/layout only for previously validated enemy expressions. Avoid
 * recalculating the answer when regenerating pixels during animation. */
bool bw_math_layout(BWMath* math, const char* input);
bool bw_answer(const BWMath* math, uint32_t* answer);
void bw_math_draw(const BWMath* math, BWCanvas* canvas, int x, int y);
#endif
