/* Inert native folder owner; never runs FileManager under a writer identity. */
#include "os3k.h"
APPLET_HEADER_BEGIN
    APPLET_ID(TEXT_OWNER_ID)
    APPLET_NAME("Text codec fixture")
    APPLET_INFO("Disposable USB codec test folder")
    APPLET_FLAGS(0x40)
    APPLET_VERSION(0, 1, "a")
    APPLET_LANGUAGE_EN_US
APPLET_HEADER_END
void ProcessMessage(Message_e message, uint32_t param, uint32_t* status) {
    (void)message;
    (void)param;
    *status = 0;
}
