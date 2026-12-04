#include "Transfers.h"
#include "Dialogs.h"
#include <string.h>
_Static_assert(sizeof(UsbRequest_t) == 20, "native USB request");
_Static_assert(sizeof(TextTransfer_t) == 124, "native text transfer");
TextTransfer_t g_transfer;
uint16_t g_usb_connected;
static uint8_t suppressed[128];

void WriterTransferReset(void) {
    g_usb_connected = 0;
    memset(&g_transfer, 0, sizeof(g_transfer));
    memset(suppressed, 0, sizeof(suppressed));
}

static void Show(void) {
    WriterDialogBegin("BetaWriter USB keyboard", "Escape:cancel Send");
    if(g_transfer.phase == 1 || g_transfer.phase == 5)
        WriterDialogRow(2, "Sending document...");
    else if(g_transfer.phase == 3)
        WriterDialogRow(2, "Computer suspended");
    else
        WriterDialogRow(2, "Send:document  Ctrl+File:select");
}

bool WriterTransfer(Message_e message, UsbRequest_t* request, uint32_t* reply) {
    uint32_t family = ((uint32_t)message) & 0xffff0000UL;
    uint16_t key, slot;
    uint8_t before;
    if(family == 0x40000) {
        /* Manager selects System (ID zero), not this legacy Get Utility path.
         * Release/reject an unsupported direct handler; never parse its bytes
         * as editing commands or acknowledge an unimplemented upload. */
        if(request) request->output_length = 0;
        *reply = 8;
        return true;
    }
    if(family != 0x30000) return false;
    *reply = 0;
    if(request) request->output_length = 0;
    if(message == MSG_USB_PLUG) {
        WriterTransferReset();
        if(!g_ready || DocumentsSave()) {
            *reply = 0x12;
            return true;
        }
        DocumentsCheckpoint();
        TextEditorTransferInit(DocumentsEditor(), &g_transfer);
        g_usb_connected = 1;
        TextEditorTransferHandleMessage(&g_transfer, message, request, reply);
        Show();
        return true;
    }
    if(!g_usb_connected) return true;
    if(message == MSG_USB_UNPLUG) {
        TextEditorTransferHandleMessage(&g_transfer, message, request, reply);
        WriterTransferReset();
        /* May immediately enter System/updater. Do not use a stale descriptor
         * or save it on return; focus/refresh reconciles the checkpoint first. */
        DocumentsCheckpoint();
        return true;
    }
    before = g_transfer.phase;
    if(message == MSG_USB_KEY_DOWN || message == MSG_USB_KEY_UP ||
       message == MSG_USB_KEY_DOWN_BUSY || message == MSG_USB_KEY_UP_BUSY ||
       message == MSG_USB_KEY_DOWN_SUSPENDED || message == MSG_USB_KEY_UP_SUSPENDED) {
        if(!request || request->input_length != 2 || !request->input) {
            *reply = 1;
            return true;
        }
        key = *(const uint16_t*)request->input;
        if(message == MSG_USB_KEY_DOWN_SUSPENDED || message == MSG_USB_KEY_UP_SUSPENDED) {
            *reply = 9;
            return true;
        }
        if(suppressed[key & 0x7f]) {
            if(key & KEY_MOD_KEY_UP) suppressed[key & 0x7f] = 0;
            *reply = 1;
            return true;
        }
        if(!(key & KEY_MOD_KEY_UP))
            for(slot = 0; slot < WRITER_SLOTS; ++slot) {
                uint16_t mods = key & 0xfc00;
                if((key & 0xff) == g_slot_keys[slot] &&
                   (mods == KEY_MOD_CTRL || mods == KEY_MOD_CMD || mods == 0x7000 ||
                    mods == (KEY_MOD_CMD | KEY_MOD_ALT) ||
                    mods == (KEY_MOD_CTRL | KEY_MOD_ALT | KEY_MOD_CMD))) {
                    suppressed[key & 0x7f] = 1;
                    *reply = 1;
                    if(g_transfer.phase == 0 || g_transfer.phase == 4) {
                        if(!DocumentsActivate(slot)) {
                            TextEditorTransferInit(DocumentsEditor(), &g_transfer);
                            DocumentsCheckpoint();
                        }
                        Show();
                    }
                    return true;
                }
            }
    }
    /* Keep the complete busy/suspend code. ROM owns conversion, chunk size,
     * progress, cancellation and all HID/controller state. Reply zero leaves
     * ordinary attached-keyboard events to the native host-key dispatcher. */
    TextEditorTransferHandleMessage(&g_transfer, message, request, reply);
    if(g_transfer.phase != before) Show();
    return true;
}
