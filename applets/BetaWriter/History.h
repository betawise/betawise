#ifndef BETAWRITER_HISTORY_H
#define BETAWRITER_HISTORY_H
#include "Documents.h"
#ifndef WRITER_HISTORY_BUDGET
#define WRITER_HISTORY_BUDGET 16384UL
#endif
#define WRITER_HISTORY_LEVELS 16

typedef struct {
    uint32_t writes, shifted, retired, undos, redos, rejected, errors, barriers;
} HistoryDiagnostics;
extern HistoryDiagnostics g_history;

int HistoryBeginEvent(uint32_t message, uint32_t parameter);
int HistoryFinish(void);
void HistoryBreakGroup(void);
bool HistoryHandleShortcut(uint32_t message, uint32_t parameter, int32_t* result);
int HistoryNative(TextEditor_t* editor, uint32_t message, uint32_t parameter, uint32_t context,
                  int32_t* status);
int HistoryPrepareReplacement(const uint8_t* bytes, uint32_t length);
int HistoryFinishReplacement(int result);
int HistoryValidateExtent(uint16_t file, uint32_t length, uint32_t* body_end,
                          uint32_t* source_count);
int HistoryDiscardExternal(uint16_t file);
uint32_t HistoryEditorContentLength(TextEditor_t* editor);
uint32_t HistorySourceLength(uint32_t raw_length);
void HistoryReset(void);
int HistoryNormalizeSelection(void);
int HistoryInsertPlain(TextScan_t* scan, const uint8_t* bytes, uint32_t length);
#endif
