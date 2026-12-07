#include "os3k.h"

SmallListAction SmallListDecode(uint32_t message, uint32_t parameter) {
    if(message == MSG_CHAR) {
        if(parameter == '\r' || parameter == '\n') return SMALL_LIST_ACCEPT;
        return parameter == 27 ? SMALL_LIST_CANCEL : SMALL_LIST_NONE;
    }
    if(message != MSG_KEY || (parameter & ~(uint32_t)(255 | KEY_MOD_CAPS_LOCK)))
        return SMALL_LIST_NONE;
    switch(parameter & 255) {
    case KEY_UP: return SMALL_LIST_PREVIOUS;
    case KEY_DOWN: return SMALL_LIST_NEXT;
    case KEY_HOME: return SMALL_LIST_FIRST;
    case KEY_END: return SMALL_LIST_LAST;
    case KEY_ENTER: return SMALL_LIST_ACCEPT;
    case KEY_ESC: return SMALL_LIST_CANCEL;
    case KEY_LEFT: return SMALL_LIST_LEFT;
    case KEY_RIGHT: return SMALL_LIST_RIGHT;
    default: return SMALL_LIST_NONE;
    }
}

void SmallListBegin(SmallListState* state, SmallListItem choice, uint8_t rows,
                    SmallListNeighbor neighbor) {
    state->choice = state->top = choice;
    state->row = 0;
    while(choice != SMALL_LIST_NO_CHOICE && state->row + 1 < rows) {
        SmallListItem previous = neighbor(state->top, -1);
        if(previous == SMALL_LIST_NO_CHOICE) break;
        state->top = previous;
        ++state->row;
    }
}

bool SmallListNavigate(SmallListState* state, SmallListAction action,
                       uint8_t rows, SmallListNeighbor neighbor) {
    SmallListItem next;
    if(action == SMALL_LIST_FIRST || action == SMALL_LIST_LAST) {
        next = neighbor(SMALL_LIST_NO_CHOICE, action == SMALL_LIST_FIRST ? 1 : -1);
        bool changed = next != state->choice;
        SmallListBegin(state, next, rows, neighbor);
        return changed;
    }
    if(action != SMALL_LIST_PREVIOUS && action != SMALL_LIST_NEXT) return false;
    int direction = action == SMALL_LIST_PREVIOUS ? -1 : 1;
    next = neighbor(state->choice, direction);
    if(next == SMALL_LIST_NO_CHOICE) return false;
    if(state->choice == SMALL_LIST_NO_CHOICE) SmallListBegin(state, next, rows, neighbor);
    else {
        state->choice = next;
        if(direction < 0) {
            if(state->row) --state->row;
            else state->top = next;
        } else if(state->row + 1 < rows) ++state->row;
        else state->top = neighbor(state->top, 1);
    }
    return true;
}

void SmallListBeginIndexed(SmallListState* state, SmallListItem choice,
                           uint16_t count, uint8_t rows) {
    if(!count) choice = SMALL_LIST_NO_CHOICE;
    else if(choice != SMALL_LIST_NO_CHOICE && choice >= count) choice = count - 1;
    state->choice = state->top = choice;
    state->row = 0;
    if(choice != SMALL_LIST_NO_CHOICE) {
        state->row = choice < rows ? choice : rows - 1;
        state->top = choice - state->row;
    }
}

bool SmallListNavigateIndexed(SmallListState* state, SmallListAction action,
                              uint16_t count, uint8_t rows) {
    if(!count) return false;
    SmallListItem next = state->choice;
    switch(action) {
    case SMALL_LIST_FIRST: next = 0; break;
    case SMALL_LIST_LAST: next = count - 1; break;
    case SMALL_LIST_PREVIOUS:
        if(next == SMALL_LIST_NO_CHOICE) next = count - 1;
        else if(next) --next;
        break;
    case SMALL_LIST_NEXT:
        if(next == SMALL_LIST_NO_CHOICE) next = 0;
        else if(next + 1 < count) ++next;
        break;
    default: return false;
    }
    if(next == state->choice) return false;
    if(state->choice == SMALL_LIST_NO_CHOICE) {
        SmallListBeginIndexed(state, next, count, rows);
        return true;
    }
    state->choice = next;
    if(state->top == SMALL_LIST_NO_CHOICE || next < state->top) state->top = next;
    else if(next - state->top >= rows) state->top = next - rows + 1;
    state->row = next - state->top;
    return true;
}

