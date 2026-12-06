#include "MathExpression.h"
#define LIMIT 1000000L
static int parse_expression(BWMath* math, unsigned depth);
static void skip_spaces(BWMath* math) {
    while(*math->input == ' ')
        ++math->input;
}

static int create_node(BWMath* math, int kind, int left_index, int right_index) {
    BWNode* node;
    int node_index;
    if(math->used == BW_NODES) {
        math->error = true;
        return 0;
    }
    node_index = math->used++;
    node = &math->nodes[node_index];
    node->kind = kind;
    node->left = left_index;
    node->right = right_index;
    node->numerator = 0;
    node->denominator = 1;
    return node_index;
}

static int parse_primary(BWMath* math, unsigned depth) {
    int node_index;
    int32_t value = 0;
    if(depth > 12) {
        math->error = true;
        return 0;
    }
    skip_spaces(math);
    if(*math->input == '(') {
        ++math->input;
        node_index = parse_expression(math, depth + 1);
        skip_spaces(math);
        if(*math->input != ')') {
            math->error = true;
            return 0;
        }
        ++math->input;
        return create_node(math, '(', node_index, -1);
    }
    if(*math->input < '0' || *math->input > '9') {
        math->error = true;
        return 0;
    }
    while(*math->input >= '0' && *math->input <= '9') {
        if(value > (LIMIT - (*math->input - '0')) / 10) {
            math->error = true;
            return 0;
        }
        value = value * 10 + *math->input++ - '0';
    }
    node_index = create_node(math, 'n', -1, -1);
    math->nodes[node_index].numerator = value;
    return node_index;
}

static int parse_unary(BWMath* math, unsigned depth);
static int parse_power(BWMath* math, unsigned depth) {
    int base_index = parse_primary(math, depth), exponent_index;
    skip_spaces(math);
    if(!math->error && *math->input == '^') {
        ++math->input;
        exponent_index = parse_unary(math, depth + 1);
        base_index = create_node(math, '^', base_index, exponent_index);
    }
    return base_index;
}

static int parse_unary(BWMath* math, unsigned depth) {
    skip_spaces(math);
    if(depth > 12) {
        math->error = true;
        return 0;
    }
    if(*math->input == '-') {
        int operand_index;
        ++math->input;
        operand_index = parse_unary(math, depth + 1);
        return create_node(math, '~', operand_index, -1);
    }
    return parse_power(math, depth);
}

static int parse_product(BWMath* math, unsigned depth) {
    int left_index = parse_unary(math, depth), right_index;
    char operation;
    skip_spaces(math);
    while(!math->error && (*math->input == '*' || *math->input == '/')) {
        operation = *math->input++;
        right_index = parse_unary(math, depth);
        left_index = create_node(math, operation, left_index, right_index);
        skip_spaces(math);
    }
    return left_index;
}

static int parse_expression(BWMath* math, unsigned depth) {
    int left_index = parse_product(math, depth), right_index;
    char operation;
    skip_spaces(math);
    while(!math->error && (*math->input == '+' || *math->input == '-')) {
        operation = *math->input++;
        right_index = parse_product(math, depth);
        left_index = create_node(math, operation, left_index, right_index);
        skip_spaces(math);
    }
    return left_index;
}

static int32_t absolute_value(int32_t value) {
    return value < 0 ? -value : value;
}

static int32_t greatest_common_divisor(int32_t first, int32_t second) {
    int32_t remainder;
    first = absolute_value(first);
    while(second) {
        remainder = first % second;
        first = second;
        second = remainder;
    }
    return first;
}
/* Check before multiplying: no signed overflow, including on 32-bit 68k. */
static bool multiply_checked(int32_t left_value, int32_t right_value, int32_t* result) {
    if(right_value && absolute_value(left_value) > LIMIT / absolute_value(right_value))
        return false;
    *result = left_value * right_value;
    return true;
}

