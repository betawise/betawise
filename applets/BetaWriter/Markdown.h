#ifndef BETAWRITER_MARKDOWN_H
#define BETAWRITER_MARKDOWN_H
#include "EditorInternal.h"
MarkdownLine MarkdownDescribeLine(const TextView* view, uint32_t position, uint32_t fence);
int MarkdownGetContext(const TextView* view, uint32_t end, uint32_t* fence, uint8_t* flags);
uint32_t MarkdownEditLineStart(const TextView* view, uint32_t position);
void MarkdownFeedWord(uint8_t character);
int MarkdownSameLine(MarkdownLine left, MarkdownLine right);
uint32_t MarkdownCheckpointPosition(const TextView* view, uint32_t position,
                                    uint32_t character_count);
int MarkdownInsertControls(uint32_t position, const uint8_t* bytes, uint32_t length);
int MarkdownFormatFrom(uint32_t start, int through_end);
#endif
