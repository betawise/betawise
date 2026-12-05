#include "Search.h"
#include "EditorFeatures.h"
#include "TextSource.h"
#include <string.h>

WriterSearch g_search;
static bool saved_idle_sleep, busy_power_saved;

static void StopAll(void) {
    g_search.bulk_active = 0;
    if(busy_power_saved) {
        SetIdleSleepEnabled(saved_idle_sleep);
        busy_power_saved = false;
    }
}
typedef struct {
    uint32_t positions[WRITER_FIELD_LIMIT];
    uint8_t failure[WRITER_FIELD_LIMIT];
    uint8_t folded[WRITER_FIELD_LIMIT];
    uint8_t previous_characters[WRITER_FIELD_LIMIT];
} SearchScratch;

_Static_assert(sizeof(SearchScratch) <= 896, "Search scratch exceeds foreground storage");

static uint8_t Fold(uint8_t character) {
    return g_search.case_sensitive ? character : tolower(character);
}
static bool WordCharacter(uint8_t character) {
    return TextIsWordCharacter(character) || character == '_' ||
           tolower(character) != toupper(character);
}

/* KMP keeps work linear in source length, including repeated 100-byte queries.
 * The bounded ring records source offsets across zero-width native controls. */
static bool FindRange(const TextView* view, uint32_t start, uint32_t start_limit,
                      SearchScratch* scratch) {
    uint32_t length = strlen(g_search.query), matched = 0, ring = 0, before = start;
    TextReader reader = {start, TextSourceFlagsAt(view, start)};
    TextAtom atom;
    uint8_t preceding = 0;
    TextSourcePrevious(view, &before, &preceding);
    while(TextSourceNext(view, &reader, &atom) > 0) {
        uint8_t character = Fold(atom.character);
        scratch->positions[ring] = atom.text_offset;
        scratch->previous_characters[ring] = preceding;
        preceding = atom.character;
        if(++ring == length) ring = 0;
        while(matched && scratch->folded[matched] != character)
            matched = scratch->failure[matched - 1];
        if(scratch->folded[matched] == character) ++matched;
        if(matched == length) {
            uint32_t match_start = scratch->positions[ring];
            if(match_start >= start_limit) return false;
            if(!g_search.whole_words || !WordCharacter(scratch->previous_characters[ring])) {
                TextReader lookahead = reader;
                TextAtom following;
                if(!g_search.whole_words || TextSourceNext(view, &lookahead, &following) <= 0 ||
                   !WordCharacter(following.character)) {
                    g_search.match_start = match_start;
                    g_search.match_end = reader.offset;
                    return true;
                }
            }
            matched = scratch->failure[matched - 1];
        }
        if(atom.text_offset >= start_limit && !matched) return false;
    }
    return false;
}

