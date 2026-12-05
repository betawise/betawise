#ifndef BETAWRITER_TEXT_SOURCE_H
#define BETAWRITER_TEXT_SOURCE_H
#include "EditorInternal.h"
/* Positions in TextView omit the native gap and include prospective edits. */
void TextSourceInvalidate(void);
int TextSourceOpen(TextView* view);
int TextSourceOpenRaw(TextView* view);
int TextSourceNext(const TextView* view, TextReader* reader, TextAtom* atom);
int TextSourcePrevious(const TextView* view, uint32_t* position, uint8_t* character);
uint32_t TextSourceLineStart(const TextView* view, uint32_t position);
int TextSourceReadCharacter(const TextView* view, uint32_t* position, uint8_t* flags);
uint32_t TextSourceCharacterIndex(const TextView* view, uint32_t position);
uint32_t TextSourcePosition(const TextView* view, uint32_t character_count);
uint8_t TextSourceFlagsAt(const TextView* view, uint32_t position);
int TextSourceSeek(uint32_t position, int draw_selection);
int TextSourceAtEnd(const TextView* view, uint32_t position);
void TextCopyBytes(void* destination, const void* source, uint32_t byte_count);
void TextMoveBytes(uint8_t* destination, const uint8_t* source, uint32_t byte_count);

/* Small address/conversion helpers stay inline in the hot source-scanning
 * loops. Stateful traversal and mutation live in separately compiled modules. */
static inline uint32_t PreviewToSourceOffset(uint32_t position) {
    if(!g_editor.preview.active || position < g_editor.preview.position) return position;
    return position >= g_editor.preview.position + g_editor.preview.length
               ? position - g_editor.preview.length + g_editor.preview.removed_length
               : g_editor.preview.position;
}

static inline uint32_t SourceToPreviewOffset(uint32_t position) {
    if(!g_editor.preview.active || position <= g_editor.preview.position) return position;
    return position >= g_editor.preview.position + g_editor.preview.removed_length
               ? position - g_editor.preview.removed_length + g_editor.preview.length
               : g_editor.preview.position;
}

static inline const uint8_t* TextSourcePointer(const TextView* view, uint32_t position) {
    if(g_editor.preview.active && position >= g_editor.preview.position &&
       position < g_editor.preview.position + g_editor.preview.length)
        return g_editor.preview.data + position - g_editor.preview.position;
    position = PreviewToSourceOffset(position);
    return view->data + position + (position >= view->gap_start ? view->gap_size : 0);
}

static inline uint32_t TextSourceGapOffset(const TextView* view) {
    return g_editor.preview.active ? SourceToPreviewOffset(view->gap_start) : view->gap_start;
}

static inline uint32_t TextSourceSpanEnd(const TextView* view, uint32_t position, uint32_t end) {
    uint32_t gap = TextSourceGapOffset(view);
    if(position < gap && gap < end) end = gap;
    if(g_editor.preview.active) {
        if(position < g_editor.preview.position && g_editor.preview.position < end)
            end = g_editor.preview.position;
        else if(position >= g_editor.preview.position &&
                position < g_editor.preview.position + g_editor.preview.length &&
                g_editor.preview.position + g_editor.preview.length < end)
            end = g_editor.preview.position + g_editor.preview.length;
    }
    return end;
}

static inline uint32_t TextSourceLogicalOffset(uint32_t position) {
    if(position >= g_editor.native->gap_end)
        return position - (g_editor.native->gap_end - g_editor.native->gap_start);
    if(position > g_editor.native->gap_start) return g_editor.native->gap_start;
    return position;
}

static inline uint32_t TextSourcePhysicalOffset(uint32_t position) {
    return position >= g_editor.native->gap_start
               ? position + (g_editor.native->gap_end - g_editor.native->gap_start)
               : position;
}

static inline __attribute__((always_inline)) uint8_t TextSourceByte(const TextView* view,
                                                                    uint32_t position) {
    return *TextSourcePointer(view, position);
}

/* Neo 3.15 reserved text-byte classes; literal source needs B0 quoting. */
static inline int TextIsWordCharacter(uint8_t character) {
    return (character >= 'a' && character <= 'z') || (character >= 'A' && character <= 'Z') ||
           (character >= '0' && character <= '9');
}

static inline int TextIsWhitespace(uint8_t character) {
    return !character || character == ' ' || character == '\t' || character == '\r' ||
           character == '\n';
}

static inline int TextIsPunctuation(uint8_t character) {
    return character >= 33 && character <= 126 && !TextIsWordCharacter(character);
}

/* Validate a pure ASCII span using advancing pointers, not a logical-index
 * address calculation and character-count update for every byte. */
static inline __attribute__((always_inline)) const uint8_t*
TextSourceAsciiSpan(const uint8_t* bytes, const uint8_t* end, int fence) {
    while(bytes < end) {
        uint8_t character = *bytes;
        if(character >= 127 || (fence && character == '`') ||
           (character < 32 && character != '\r' && character != '\n' && character != '\t'))
            break;
        ++bytes;
    }
    return bytes;
}

static inline uint32_t TextSourceLength(const TextView* view) {
    return view->length;
}

#endif
