#include "os3k.h"
#ifndef LIFETIME_APPLET_ID
#define LIFETIME_APPLET_ID 0xA1ED
#endif
APPLET_HEADER_BEGIN
 APPLET_ID(LIFETIME_APPLET_ID)
 APPLET_NAME("Timer focus probe")
 APPLET_INFO("Disposable guarded callback/focus fixture")
 APPLET_VERSION(1,0,' ')
 APPLET_LANGUAGE_EN_US
APPLET_HEADER_END
volatile uint32_t init_count,focus_count,lost_count,done;
volatile uint32_t observed_flag,cancel_target,wait_base_before,wait_base_after;
volatile int32_t start_status,stopped_status;
volatile uint32_t stopped_handle;
struct TimerRecord {uint32_t pre;uint8_t flag,pad;uint16_t handle;uint32_t post;};
struct Trace {uint32_t pre,a5,event,sr,count,post;};
volatile struct TimerRecord timer_record={0x1122aabb,0xa5,0x5a,0xffff,0x3344ccdd};
volatile struct Trace trace={0x5566eeff,0,0,0,0,0x778899aa};
volatile uint16_t callback_code[40];
static uint32_t base(void){uint32_t a;__asm__ volatile("move.l %%a5,%0":"=d"(a));return a;}
static void address(unsigned *i,uintptr_t a){callback_code[(*i)++]=(uint16_t)(a>>16);callback_code[(*i)++]=(uint16_t)a;}
static void start(uint16_t ms){
 unsigned i=0;
 trace.a5=trace.event=trace.sr=trace.count=0;
 timer_record.flag=0xa5;timer_record.handle=0xffff;
 /* Preserve D0 and log through absolute owner addresses. Never dereference
    incoming A5: expiry may interrupt a different applet. */
 callback_code[i++]=0x2f00; /* move.l d0,-(sp) */
 callback_code[i++]=0x23cd;address(&i,(uintptr_t)&trace.a5);
 callback_code[i++]=0x202f;callback_code[i++]=8;
 callback_code[i++]=0x23c0;address(&i,(uintptr_t)&trace.event);
 callback_code[i++]=0x40c0; /* move.w sr,d0 */
 callback_code[i++]=0x23c0;address(&i,(uintptr_t)&trace.sr);
 callback_code[i++]=0x52b9;address(&i,(uintptr_t)&trace.count);
 callback_code[i++]=0x201f;callback_code[i++]=0x4e75;
 start_status=TimerStart(ms,&timer_record.flag,(TimerCallback_t)(uintptr_t)callback_code,(TimerId_t *)&timer_record.handle);
}
void BwProcessMessage(Message_e message,uint32_t param,uint32_t *status){
 *status=0;
 switch(message){
 case MSG_INIT:++init_count;break;
 case MSG_SETFOCUS:++focus_count;break;
 case MSG_KILLFOCUS:++lost_count;break;
 case MSG_CHAR:
  done=0;
  switch(param){
  case 'e':start(3000);done=1;break;
  case 'l':start(10000);done=1;break;
  case 'c':TimerCancel((TimerId_t)cancel_target);done=2;break;
  case 'w':case 'v':{
   uint32_t begin=GetUptimeMilliseconds();wait_base_before=base();
   while(GetUptimeMilliseconds()-begin<(param=='v'?4000u:7000u)){
    if(param=='w' && *(volatile uint8_t *)(uintptr_t)observed_flag!=0xa5)break;
    BusyLoop(20);
   }
   wait_base_after=base();done=3;break;
  }
  case 's':{
   TimerId_t output=0x1234;
   start(10000);wait_base_before=base();
   /* Original Neo 3.21 service-stop routine. Private diagnostic entry;
      no supported public timer-stop API is claimed. */
   ((void (*)(void))(uintptr_t)0x424d38)();
   wait_base_after=base();
   stopped_status=TimerStart(1000,0,0,&output);stopped_handle=output;
   TimerCancel((TimerId_t)cancel_target);done=4;break;
  }
  default:break;
  }
  break;
 default:break;
 }
}
_Static_assert(sizeof(struct TimerRecord)==12 && offsetof(struct TimerRecord,flag)==4 && offsetof(struct TimerRecord,handle)==6,"timer guard layout");
_Static_assert(sizeof(struct Trace)==24 && offsetof(struct Trace,count)==16,"callback trace layout");