int32_t SearchFindNext(bool wrap, bool from_start) {
    TextView view;
    TextEditor_t* editor = DocumentsEditor();
    TextScan_t position;
    uint32_t length = strlen(g_search.query), start, anchor, matched = 0;
    int error;
    g_search.have_match = 0;
    if(!length || length > WRITER_FIELD_LIMIT) return TEXT_ERROR_INVALID_TEXT;
    g_editor.native = editor;
    TextSourceInvalidate();
    if((error = TextSourceOpen(&view))) return error;
    /* Disposable matcher tables live only during this synchronous scan. Each
     * search reacquires and rebuilds them, including every Replace All step.
     * Query/preferences remain applet state across dialogs and focus changes. */
    size_t scratch_capacity;
    SearchScratch* scratch = BorrowForegroundStorage(&scratch_capacity);
    if(scratch_capacity < sizeof(*scratch)) return TEXT_ERROR_INVALID_TEXT;
    for(uint32_t index = 0; index < length; ++index) {
        scratch->folded[index] = Fold((uint8_t)g_search.query[index]);
        while(matched && scratch->folded[matched] != scratch->folded[index])
            matched = scratch->failure[matched - 1];
        if(index && scratch->folded[matched] == scratch->folded[index]) ++matched;
        scratch->failure[index] = matched;
    }
    start = from_start ? 0 : TextSourceLogicalOffset(editor->caret_offset);
    anchor = TextSourceLogicalOffset(editor->selection_anchor);
    if(!from_start && editor->selection_state && anchor > start) start = anchor;
    if(!FindRange(&view, start, view.length, scratch) &&
       (!wrap || !start || !FindRange(&view, 0, start, scratch)))
        return 1; /* Normal not-found result; document/selection remain untouched. */
    editor->selection_anchor = TextSourcePhysicalOffset(g_search.match_start);
    editor->selection_flags = TextSourceFlagsAt(&view, g_search.match_start);
    editor->selection_state = 1;
    TextScanInit(editor, &position, TEXT_POSITION_CARET);
    position.offset = TextSourcePhysicalOffset(g_search.match_end);
    TextSourceInvalidate();
    error = TextEditorSetScanPosition(&position, true);
    TextSourceInvalidate();
    if(!error) {
        g_search.have_query = g_search.have_match = 1;
        g_search.file_id = editor->file_id;
    }
    return error;
}

int32_t SearchReplaceMatch(void) {
    TextView view;
    TextEditor_t* editor = DocumentsEditor();
    uint32_t caret, anchor;
    TextReader reader;
    TextAtom atom;
    if(!g_search.have_match || g_search.file_id != editor->file_id || !editor->selection_state)
        return TEXT_ERROR_INVALID_TEXT;
    g_editor.native = editor;
    TextSourceInvalidate();
    if(TextSourceOpen(&view)) return TEXT_ERROR_FILE;
    caret = TextSourceLogicalOffset(editor->caret_offset);
    anchor = TextSourceLogicalOffset(editor->selection_anchor);
    if(caret < anchor) {
        uint32_t temporary = caret;
        caret = anchor;
        anchor = temporary;
    }
    reader = (TextReader){anchor, TextSourceFlagsAt(&view, anchor)};
    for(unsigned index = 0; g_search.query[index]; ++index)
        if(TextSourceNext(&view, &reader, &atom) <= 0 ||
           Fold(atom.character) != Fold((uint8_t)g_search.query[index]))
            return TEXT_ERROR_INVALID_TEXT;
    if(reader.offset != caret) return TEXT_ERROR_INVALID_TEXT;
    g_search.have_match = 0;
    return EditorFeaturesReplaceSelection((const uint8_t*)g_search.replacement,
                                          strlen(g_search.replacement));
}

void SearchBeginAll(void) {
    StopAll();
    /* ScanKeyboard may suspend the CPU indefinitely on AS3000 with no queued
     * key. Busy work needs repeated foreground idle callbacks, not CPU idle.
     * Restore exactly the previous policy on completion, cancellation or focus loss. */
    saved_idle_sleep = IsIdleSleepEnabled();
    busy_power_saved = true;
    SetIdleSleepEnabled(false);
    g_search.replacements = 0;
    g_search.bulk_active = 1;
    g_search.have_match = 0;
    g_search.file_id = DocumentsEditor()->file_id;
}
int32_t SearchStepAll(void) {
    int32_t result;
    if(!g_search.bulk_active) return 0;
    if(g_search.file_id != DocumentsEditor()->file_id) {
        SearchCancel();
        return TEXT_ERROR_CURRENT_FILE;
    }
    result = SearchFindNext(false, !g_search.replacements);
    if(result) {
        StopAll();
        return result == 1 ? 0 : result;
    }
    result = SearchReplaceMatch();
    if(result)
        StopAll();
    else
        ++g_search.replacements;
    return result;
}
void SearchCancel(void) {
    StopAll();
    g_search.have_match = 0;
}

void SearchKeepAwake(void) {
    if(g_search.bulk_active) SetIdleSleepEnabled(false);
}
