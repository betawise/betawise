#ifndef BETAWRITER_EDITOR_INTERNAL_H
#define BETAWRITER_EDITOR_INTERNAL_H
#include "Documents.h"

/* Verified native text tokens and font bits used by the source adapter. */
enum {
    EDITOR_TOKEN_QUOTE = 0xb0,
    EDITOR_TOKEN_SET_FLAGS = 0xb1,
    EDITOR_TOKEN_CLEAR_FLAGS = 0xb2,
    EDITOR_TOKEN_WRAP = 0x8f,
    EDITOR_TOKEN_GAP = 0xa7,
    EDITOR_STYLE_BOLD = 4,
    EDITOR_STYLE_ITALIC = 8,
    EDITOR_STYLE_MASK = EDITOR_STYLE_BOLD | EDITOR_STYLE_ITALIC
};
enum { MARKDOWN_LIST_NONE, MARKDOWN_LIST_BULLET, MARKDOWN_LIST_NUMBERED };

/* Private state shared by the editing modules. EditorFeatures owns its
 * lifetime; no file-buffer pointer remains bound across a native operation. */
/* Encoded byte offsets exclude the native gap; length includes any preview. */
typedef struct {
    const uint8_t* data;
    uint32_t length, gap_start, gap_size;
} TextView;
typedef struct {
    uint32_t offset;
    uint8_t flags;
} TextReader;
typedef struct {
    uint32_t control_offset, text_offset, end_offset;
    uint8_t character, previous_flags, flags;
} TextAtom;
typedef struct {
    uint32_t fence_ticks, prefix_length;
    uint8_t base_flags, list_type, code, incomplete, quote;
} MarkdownLine;
/* Checkpoints store source-character indices, not physical file offsets. */
typedef struct {
    uint32_t source_index, code_ticks, fence_ticks, line_start, lookahead_count, word_tail;
    MarkdownLine line;
    uint8_t emphasis_flags, underscore_flags, previous_character, escaped, plain, flags, valid,
        word_url;
} MarkdownCheckpoint;
typedef struct {
    uint16_t file_id;
    uint32_t caret, line_start, fence_ticks, word_tail;
    uint8_t flags, last_character, prefix_pending, at_end, literal, changed, plain, word_url;
    MarkdownCheckpoint checkpoint, end_checkpoint;
} MarkdownState;
typedef struct {
    uint8_t active, character, flags, replacement, clipboard;
    uint8_t after_flags, after_style_seen, first_style_seen, checkpoint_valid;
    uint32_t position, length, removed_length, checkpoint_position;
    uint32_t original_caret, original_anchor, original_viewport, original_io;
    const uint8_t* data;
} EditPreview;
typedef struct {
    TextEditor_t* native;
    MarkdownState markdown;
    EditPreview preview;
    int32_t error;
    uint8_t restyle_paste;
} EditorContext;
extern EditorContext g_editor;

/* Stable diagnostics consumed by the deterministic Neo acceptance harness. */
typedef struct {
    uint32_t events, rewrites, fastpath, decoded, parsed, message, parameter;
    uint16_t phase;
} EditorPerformance;
extern EditorPerformance g_perf;
extern volatile uint16_t g_edit_stage;
extern volatile uint32_t g_prescroll_count, g_paste_fallback;
#endif
