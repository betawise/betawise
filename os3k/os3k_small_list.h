#ifndef OS3K_SMALL_LIST_H
#define OS3K_SMALL_LIST_H
#include <stdbool.h>
#include <stdint.h>
#include "os3k_display.h"

/** Small-font menu mechanics, independent of applet data and event loops.
 * State belongs to the caller. Callbacks, labels and ROM font pointers
 * are borrowed only for a call; no allocation or hidden persistent state.
 * Menus have at most 255 entries. Items are opaque byte identities; 255
 * denotes no item. Counts must be at most 255 and row counts between one and six.
 */
#define SMALL_LIST_LABEL_SIZE 64
#define SMALL_LIST_NO_CHOICE UINT8_MAX
typedef uint8_t SmallListItem;
#define SMALL_LIST_ROWS 5
#define SMALL_LIST_FULL_ROWS 6

/* GCC can copy this aggregate with word stores. Keep every instance and
 * embedded member word-aligned for the 68000, including the trailing pad. */
typedef struct __attribute__((aligned(2))) {
    SmallListItem choice, top;
    uint8_t row;
} SmallListState;
/* Return an adjacent item, or NO_CHOICE at a boundary. With item=NO_CHOICE,
 * return the first item for +1 or the last for -1. Never wrap. */
typedef SmallListItem (*SmallListNeighbor)(SmallListItem item, int direction);

typedef enum {
    SMALL_LIST_NONE, SMALL_LIST_PREVIOUS, SMALL_LIST_NEXT,
    SMALL_LIST_FIRST, SMALL_LIST_LAST, SMALL_LIST_ACCEPT, SMALL_LIST_CANCEL,
    SMALL_LIST_LEFT, SMALL_LIST_RIGHT
} SmallListAction;
/* Decode only unmodified key-downs and Enter/Escape characters. Does not poll,
 * consume system events or decide what acceptance/cancellation means. */
SmallListAction SmallListDecode(uint32_t message, uint32_t parameter);
/* Lazy models supply neighbors. Indexed models use direct arithmetic; their
 * count is passed by value, with no descriptor or callback to construct. */
void SmallListBegin(SmallListState* state, SmallListItem choice, uint8_t rows,
                    SmallListNeighbor neighbor);
bool SmallListNavigate(SmallListState* state, SmallListAction action,
                       uint8_t rows, SmallListNeighbor neighbor);
void SmallListBeginIndexed(SmallListState* state, SmallListItem choice,
                           uint16_t count, uint8_t rows);
bool SmallListNavigateIndexed(SmallListState* state, SmallListAction action,
                              uint16_t count, uint8_t rows);

/* The ROM font is borrowed only for the current drawing callback. */
typedef void (*SmallListDrawRow)(const FontHeader_t* font, SmallListItem item,
                                uint16_t y, bool selected, void* context);
typedef struct {
    const char* title;
    const char* footer; /* NULL: six rows; otherwise five rows and a footer. */
    SmallListDrawRow draw_row;
    void* context;
    SmallListNeighbor neighbor; /* NULL: indexed items [0,count). */
    uint16_t count;             /* Used only for indexed items. */
} SmallListView;
bool SmallListAvailable(void);
/* All rendering uses the verified Neo proportional nine-pixel font. Unsupported
 * displays return false without changing pixels or invoking row callbacks.
 * Full draw clears the screen and hides the cursor; selection draw repaints
 * only old/new rows when the viewport is unchanged. Neither changes preferences.
 */
/* Selection drawing repaints only changed rows when the viewport is unchanged.
 * Changes to labels, title, footer or row contents require a full draw. The
 * separate entry point is not linked into applets that only redraw fully. */
bool SmallListDraw(const SmallListView* view, const SmallListState* state);
bool SmallListDrawSelection(const SmallListView* view,
                            const SmallListState* before, const SmallListState* after);
/* Callback geometry is trusted: 0 <= x <= limit <= 264 and y <= 55. Text is
 * clipped horizontally; the menu supplies complete nine-pixel row bounds. */
void SmallListText(const FontHeader_t* font, uint16_t x, uint16_t y,
                   uint16_t limit, const char* text);
void SmallListArrows(uint16_t y, bool left, bool right);
#endif
