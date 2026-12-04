#include "Editing.h"
#include "Markdown.h"
#include "TextSource.h"
#include "NativeEditor.h"
#include "ListAssist.h"
#include <string.h>

static uint8_t smart_quotes_enabled = 1, smart_dashes_enabled = 1;

/* Punctuation and list assistance use native edits on the active document. */
static int IsWordCharacter(uint8_t character) {
    return TextIsWordCharacter(character) || character == '_' || character >= 0xc0;
}

static int IsLiteralContext(const TextView* view, uint32_t caret) {
#if WRITER_AS3000
    (void)view;
    (void)caret;
    return 0;
#else
    uint32_t start = 0, fence = 0, position = caret, count = 0, backslash_count = 0;
    uint8_t flags = 0, character = 0;
    TextReader reader;
    TextAtom atom, next_atom;
    MarkdownLine line;
    int escaped = 0;
    uint32_t recent_characters = 0, code_ticks = 0;
    if(g_editor.markdown.file_id == g_editor.native->file_id && g_editor.markdown.at_end &&
       TextSourceAtEnd(view, caret)) {
        if(g_editor.markdown.literal ||
           (g_editor.markdown.end_checkpoint.valid && g_editor.markdown.end_checkpoint.word_url))
            return 1;
    } else {
        start = TextSourceLineStart(view, caret);
        MarkdownGetContext(view, start, &fence, &flags);
        line = MarkdownDescribeLine(view, start, fence);
        if(line.code) return 1;
        reader.offset = start;
        reader.flags = flags;
        while(TextSourceNext(view, &reader, &atom) > 0 && atom.text_offset < caret) {
            if(atom.character == '`' && !escaped) {
                TextReader lookahead = reader;
                count = 1;
                while(TextSourceNext(view, &lookahead, &next_atom) > 0 &&
                      next_atom.character == '`' && next_atom.text_offset < caret)
                    ++count;
                if(!code_ticks)
                    code_ticks = count;
                else if(code_ticks == count)
                    code_ticks = 0;
                while(--count)
                    TextSourceNext(view, &reader, &next_atom);
            }
            escaped = atom.character == '\\' && !escaped;
        }
        if(code_ticks) return 1;
    }
    while(TextSourcePrevious(view, &position, &character) > 0 && character == '\\')
        ++backslash_count;
    if(backslash_count & 1) return 1;
    if(g_editor.markdown.file_id == g_editor.native->file_id && g_editor.markdown.at_end &&
       g_editor.markdown.end_checkpoint.valid && TextSourceAtEnd(view, caret))
        return 0;
    position = caret;
    while(TextSourcePrevious(view, &position, &character) > 0 && !TextIsWhitespace(character)) {
        if(character == '@') return 1;
        recent_characters = (recent_characters << 8) | character;
        if((recent_characters & 0xffffff) == 0x2f2f3a || recent_characters == 0x2e777777) return 1;
    }
    return 0;
#endif
}

/* Position nearby native edits using real cursor keys and their geometry
 * updates. The ROM can itself request full layout during native navigation. */
static int MoveCaretLocally(uint32_t target) {
    TextView view;
    uint32_t current, count = 0, index;
    int32_t status = 0;
    TextReader reader;
    TextAtom atom;
    if(TextSourceOpen(&view)) return TEXT_ERROR_FILE;
    current = TextSourceLogicalOffset(g_editor.native->caret_offset);
    reader = (TextReader){target < current ? target : current, 0};
    while(TextSourceNext(&view, &reader, &atom) > 0 &&
          atom.text_offset < (target < current ? current : target))
        ++count;
    for(index = 0; index < count; ++index)
        if(NativeEditorHandleMessage(g_editor.native, MSG_KEY,
                                     target < current ? KEY_LEFT : KEY_RIGHT, 0, &status) != 1 ||
           status)
            return status ? status : TEXT_ERROR_INVALID_TEXT;
    return 0;
}

/* Select a local range, invoke native Delete, then native character insertion.
 * The return value includes any native metadata normalization in the size delta. */
