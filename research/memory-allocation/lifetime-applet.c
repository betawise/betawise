#include "os3k.h"
#ifndef LIFETIME_APPLET_ID
#define LIFETIME_APPLET_ID 0xA1ED
#endif
APPLET_HEADER_BEGIN
 APPLET_ID(LIFETIME_APPLET_ID)
 APPLET_NAME("Lifetime probe")
 APPLET_INFO("Disposable memory lifetime fixture")
 APPLET_VERSION(1,0,' ')
 APPLET_LANGUAGE_EN_US
APPLET_HEADER_END
volatile uint32_t marker=0x11223344;
volatile uint32_t focus_count, init_count, last_message;
volatile uint8_t owned[32];
volatile uintptr_t scratch_address;
volatile uint32_t scratch_size;
void BwProcessMessage(Message_e message,uint32_t param,uint32_t *status){
 last_message=message;
 switch((uint32_t)message&0x00ffffff){
 case MSG_INIT: ++init_count;break;
 case MSG_SETFOCUS: ++focus_count;break;
 case MSG_CHAR: {
  void *scratch=0;uint32_t size=0;
  marker=param;
  for(unsigned i=0;i<sizeof owned;i++)owned[i]=(uint8_t)param;
  if(CallSysInt(0,SYS_INT_GET_SCRATCH_BUFFER_PTR,&scratch) &&
     CallSysInt(0,SYS_INT_GET_SCRATCH_BUFFER_SIZE,&size)){
   scratch_address=(uintptr_t)scratch;scratch_size=size;
   for(unsigned i=0;i<16;i++)((volatile uint8_t *)scratch)[i]=(uint8_t)param;
  }
  break;
 }
 default:break;
 }
 *status=0;
}
