#ifndef BETAWRITER_TRANSFERS_H
#define BETAWRITER_TRANSFERS_H
#include "Documents.h"
extern TextTransfer_t g_transfer;
extern uint16_t g_usb_connected;
bool WriterTransfer(Message_e message, UsbRequest_t* request, uint32_t* reply);
void WriterTransferReset(void);
#endif