static int ReplaceLocalRange(uint32_t range_start, uint32_t range_end, const uint8_t* bytes,
                             uint32_t length, uint32_t restore) {
    TextView view;
    uint32_t distance = 0, index;
    int32_t status = 0;
    uint8_t boundary_flags;
    int error, restore_at_end = 0;
    if((error = TextSourceOpen(&view))) return error;
    if(range_start > range_end || range_end > view.length) return TEXT_ERROR_INVALID_TEXT;
    boundary_flags = TextSourceFlagsAt(&view, range_start);
    if(restore != UINT32_MAX) {
        TextReader reader = {range_end, TextSourceFlagsAt(&view, range_end)};
        TextAtom atom;
        while(TextSourceNext(&view, &reader, &atom) > 0 && atom.text_offset < restore)
            ++distance;
        restore_at_end = restore == view.length;
    }
    g_editor.native->selection_state = 0;
    if((error = MoveCaretLocally(range_end))) return error;
    g_editor.native->selection_anchor = TextSourcePhysicalOffset(range_start);
    g_editor.native->selection_flags = boundary_flags;
    g_editor.native->selection_state = range_start != range_end;
    if(range_start != range_end &&
       NativeEditorHandleMessage(g_editor.native, MSG_KEY, KEY_DELETE, 0, &status) != 1)
        return TEXT_ERROR_INVALID_TEXT;
    if(status) return status;
    for(index = 0; index < length; ++index) {
        if(NativeEditorHandleMessage(g_editor.native, MSG_CHAR, bytes[index], 0, &status) != 1 ||
           status)
            return status ? status : TEXT_ERROR_INVALID_TEXT;
    }
    if((error = TextSourceOpen(&view))) return error;
    if(restore != UINT32_MAX) {
        TextReader reader = {TextSourceLogicalOffset(g_editor.native->caret_offset),
                             g_editor.native->caret_scan_flags};
        TextAtom atom;
        while(distance && TextSourceNext(&view, &reader, &atom) > 0)
            --distance;
        if(distance) return TEXT_ERROR_INVALID_TEXT;
        if((error = MoveCaretLocally(restore_at_end ? view.length : reader.offset))) return error;
    }
    g_editor.markdown.changed = 1;
    g_editor.markdown.checkpoint.valid = g_editor.markdown.end_checkpoint.valid = 0;
    g_editor.markdown.file_id = 0;
    g_editor.markdown.at_end = 0;
    return 0;
}

static int ReplaceSmartDash(void) {
    TextView view;
    uint32_t caret, position, candidate, dash_end, dash_start, right_word_start;
    uint8_t character = 0, dash;
    int space_after = 0, space_before = 0, numeric = 1, has_word = 0, error;
    if((error = TextSourceOpen(&view))) return -error;
    caret = position = TextSourceLogicalOffset(g_editor.native->caret_offset);
    while((candidate = position, TextSourcePrevious(&view, &candidate, &character)) > 0 &&
          IsWordCharacter(character)) {
        if(character < '0' || character > '9') numeric = 0;
        position = candidate;
        has_word = 1;
    }
    if(!has_word) return 0;
    right_word_start = position;
    while((candidate = position, TextSourcePrevious(&view, &candidate, &character)) > 0 &&
          character == ' ') {
        position = candidate;
        space_after = 1;
    }
    dash_end = position;
    while((candidate = position, TextSourcePrevious(&view, &candidate, &character)) > 0 &&
          character == '-')
        position = candidate;
    dash_start = position;
    if(dash_end - dash_start < 1 || dash_end - dash_start > 2) return 0;
    while((candidate = position, TextSourcePrevious(&view, &candidate, &character)) > 0 &&
          character == ' ') {
        position = candidate;
        space_before = 1;
    }
    has_word = 0;
    while((candidate = position, TextSourcePrevious(&view, &candidate, &character)) > 0 &&
          IsWordCharacter(character)) {
        if(character < '0' || character > '9') numeric = 0;
        position = candidate;
        has_word = 1;
    }
    if(!has_word || (dash_end - dash_start == 1 && !(space_before && space_after))) return 0;
    dash = space_before || numeric ? 0x96 : 0x97;
    (void)right_word_start;
    error = ReplaceLocalRange(dash_start, dash_end, &dash, 1, caret);
    return error ? -error : 1;
}

static int ReplaceElision(void) {
    static const char* const words[] = {"tis", "twas", "twere", "em",  "cause",
                                        "cuz", "bout", "round", "til", "till"};
    TextView view;
    uint32_t caret, position, candidate, word_length = 0, word_index, letter_index;
    uint8_t character = 0, reversed_word[8], apostrophe = 0x92;
    int numeric = 1, error;
    if((error = TextSourceOpen(&view))) return -error;
    caret = position = TextSourceLogicalOffset(g_editor.native->caret_offset);
    while((candidate = position, TextSourcePrevious(&view, &candidate, &character)) > 0 &&
          IsWordCharacter(character)) {
        if(word_length < sizeof(reversed_word)) reversed_word[word_length] = character;
        ++word_length;
        if(character < '0' || character > '9') numeric = 0;
        position = candidate;
    }
    /* Abbreviated decades have a trailing s. */
    if(word_length >= 2 && word_length <= sizeof(reversed_word) && reversed_word[0] == 's') {
        numeric = 1;
        for(word_index = 1; word_index < word_length; ++word_index)
            if(reversed_word[word_index] < '0' || reversed_word[word_index] > '9') numeric = 0;
    }
    candidate = position;
    if(!word_length || TextSourcePrevious(&view, &candidate, &character) <= 0 || character != 0x91)
        return 0;
    if(!numeric) {
        for(word_index = 0; word_index < sizeof(words) / sizeof(words[0]); ++word_index) {
            if(strlen(words[word_index]) != word_length || word_length > sizeof(reversed_word))
                continue;
            for(letter_index = 0; letter_index < word_length; ++letter_index)
                if((reversed_word[word_length - 1 - letter_index] | 32) !=
                   (uint8_t)words[word_index][letter_index])
                    break;
            if(letter_index == word_length) break;
        }
        if(word_index == sizeof(words) / sizeof(words[0])) return 0;
    }
    error = ReplaceLocalRange(candidate, position, &apostrophe, 1, caret);
    return error ? -error : 1;
}

