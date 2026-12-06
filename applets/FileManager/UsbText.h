#ifndef FILE_MANAGER_USB_TEXT_H
#define FILE_MANAGER_USB_TEXT_H
#include "UsbFiles.h"
#include <stdbool.h>

bool UsbTextOwner(uint16_t app);
int UsbTextMeasure(uint16_t app, const struct UsbFilesFile* file, uint32_t* length, bool* markdown);
int UsbTextOpen(uint16_t app, const struct UsbFilesFile* file);
int UsbTextRead(uint8_t* bytes, uint16_t count);
int UsbTextBeginWrite(uint16_t file);
/* Write/finish: -2 is invalid/unrepresentable UTF-8, -1 is a native-file error. */
int UsbTextWrite(const uint8_t* bytes, uint16_t count);
int UsbTextFinishWrite(uint16_t app, const struct UsbFilesFile* file);
void UsbTextReset(void);

#endif
