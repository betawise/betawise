/* Uncached picker: at most 32 installed applets, searched through SDK names. */
#include "os3k.h"
#include <string.h>
#define NO_PROVIDER SMALL_LIST_NO_CHOICE
/* Parsed names exist only on the stack for the duration of a search. */
typedef struct {
    uint16_t handle;
    char label[37];
    uint8_t family_length, variant, lines;
} Face;
FontPickerState g_font_picker;
static FontPickerReadName read_name;
static const char* menu_title;
/* Previous paint coordinates only: no provider names or lists are retained. */
static SmallListState painted;
static bool painted_valid;
_Static_assert(sizeof(SmallListState) == 4, "list state layout");
_Static_assert(sizeof(FontPickerState) == 6, "picker state layout");

static bool ReadFace(unsigned handle, Face* face) {
    static const char sizes[][12] = {"Very Large", "Extra Large", "Medium", "Large", "Small", "Tiny", "Med"};
    unsigned n, cut, i;
    memset(face, 0, sizeof(*face));
    if(!handle || handle == FONT_PICKER_SYSTEM_SMALL) {
        strcpy(face->label, handle ? "System 7 lines" : "System 4 lines");
        face->handle = handle; face->family_length = 6;
        face->variant = 7; face->lines = handle ? 7 : 4;
        return true;
    }
    else if(!read_name || !read_name(handle, face->label)) return false;
    face->label[36] = 0;
    if(!strncmp(face->label,"BetaWise - ",11))
        memmove(face->label+9,face->label+11,strlen(face->label+11)+1);
    else if(!strncmp(face->label,"Neo Font - ",11))
        memmove(face->label,face->label+11,strlen(face->label+11)+1);
    n = strlen(face->label);
    if(!n) return false;
    face->handle = handle;
    face->variant = 255;
    face->family_length = n;
    for(cut = n; cut && face->label[cut-1] != '('; --cut) {}
    if(cut > 1 && face->label[cut-2] == ' ' && face->label[n-1] == ')') {
        unsigned value = 0, j = cut;
        while(j < n && face->label[j] >= '0' && face->label[j] <= '9') {
            value = value*10 + face->label[j++]-'0';
            if(value > 264) return true;
        }
        if(j < n && face->label[j] == 'x') {
            value = 0; ++j;
            while(j < n && face->label[j] >= '0' && face->label[j] <= '9') {
                value = value*10 + face->label[j++]-'0';
                if(value > 65) return true;
            }
            if(j != n-1) value = 0;
        } else if(strcmp(face->label+j, " lines)") && strcmp(face->label+j, " line)")) value = 0;
        if(value && value <= 65) {
            unsigned length = cut-2;
            face->lines = value;
            for(i = 0; i < sizeof(sizes)/sizeof(*sizes); ++i) {
                unsigned size_length = strlen(sizes[i]);
                if(length < size_length || memcmp(face->label+length-size_length, sizes[i], size_length)) continue;
                if(length != size_length && face->label[length-size_length-1] != ' ') continue;
                face->variant = length-size_length;
                face->family_length = face->variant ? face->variant-1 : 0;
                if(!face->family_length) {
                    /* Only these known vendor IDs form the size-only family.
                     * Community fonts share the prefix, not this identity. */
                    uint16_t id = AppletGetId(handle);
                    if(id != 0xAF00 && id != 0xAF75 && id != 0xAF02 &&
                       id != 0xAF73 && id != 0xAF03) {
                        face->family_length = length;
                        face->variant = cut-1;
                    }
                }
                break;
            }
            if(face->variant == 255) {
                face->family_length = length;
                face->variant = cut-1;
            }
        }
    }
    return true;
}
static const char* Family(const Face* face) {
    return face->variant != 255 && !face->family_length ? "Neo Font" : face->label;
}
static unsigned FamilyLength(const Face* face) {
    return face->variant != 255 && !face->family_length ? 8 : face->family_length;
}
static int CompareFamily(const Face* a, const Face* b) {
    unsigned al = FamilyLength(a), bl = FamilyLength(b);
    int result = strncmp(Family(a), Family(b), al < bl ? al : bl);
    return result ? result : (int)al-(int)bl;
}
static unsigned Distance(const Face* face, unsigned target) {
    return face->lines > target ? face->lines-target : target-face->lines;
}
static bool Closer(const Face* a, const Face* b, unsigned target) {
    unsigned ad = Distance(a,target), bd = Distance(b,target);
    return ad < bd || (ad == bd && (a->lines < b->lines ||
        (a->lines == b->lines && a->handle < b->handle)));
}
/* A single scan chooses both the neighboring family and its closest size.
 * Edge searches choose the alphabetically first/last family instead. */
