#include "os3k.h"
APPLET_HEADER_BEGIN
 APPLET_ID(0xFF05)
 APPLET_NAME("Dialog storage probe")
 APPLET_INFO("Disposable SDK memory probe")
 APPLET_VERSION(1,0,' ')
 APPLET_LANGUAGE_EN_US
APPLET_HEADER_END
volatile uintptr_t probe_pointer;
size_t probe_capacity;
void ProcessMessage(Message_e message,uint32_t param,uint32_t *status){
 (void)param;*status=0;
 if(message==MSG_CHAR){
  probe_pointer=(uintptr_t)BorrowForegroundStorage(&probe_capacity);
 }
}
