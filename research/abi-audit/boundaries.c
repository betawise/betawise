#include "os3k.h"
#ifndef RESULT
#error RESULT required
#endif
#define OUT ((volatile uint32_t *)RESULT)
#define TEXT ((char *)(RESULT+0x300))
volatile uint32_t owner_cookie;
extern void observe_args(void *, uint8_t, uint16_t, uint64_t, void *);
extern void callback_owned_entry(TimerEvent_e);
extern uintptr_t raw_integer_memchr(const void *, int, size_t) __asm__("memchr");
/* Both scalar and pointer declarations must consume the firmware D0. */
extern void *raw_pointer_memchr(const void *, int, size_t) __asm__("memchr");
extern MarkupResult_t _OS3K_MarkupGetText(const MarkupElement_t *, char *, int16_t, int16_t *);
struct S4 { uint32_t x; }; struct S8 {uint32_t x,y;};
struct S6 {uint8_t status; uint32_t count;};
struct S4 compiler_s4(void){return (struct S4){0x11223344};}
struct S8 compiler_s8(void){return (struct S8){0x11223344,0x55667788};}
struct S6 compiler_s6(void){return (struct S6){0x12,0x3456789a};}
void compiler_scalar_pointer(void){
 observe_args(TEXT,0xab,0xcdef,UINT64_C(0x1122334455667788),(void *)RESULT);
 OUT[0]=(uint32_t)atoi(TEXT);OUT[1]=strlen(TEXT);
 OUT[2]=BusyLoop(0);
 OUT[3]=raw_integer_memchr(TEXT,'f',4);
 OUT[4]=(uintptr_t)memchr(TEXT,'f',4);
 OUT[5]=(uintptr_t)memchr(TEXT,'Z',4);
 OUT[6]=(uintptr_t)raw_pointer_memchr(TEXT,'f',4);
}
void compiled_aggregate(void){
 MarkupResult_t r=MarkupGetText((void *)(RESULT+0x400),TEXT,10,(void *)(RESULT+0x380));
 OUT[8]=r.status;OUT[9]=r.offset;
 r=MarkupGetText((void *)(RESULT+0x400),TEXT,10,(void *)(RESULT+0x380));
 OUT[10]=r.status;OUT[11]=r.offset;
}
void callback_plain(TimerEvent_e event){
 uint32_t base; __asm__ volatile("move.l %%a5,%0":"=d"(base));
 OUT[16]=base;OUT[17]=event;OUT[18]=0x70617373;
}
void callback_owned(TimerEvent_e event){
 uint32_t base; __asm__ volatile("move.l %%a5,%0":"=d"(base));
 OUT[20]=base;OUT[21]=event;OUT[22]=owner_cookie;
}
void start_plain(void){OUT[24]=TimerStart(100,(void *)(RESULT+0x200),callback_plain,(void *)(RESULT+0x202));}
void start_owned(void){OUT[24]=TimerStart(100,(void *)(RESULT+0x200),callback_owned_entry,(void *)(RESULT+0x202));}
_Static_assert(sizeof(struct S6)==6 && offsetof(struct S6,count)==2,"aggregate layout");
_Static_assert(sizeof(TimerEvent_e)==1,"callback enum width");