static unsigned SearchFamily(const Face* anchor, int direction, bool edge) {
    Face candidate, best;
    bool found = false;
    unsigned i;
    for(i = 0; i <= FONT_PICKER_SYSTEM_SMALL; ++i) {
        int comparison;
        if(!ReadFace(i, &candidate)) continue;
        if(!edge && CompareFamily(&candidate,anchor)*direction <= 0) continue;
        comparison = found ? CompareFamily(&candidate,&best)*direction : 0;
        if(!found || (edge ? comparison > 0 : comparison < 0) ||
           (!comparison && Closer(&candidate,&best,g_font_picker.target_lines))) {
            best = candidate; found = true;
        }
    }
    return found ? best.handle : NO_PROVIDER;
}
static unsigned SearchSize(const Face* anchor, int direction) {
    Face candidate, best;
    bool found = false;
    unsigned i, target = direction ? anchor->lines : g_font_picker.target_lines;
    for(i = 0; i <= FONT_PICKER_SYSTEM_SMALL; ++i) {
        if(!ReadFace(i,&candidate) || CompareFamily(&candidate,anchor)) continue;
        if(direction && ((int)candidate.lines-(int)anchor->lines)*direction <= 0) continue;
        if(!found || Closer(&candidate,&best,target)) { best=candidate; found=true; }
    }
    return found ? best.handle : NO_PROVIDER;
}
/* Family membership/order and preferred size are domain policy. The common
 * menu only asks for neighbors and owns selection/viewport movement. */
static SmallListItem Neighbor(SmallListItem item, int direction) {
    Face face;
    if(item == NO_PROVIDER) return SearchFamily(NULL, -direction, true);
    if(!ReadFace(item, &face)) return NO_PROVIDER;
    return SearchFamily(&face, direction, false);
}

void FontPickerBegin(FontPickerReadName source, uint16_t current, const char* title) {
    Face face;
    read_name = source;
    menu_title = title ? title : "Select a font, then press Enter.";
    if(current > FONT_PICKER_SYSTEM_SMALL || !ReadFace(current,&face)) { current=0; ReadFace(0,&face); }
    g_font_picker.target_lines = face.lines ? face.lines : 4;
    SmallListBegin(&g_font_picker.list, current, SMALL_LIST_FULL_ROWS, Neighbor);
    painted_valid = false;
}
static void Resize(int direction) {
    Face current;
    if(!ReadFace(g_font_picker.list.choice, &current)) return;
    unsigned next = SearchSize(&current, direction);
    if(next == NO_PROVIDER) return;
    g_font_picker.list.choice = next;
    ReadFace(next, &current);
    g_font_picker.target_lines = current.lines;
    if(!g_font_picker.list.row) g_font_picker.list.top = next;
    else {
        ReadFace(g_font_picker.list.top, &current);
        g_font_picker.list.top = SearchSize(&current, 0);
    }
    painted_valid = false;
}
void FontPickerNavigate(SmallListAction action) {
    if(action == SMALL_LIST_LEFT || action == SMALL_LIST_RIGHT)
        Resize(action == SMALL_LIST_LEFT ? -1 : 1);
    else
        SmallListNavigate(&g_font_picker.list, action, SMALL_LIST_FULL_ROWS, Neighbor);
}
uint16_t FontPickerChoice(void) { return g_font_picker.list.choice; }

static void PaintFace(const FontHeader_t* font, SmallListItem item,
                      uint16_t y, bool selected, void* context) {
    (void)context;
    Face face;
    if(!ReadFace(item, &face)) return;
    if(face.variant == 255) SmallListText(font, 6, y, 258, face.label);
    else {
        unsigned length = FamilyLength(&face);
        char saved = face.label[length];
        face.label[length] = 0;
        SmallListText(font, 6, y, selected ? 108 : 258, Family(&face));
        face.label[length] = saved;
        if(selected) {
            SmallListText(font, 120, y, 246, face.label + face.variant);
            SmallListArrows(y, SearchSize(&face, -1) != NO_PROVIDER,
                           SearchSize(&face, 1) != NO_PROVIDER);
        }
    }
}
void FontPickerDraw(void) {
    if(!menu_title) return;
    SmallListView view = { menu_title, NULL, PaintFace, NULL, Neighbor, 0 };
    bool drawn = painted_valid ? SmallListDrawSelection(&view, &painted, &g_font_picker.list)
                               : SmallListDraw(&view, &g_font_picker.list);
    painted = g_font_picker.list;
    painted_valid = drawn;
}
void FontPickerRedraw(void) { painted_valid=false; FontPickerDraw(); }
bool FontPickerOpen(void) {
    painted_valid = false;
    FontPickerDraw();
    if(!painted_valid) FontPickerClose();
    return painted_valid;
}
void FontPickerClose(void) { painted_valid=false; read_name=NULL; menu_title=NULL; }