static bool evaluate_node(BWMath* math, int node_index) {
    BWNode *node = &math->nodes[node_index], *left_node, *right_node;
    int32_t numerator, denominator, right_numerator, right_denominator, divisor;
    unsigned factor_index;
    if(node->kind == 'n') return true;
    if(!evaluate_node(math, node->left)) return false;
    left_node = &math->nodes[node->left];
    if(node->kind == '(' || node->kind == '~') {
        node->numerator = node->kind == '~' ? -left_node->numerator : left_node->numerator;
        node->denominator = left_node->denominator;
        return true;
    }
    if(!evaluate_node(math, node->right)) return false;
    right_node = &math->nodes[node->right];
    switch(node->kind) {
    case '+':
    case '-':
        divisor = greatest_common_divisor(left_node->denominator, right_node->denominator);
        if(!multiply_checked(left_node->numerator, right_node->denominator / divisor,
                             &right_numerator) ||
           !multiply_checked(right_node->numerator, left_node->denominator / divisor,
                             &right_denominator) ||
           !multiply_checked(left_node->denominator, right_node->denominator / divisor,
                             &denominator))
            return false;
        numerator = node->kind == '+' ? right_numerator + right_denominator
                                      : right_numerator - right_denominator;
        if(absolute_value(numerator) > LIMIT) return false;
        break;
    case '*':
    case '/':
        right_numerator = right_node->numerator;
        right_denominator = right_node->denominator;
        if(node->kind == '/') {
            if(!right_numerator) return false;
            numerator = right_numerator;
            right_numerator = right_denominator;
            right_denominator = numerator;
        }
        numerator = left_node->numerator;
        denominator = left_node->denominator;
        if(right_denominator < 0) {
            right_denominator = -right_denominator;
            right_numerator = -right_numerator;
        }
        divisor = greatest_common_divisor(numerator, right_denominator);
        numerator /= divisor;
        right_denominator /= divisor;
        divisor = greatest_common_divisor(right_numerator, denominator);
        right_numerator /= divisor;
        denominator /= divisor;
        if(!multiply_checked(numerator, right_numerator, &numerator) ||
           !multiply_checked(denominator, right_denominator, &denominator))
            return false;
        break;
    case '^':
        if(right_node->denominator != 1 || absolute_value(right_node->numerator) > 12 ||
           (!left_node->numerator && right_node->numerator <= 0))
            return false;
        right_numerator = right_node->numerator < 0 ? left_node->denominator : left_node->numerator;
        right_denominator =
            right_node->numerator < 0 ? left_node->numerator : left_node->denominator;
        numerator = denominator = 1;
        for(factor_index = 0; factor_index < (unsigned)absolute_value(right_node->numerator);
            ++factor_index)
            if(!multiply_checked(numerator, right_numerator, &numerator) ||
               !multiply_checked(denominator, right_denominator, &denominator))
                return false;
        if(denominator < 0) {
            numerator = -numerator;
            denominator = -denominator;
        }
        break;
    default:
        return false;
    }
    divisor = greatest_common_divisor(numerator, denominator);
    node->numerator = numerator / divisor;
    node->denominator = denominator / divisor;
    return true;
}

static unsigned maximum(unsigned first, unsigned second) {
    return first > second ? first : second;
}

static void measure_node(BWMath* math, int node_index, unsigned small) {
    BWNode *node = &math->nodes[node_index], *left_node, *right_node;
    unsigned glyph_advance = small ? 4 : 6, glyph_height = small ? 5 : 7;
    char number_text[12];
    unsigned length = 0;
    node->small = small;
    if(node->kind == 'n') {
        bw_uint(number_text, node->numerator);
        while(number_text[length])
            ++length;
        node->width = length * glyph_advance - 1;
        node->ascent = glyph_height;
        node->descent = 0;
        return;
    }
    measure_node(math, node->left, small);
    left_node = &math->nodes[node->left];
    if(node->kind == '(' || node->kind == '~') {
        node->width = left_node->width + glyph_advance * (node->kind == '(' ? 2 : 1);
        node->ascent = left_node->ascent;
        node->descent = left_node->descent;
        return;
    }
    measure_node(math, node->right, node->kind == '^' ? 1 : small);
    right_node = &math->nodes[node->right];
    if(node->kind == '^') {
        node->width = left_node->width + right_node->width + 1;
        node->ascent = left_node->ascent + right_node->ascent + right_node->descent - 1;
        node->descent = left_node->descent;
    } else if(node->kind == '/') {
        node->width = maximum(left_node->width, right_node->width) + 4;
        node->ascent = left_node->ascent + left_node->descent + 2 + (glyph_height + 1) / 2;
        node->descent = right_node->ascent + right_node->descent + 3 - (glyph_height + 1) / 2;
    } else {
        node->width = left_node->width + right_node->width + glyph_advance + 4;
        node->ascent = maximum(left_node->ascent, right_node->ascent);
        node->descent = maximum(left_node->descent, right_node->descent);
    }
}

