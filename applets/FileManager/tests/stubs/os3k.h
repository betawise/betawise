#ifndef USB_TEST_OS3K_H
#define USB_TEST_OS3K_H
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
typedef struct { uint16_t file_id, read_only; } TextEditor_t;
typedef struct { TextEditor_t* editor; uint32_t offset; uint8_t flags; } TextScan_t;
#define TEXT_EDITOR_READ_ONLY 1
#define TEXT_EDITOR_DEFER_LAYOUT 2
#define TEXT_EDITOR_EDITABLE 0
#define TEXT_POSITION_START 0
#define TEXT_BYTES_PLAIN 1
#define FILE_OPEN_KEEP_POSITION 0
int32_t TextEditorInit(TextEditor_t*, uint16_t, unsigned, uint32_t,
                       uint16_t, uint16_t, uint16_t, uint16_t);
int32_t TextScanInit(TextEditor_t*, TextScan_t*, unsigned);
uint32_t TextScanRead(TextScan_t*, uint32_t, uint8_t*, bool, unsigned,
                      bool, bool, bool, bool, const char*);
int32_t TextScanInsert(TextScan_t*, void*, uint32_t, unsigned);
int32_t TextEditorSavePosition(TextEditor_t*);
int32_t FileOpen(uint16_t, unsigned);
int32_t FileQuerySize(uint16_t);
int32_t FileAccessTag(uint16_t, uint16_t, uint16_t*);
int32_t FileSetFolder(uint32_t, uint32_t*);
void FileClose(void);
int32_t FileCreate(uint8_t, const char*, uint32_t, uint32_t);
int32_t FileDelete(uint16_t);
int32_t FileWriteBuffer(uint16_t, const void*, uint32_t, uint32_t);
uint32_t FileGetFreeSpace(void);
int32_t FileTestFlags(uint16_t, uint32_t);
#endif