int EditingSmartCharacter(uint32_t* character) {
    TextView view;
    uint32_t position, candidate;
    uint8_t previous_character = 0;
    int error, changed = 0, prior = 0;
    if(!smart_quotes_enabled && !smart_dashes_enabled) return 0;
    if(*character != '\'' && *character != '"' && *character != ' ' && *character != '\r' &&
       *character != '\t' && *character != '.' && *character != ',')
        return 0;
    if((error = TextSourceOpen(&view))) return -error;
    position = TextSourceLogicalOffset(g_editor.native->caret_offset);
    if(IsLiteralContext(&view, position)) return 0;
    if(smart_dashes_enabled && TextIsWhitespace(*character)) {
        error = ReplaceSmartDash();
        if(error < 0) return error;
        changed |= error;
    }
    if(smart_quotes_enabled &&
       (TextIsWhitespace(*character) || *character == '.' || *character == ',')) {
        error = ReplaceElision();
        if(error < 0) return error;
        changed |= error;
    }
    if(smart_quotes_enabled && (*character == '\'' || *character == '"')) {
        if((error = TextSourceOpen(&view))) return -error;
        position = TextSourceLogicalOffset(g_editor.native->caret_offset);
        while((prior = (candidate = position,
                        TextSourcePrevious(&view, &candidate, &previous_character))) > 0 &&
              (previous_character == '*' || previous_character == '_'))
            position = candidate;
        if(prior <= 0) previous_character = 0;
        if(TextIsWhitespace(previous_character) || previous_character == '(' ||
           previous_character == '[' || previous_character == '{' || previous_character == 0x91 ||
           previous_character == 0x93 || previous_character == 0x96 || previous_character == 0x97)
            *character = *character == '\'' ? 0x91 : 0x93;
        else
            *character = *character == '\'' ? 0x92 : 0x94;
        return 1;
    }
    return changed;
}

int EditingListEnter(uint8_t* prefix, uint32_t* prefix_length) {
    TextView view;
    TextReader reader;
    TextAtom atom;
    ListPrefix line;
    uint32_t start, caret;
    uint32_t prefix_index = 0, value = 0, marker = 0;
    int error, empty = 1;
    *prefix_length = 0;
    if(TextSourceOpen(&view)) return 0;
    caret = TextSourceLogicalOffset(g_editor.native->caret_offset);
    if(IsLiteralContext(&view, caret)) return 0;
#if WRITER_AS3000
    start = TextSourceLineStart(&view, caret);
#else
    start = MarkdownEditLineStart(&view, caret);
#endif
    line = ListAssistDescribe(&view, start);
    if(!line.kind || line.length > 48) return 0;
    reader.offset = start;
    reader.flags = TextSourceFlagsAt(&view, start);
    while(prefix_index < line.length && TextSourceNext(&view, &reader, &atom) > 0) {
        prefix[prefix_index++] = atom.character;
    }
    if(prefix_index != line.length || reader.offset > caret) return 0;
    while(TextSourceNext(&view, &reader, &atom) > 0 && atom.character != '\r' &&
          atom.character != '\n')
        if(atom.character != ' ' && atom.character != '\t') empty = 0;
    if(empty) {
        error = ReplaceLocalRange(start, caret, 0, 0, UINT32_MAX);
        return error ? -error : 1;
    }
    *prefix_length = line.length;
    if(line.kind == MARKDOWN_LIST_NUMBERED) {
        uint8_t digits[6] __attribute__((aligned(2))), separator = prefix[line.length - 2];
        uint32_t digit_count = 0, digit_index;
        while(marker < line.length && (prefix[marker] == ' ' || prefix[marker] == '\t'))
            ++marker;
        for(digit_index = marker; digit_index < line.length - 2; ++digit_index)
            value = value * 10 + prefix[digit_index] - '0';
        if(value == 999999) {
            *prefix_length = 0;
            return 0;
        }
        ++value;
        do {
            digits[digit_count++] = value % 10 + '0';
            value /= 10;
        } while(value);
        prefix_index = marker;
        while(digit_count)
            prefix[prefix_index++] = digits[--digit_count];
        prefix[prefix_index++] = separator;
        prefix[prefix_index++] = ' ';
        *prefix_length = prefix_index;
    }
    return 0;
}
