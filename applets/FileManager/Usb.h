#ifndef FILE_MANAGER_USB_H
#define FILE_MANAGER_USB_H

#include <stdbool.h>
#include <stdint.h>

#define FILE_MANAGER_ID 0xA1F1

/* Exclusive foreground session. Call before cable attachment; do not pump the
 * native external-link workflow between Start and Stop. AS3000 3.01 / Neo 3.15 (ISP1763). */
uint8_t UsbPacketSize(void);
bool UsbStart(bool ptp, bool writable);
void UsbPoll(void);
void UsbStop(void);
bool UsbActive(void);
bool UsbIsPtp(void);
bool UsbWritable(void);
bool UsbRawEnabled(void);
void UsbSetRawEnabled(bool enabled);
const char* UsbErrorMessage(void);

#endif
