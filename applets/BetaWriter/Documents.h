#ifndef WRITER_DOCUMENTS_H
#define WRITER_DOCUMENTS_H
#include "os3k.h"
#include "Platform.h"

#define WRITER_SLOTS 8
#define WRITER_MAX_LENGTH 51200UL
#define WRITER_OPEN_HEADROOM 25600UL
#define WRITER_CREATE_HEADROOM (WRITER_OPEN_HEADROOM + 1536UL)
#define WRITER_UNBOUND 0x00ff
#define WRITER_ERROR_UNSUPPORTED INT32_C(0x05000001)
#define WRITER_ERROR_KEEP_TEXT INT32_C(0x05000002)
#define WRITER_ERROR_NAME INT32_C(0x05000003)
#define WRITER_ERROR_WORD_LIST_SIZE INT32_C(0x05000004)

typedef struct {
    TextEditor_t editor;
    uint16_t loaded;
} Workspace;
extern Workspace g_workspaces[WRITER_SLOTS];
extern uint16_t g_active_slot, g_ready;
extern uint32_t g_max_length;
extern const uint8_t g_slot_keys[WRITER_SLOTS];

TextEditor_t* DocumentsEditor(void);
void DocumentsDefaultName(unsigned slot, char name[16]);
int32_t DocumentsStart(void);
void DocumentsCheckpoint(void);
bool DocumentsReconcile(void);
int32_t DocumentsActivate(unsigned slot);
int32_t DocumentsSave(void);
int32_t DocumentsValidate(uint16_t id);
int32_t DocumentsAuthorize(uint16_t id);
bool DocumentsNamed(uint16_t id);
bool DocumentsEmpty(void);
int32_t DocumentsRename(const char* name);
int32_t DocumentsOpen(uint16_t id);
int32_t DocumentsClose(void);
int32_t DocumentsClear(void);
int32_t DocumentsRecover(bool all);
int32_t DocumentsDelete(void);
/* Count named documents and optionally read one entry by its zero-based index.
 * Either output may be NULL; both NULL performs a count-only scan. */
unsigned DocumentsScanCatalog(unsigned selected, uint16_t* selected_id, char selected_name[16]);
#endif
