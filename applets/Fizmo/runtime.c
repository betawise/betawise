#include "adapter.h"
#include "interpreter/fizmo.h"
#include "interpreter/config.h"
#include <setjmp.h>
#include <time.h>
#include <errno.h>
#ifndef FIZMO_HEAP_KIB
#define FIZMO_HEAP_KIB 64
#endif
#define CAPACITY (FIZMO_HEAP_KIB*1024u)
typedef struct Block { size_t size; struct Block *next; bool free; } Block;
static union { Block align; unsigned char bytes[CAPACITY]; } heap;
static Block *first;
volatile struct NeoMemory neo_memory={.signature=0x46495a4d};
static jmp_buf session;
FILE *stdin, *stdout=(FILE*)1, *stderr=(FILE*)2;
void neo_memory_reset(void) { first=NULL;neo_memory.used=neo_memory.peak=neo_memory.allocations=neo_memory.rejected=0; }
void *malloc(size_t n) {
 if(n>CAPACITY-sizeof(Block))goto fail;
 n=(n+3)&~3u;if(!n)n=4;
 if(!first){first=(Block*)heap.bytes;*first=(Block){CAPACITY-sizeof(Block),NULL,true};}
 for(Block*b=first;b;b=b->next) if(b->free&&b->size>=n) {
  if(b->size>=n+sizeof(Block)+4){Block*r=(Block*)((char*)(b+1)+n);*r=(Block){b->size-n-sizeof(Block),b->next,true};b->next=r;b->size=n;}
  b->free=false;neo_memory.used+=b->size+sizeof(Block);++neo_memory.allocations;
  if(neo_memory.used>neo_memory.peak)neo_memory.peak=neo_memory.used;return b+1;
 }
fail: ++neo_memory.rejected;fputs("Fizmo: insufficient working RAM.\n",stdout);exit(1);
}
void free(void *p) {
 if(!p)return;Block*b=(Block*)p-1;neo_memory.used-=b->size+sizeof(Block);b->free=true;
 for(b=first;b&&b->next;) {Block*n=b->next;if(b->free&&n->free){b->size+=sizeof(Block)+n->size;b->next=n->next;}else b=n;}
}
void *realloc(void *p,size_t n) {
 if(!p)return malloc(n);if(!n){free(p);return NULL;}
 Block*b=(Block*)p-1;if(n<=b->size)return p;
 void*r=malloc(n);if(r){memcpy(r,p,b->size);free(p);}return r;
}
void *calloc(size_t n,size_t s) {if(s&&n>SIZE_MAX/s)return NULL;void*p=malloc(n*s);if(p)memset(p,0,n*s);return p;}
char *strdup(const char *s) {char*p=malloc(strlen(s)+1);if(p)strcpy(p,s);return p;}
char *getenv(const char *s) {(void)s;return NULL;}
time_t time(time_t *p) {time_t t=neo_seconds();if(p)*p=t;return t;}
void exit(int status) {longjmp(session,status?status:1);}
extern z_file *neo_select_story(void);
void neo_session(void) {
 neo_memory_reset();
 if(setjmp(session))return;
 neo_register_storage();neo_register_backend();
 z_file *story=neo_select_story();
 if(!story){fputs("No story selected (RAM tag 5A33 or ROM source).",stdout);return;}
 set_configuration_value("max-undo-steps","1");
 set_configuration_value("disable-hyphenation","true");
 set_configuration_value("disable-sound","true");
 set_configuration_value("disable-external-streams","true");
 set_configuration_value("savegame-default-filename","save.qut");
 fizmo_start(story,NULL,NULL);
}
/* Hyphenation is intentionally disabled; ordinary word wrapping stays active. */
void free_hyphenation_memory(void) {}
z_ucs *hyphenate(z_ucs *word) { (void)word;return NULL; }
void init_patterns(void) {}
int abs(int n) {return n<0?-n:n;}
int strcasecmp(const char*a,const char*b) {while(*a&&((*a|32)==(*b|32))){++a;++b;}return (unsigned char)*a-(unsigned char)*b;}
long strtol(const char*s,char**end,int base) {
 while(*s==' '||*s=='\t')++s;bool neg=*s=='-';if(*s=='-'||*s=='+')++s;
 const char*start=s;unsigned long n=0; if(base==0)base=10;
 while(*s>='0'&&*s<='9'&&*s-'0'<base){unsigned d=*s++-'0';if(n>(0x7ffffffful-d)/(unsigned)base){errno=ERANGE;n=0x7fffffff;break;}n=n*base+d;}
 if(end)*end=(char*)(s==start?start:s);return neg?-(long)n:n;
}
/* The embedded build uses only %s, %c, %d/%ld, %u/%lu, %x/%lx and %%.
 * Unsupported formats fail, rather than writing beyond the caller's buffer. */
int vsnprintf(char*out,size_t cap,const char*fmt,va_list ap) {
 size_t used=0;
 #define EMIT(c) do{if(cap&&used<cap-1)out[used]=(c);++used;}while(0)
 while(*fmt){if(*fmt!='%'){EMIT(*fmt++);continue;}++fmt;bool lng=*fmt=='l';if(lng)++fmt;
 char spec=*fmt++;if(spec=='%'){EMIT('%');continue;}
 if(spec=='s'){const char*s=va_arg(ap,char*);if(!s)s="(null)";while(*s)EMIT(*s++);continue;}
 if(spec=='c'){EMIT(va_arg(ap,int));continue;}
 if(spec!='d'&&spec!='u'&&spec!='x'){if(cap)out[0]=0;return -1;}
 unsigned long v;bool neg=false;
 if(spec=='d'){long n=lng?va_arg(ap,long):va_arg(ap,int);neg=n<0;v=neg?0ul-(unsigned long)n:n;}
 else v=lng?va_arg(ap,unsigned long):va_arg(ap,unsigned);
 char b[32];unsigned k=0,radix=spec=='x'?16:10;do{b[k++]="0123456789abcdef"[v%radix];v/=radix;}while(v);
 if(neg)EMIT('-');while(k)EMIT(b[--k]);
 }
 if(cap)out[used<cap?used:cap-1]=0;
 return used;
 #undef EMIT
}
int snprintf(char*out,size_t cap,const char*fmt,...) {va_list ap;va_start(ap,fmt);int n=vsnprintf(out,cap,fmt,ap);va_end(ap);return n;}