static bool parse_math(BWMath* math, const char* input, bool check_value) {
    unsigned length = 0;
    while(input[length] && length < BW_EXPR_LEN)
        ++length;
    math->used = 0;
    math->error = false;
    math->input = input;
    math->root = 0;
    if(!length || length == BW_EXPR_LEN) {
        math->error = true;
        return false;
    }
    math->root = parse_expression(math, 0);
    skip_spaces(math);
    if(math->error || *math->input || (check_value && !evaluate_node(math, math->root))) {
        math->error = true;
        return false;
    }
    measure_node(math, math->root, 0);
    return true;
}

bool bw_parse(BWMath* math, const char* input) {
    return parse_math(math, input, true);
}

bool bw_math_layout(BWMath* math, const char* input) {
    return parse_math(math, input, false);
}

bool bw_answer(const BWMath* math, uint32_t* answer) {
    const BWNode* node = &math->nodes[math->root];
    if(math->error || node->denominator != 1 || node->numerator < 0 || node->numerator > 9999)
        return false;
    *answer = node->numerator;
    return true;
}

static void draw_node(const BWMath* math, int node_index, BWCanvas* canvas, int x, int baseline) {
    const BWNode *node = &math->nodes[node_index], *left_node, *right_node;
    unsigned glyph_advance = node->small ? 4 : 6, digit_index;
    char number_text[12];
    int top;
    if(node->kind == 'n') {
        bw_uint(number_text, node->numerator);
        for(digit_index = 0; number_text[digit_index]; ++digit_index)
            bw_glyph(canvas, x + digit_index * glyph_advance, baseline - node->ascent,
                     number_text[digit_index], node->small);
        return;
    }
    left_node = &math->nodes[node->left];
    top = baseline - (node->small ? 5 : 7);
    if(node->kind == '(' || node->kind == '~') {
        if(node->kind == '(')
            bw_parenthesis(canvas, x, baseline - left_node->ascent,
                           left_node->ascent + left_node->descent, false, node->small);
        else
            bw_glyph(canvas, x, top, '-', node->small);
        draw_node(math, node->left, canvas, x + glyph_advance, baseline);
        if(node->kind == '(')
            bw_parenthesis(canvas, x + glyph_advance + left_node->width,
                           baseline - left_node->ascent, left_node->ascent + left_node->descent,
                           true, node->small);
        return;
    }
    right_node = &math->nodes[node->right];
    if(node->kind == '/') {
        unsigned axis = node->small ? 3 : 4;
        draw_node(math, node->left, canvas, x + (node->width - left_node->width) / 2,
                  baseline - axis - 2 - left_node->descent);
        bw_line(canvas, x, baseline - axis, node->width);
        draw_node(math, node->right, canvas, x + (node->width - right_node->width) / 2,
                  baseline - axis + 3 + right_node->ascent);
    } else if(node->kind == '^') {
        draw_node(math, node->left, canvas, x, baseline);
        draw_node(math, node->right, canvas, x + left_node->width + 1,
                  baseline - left_node->ascent + 1 - right_node->descent);
    } else {
        draw_node(math, node->left, canvas, x, baseline);
        bw_glyph(canvas, x + left_node->width + 2, top, node->kind, node->small);
        draw_node(math, node->right, canvas, x + left_node->width + glyph_advance + 4, baseline);
    }
}

void bw_math_draw(const BWMath* math, BWCanvas* c, int x, int y) {
    if(!math->error) draw_node(math, math->root, c, x, y + math->nodes[math->root].ascent);
}
