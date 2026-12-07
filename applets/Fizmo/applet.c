#include "os3k_display_internal.h"
#include "adapter.h"
#include "setjmp.h"
void neo_session(void);
void neo_redraw_backend(void);
#ifdef FIZMO_TEST_STORY
#include FIZMO_TEST_STORY
#include "story.h"
static void fixture(void) {
#ifdef FIZMO_TEST_ROM
 neo_use_rom_story(fixture_story,sizeof fixture_story);
#else
 int32_t id=FileFindByTag(0x5a33);
 if(id<0) { id=FileCreate(0,"Test story",sizeof fixture_story,sizeof fixture_story);
  if(id>=0) { FileWriteBuffer(id,fixture_story,sizeof fixture_story,FILE_WRITE_OVERWRITE);FileAccessTag(id,0x5a33,NULL); }
 }
#endif
}
#endif
APPLET_HEADER_BEGIN
 APPLET_ID(0xFF61)
 APPLET_NAME("Fizmo")
 APPLET_FLAGS(APPLET_FLAG_NEO_REQUIRED)
 APPLET_INFO("Experimental Fizmo port; BSD licenses")
 APPLET_VERSION(0, 1, "0")
 APPLET_LANGUAGE_EN_US
APPLET_HEADER_END
enum { STACK_BYTES=8192 };
static unsigned char guest_stack[STACK_BYTES] __attribute__((aligned(4)));
static jmp_buf host_context,guest_context;
static bool running, finished, waiting, foreground;
static int pending_key;
static bool has_key;
volatile uint32_t neo_stack_peak,neo_focus_count,neo_killfocus_count;
extern void neo_stack_enter(void *top,void (*entry)(void)) __attribute__((noreturn));
static void measure_stack(void) {
 unsigned untouched=0;
 while(untouched<STACK_BYTES&&guest_stack[untouched]==0xa5)++untouched;
 unsigned used=STACK_BYTES-untouched;
 if(used>neo_stack_peak)neo_stack_peak=used;
}
static void guest_main(void) {
 neo_session();finished=true;waiting=false;
 measure_stack();longjmp(host_context,2);
}
static void resume(void) {
 if(setjmp(host_context)==0) {
  if(!running) {running=true;memset(guest_stack,0xa5,sizeof guest_stack);neo_stack_enter(guest_stack+STACK_BYTES,guest_main);}
  longjmp(guest_context,1);
 }
 measure_stack();
}
void neo_dimensions(int *rows, int *cols) {
 uint8_t r, c; _DisplayGetSize(&r, &c); *rows=r; *cols=c;
}
void neo_cursor(int y, int x, bool visible) {
 SetCursor(y,x,visible ? CURSOR_MODE_SHOW : CURSOR_MODE_HIDE);
}
void neo_cell(int y,int x,unsigned c,bool inverse) {
 SetCursor(y,x,CURSOR_MODE_HIDE); _DisplayPutChar(c);
 if(inverse) { int rows,cols; neo_dimensions(&rows,&cols);
 RasterOp((x-1)*(264/cols),(y-1)*(64/rows),264/cols,64/rows,NULL,ROP_DSTINVERT); }
}
int neo_key(void) {
 while(!has_key) {
  waiting=true;
  if(setjmp(guest_context)==0)longjmp(host_context,1);
 }
 waiting=false;has_key=false;return pending_key;
}
static int translate(KeyMod_e k) {
 if(k&KEY_MOD_KEY_UP)return -1;
 switch(k&0x7f) {
  case KEY_ESC:return 0x400b;
  case KEY_LEFT:return 0x4003;case KEY_RIGHT:return 0x4004;
  case KEY_UP:return 0x4005;case KEY_DOWN:return 0x4006;
  case KEY_HOME:return 0x4007;case KEY_END:return 0x4008;
  case KEY_DELETE:return 0x4002;
 }
 char sequence[8];size_t n=ConsoleKeySequence(k,sequence);
 return n==1?(unsigned char)sequence[0]:-1;
}
uint32_t neo_seconds(void) { return GetUptimeSeconds(); }
void ProcessMessage(Message_e message,uint32_t param,uint32_t *status) {
 *status=0;
 if(message==MSG_KILLFOCUS) {
  foreground=false;++neo_killfocus_count;SetCursorMode(CURSOR_MODE_HIDE);return;
 }
 if(message==MSG_SETFOCUS) {
  foreground=true;++neo_focus_count;
  if(finished) {ClearScreen();puts("Session ended. Restart applet to play again.");return;}
  if(running) {neo_redraw_backend();return;}
  ClearScreen();
#ifdef FIZMO_TEST_STORY
  fixture();
#endif
  resume();return;
 }
 if(message==MSG_REFRESH&&running&&!finished&&foreground) {neo_redraw_backend();return;}
 if(!foreground||!running||finished||!waiting)return;
 if(message==MSG_KEY||message==MSG_CHAR) {
  int c=message==MSG_KEY?translate(param):(int)(param&255);
  if(c>=0) {pending_key=c;has_key=true;resume();}
 }
}