static const FontHeader_t* GetFont(void) {
    uint32_t width = 0;
    FontHeader_t* font = NULL;
    if(!CallSysInt(0, SYS_INT_GET_LCD_WIDTH, &width) || width != 264) return NULL;
    if(!CallSysInt(0, SYS_INT_GET_SMALL_FONT_PTR, &font) || !font ||
       !font->bitmap_data || font->height != 9 || !font->max_width ||
       font->max_width > 16) return NULL;
    return font;
}

bool SmallListAvailable(void) { return GetFont() != NULL; }

void SmallListText(const FontHeader_t* font, uint16_t x, uint16_t y,
                   uint16_t limit, const char* text) {
    if(!text) return;
    while(*text) {
        unsigned c = (uint8_t)*text++;
        unsigned width = font->width_table ? font->width_table[c] : font->max_width;
        unsigned offset = font->offset_table ? font->offset_table[c] : c * font->max_bytes;
        if(x + width > limit) break;
        DrawBitmap(x, y, width, 9, font->bitmap_data + offset);
        x += width;
    }
}

void SmallListArrows(uint16_t y, bool left, bool right) {
    static const uint8_t left_triangle[] = {0x08,0x1c,0x3e,0x7f};
    static const uint8_t right_triangle[] = {0x7f,0x3e,0x1c,0x08};
    if(left) DrawBitmap(112, y + 1, 4, 7, left_triangle);
    if(right) DrawBitmap(250, y + 1, 4, 7, right_triangle);
}

static void PaintRow(const FontHeader_t* font, const SmallListView* view,
                     SmallListItem item, uint8_t row, bool selected, bool erase) {
    unsigned y = 10 + row * 9;
    if(erase) RasterOp(0, y, 264, 9, NULL, ROP_WHITENESS);
    if(view->draw_row) view->draw_row(font, item, y, selected, view->context);
    if(selected) RasterOp(0, y, 264, 9, NULL, ROP_DSTINVERT);
}

bool SmallListDraw(const SmallListView* view, const SmallListState* state) {
    const FontHeader_t* font = GetFont();
    if(!font) return false;
    unsigned rows = view->footer ? SMALL_LIST_ROWS : SMALL_LIST_FULL_ROWS;
    SmallListItem item = state->top;
    if(item == SMALL_LIST_NO_CHOICE) item = view->neighbor ? view->neighbor(item, 1) : 0;
    ClearScreen();
    SetCursor(1, 1, CURSOR_MODE_HIDE);
    SmallListText(font, 6, 0, 258, view->title);
    RasterOp(0, 0, 264, 9, NULL, ROP_DSTINVERT);
    for(unsigned row = 0; row < rows && item != SMALL_LIST_NO_CHOICE; ++row) {
        if(!view->neighbor && item >= view->count) break;
        PaintRow(font, view, item, row, item == state->choice, false);
        item = view->neighbor ? view->neighbor(item, 1) : item + 1;
    }
    SmallListText(font, 6, 55, 258, view->footer);
    return true;
}

bool SmallListDrawSelection(const SmallListView* view,
                            const SmallListState* before, const SmallListState* after) {
    if(before->top != after->top || before->choice == SMALL_LIST_NO_CHOICE ||
       after->choice == SMALL_LIST_NO_CHOICE)
        return SmallListDraw(view, after);
    const FontHeader_t* font = GetFont();
    if(!font) return false;
    if(before->choice != after->choice) {
        PaintRow(font, view, before->choice, before->row, false, true);
        PaintRow(font, view, after->choice, after->row, true, true);
    }
    return true;
}
