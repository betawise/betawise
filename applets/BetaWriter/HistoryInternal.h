#ifndef BETAWRITER_HISTORY_INTERNAL_H
#define BETAWRITER_HISTORY_INTERNAL_H
#include "History.h"
#include "TextSource.h"

#define HISTORY_PACKET_MAX 64
#define HISTORY_DATA_MAX 55
#define HISTORY_ROOT_SIZE 61
#define HISTORY_MAGIC UINT32_C(0x42574a36)
/* BWJ6 adds per-packet checksums and source-ordinal viewport bookmarks.
 * Its format is deliberately distinct from the experimental BWJ5 companion. */
typedef struct {
    uint32_t magic, trailer_bytes, applied_transaction, next_transaction, group_transaction,
        group_kind, last_edit_time, source_count;
    uint32_t last_raw_caret, last_source_caret, transaction_count, transaction_offset, reserved;
} HistoryRoot;
typedef struct {
    uint32_t id, before_caret, before_anchor, before_selected, before_viewport;
    uint32_t after_caret, after_anchor, after_selected, after_viewport;
    uint32_t minimum_position, wide, previous, next;
} HistoryTransaction;
typedef struct {
    uint32_t id, position, removed, added;
} HistoryOperation;
_Static_assert(sizeof(HistoryRoot) + 9 == HISTORY_ROOT_SIZE, "journal root frame");
_Static_assert(sizeof(HistoryTransaction) + 9 <= HISTORY_PACKET_MAX, "transaction frame");

int HistoryReadRoot(HistoryRoot* root);
int HistoryRead(uint32_t offset, void* bytes, uint32_t length);
int HistoryInsertSpace(uint32_t offset, uint32_t length);
int HistoryInsert(uint32_t offset, const void* bytes, uint32_t length);
int HistoryDelete(uint32_t offset, uint32_t length);
int HistoryOverwrite(uint32_t offset, const void* bytes, uint32_t length);
int HistoryPacket(uint32_t offset, uint8_t type, const void* bytes, uint32_t length, bool insert);
int HistoryRecord(uint32_t offset, uint8_t* type, uint32_t* length);
int HistorySaveRoot(const HistoryRoot* root);
uint32_t HistoryHead(const HistoryRoot* root);
uint32_t HistoryUsed(const HistoryRoot* root);
int HistoryAppend(HistoryRoot* root, uint8_t type, const void* bytes, uint32_t length);
int HistoryReserve(uint32_t length);
#endif
