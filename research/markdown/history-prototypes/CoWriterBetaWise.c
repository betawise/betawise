/* AlphaWord companion for the verified Neo 3.15 / AlphaWord Plus image.
 * Original BetaWise code is public domain. No heap or document-sized scratch. */
#include "os3k.h"
#include <string.h>

APPLET_HEADER_BEGIN
 APPLET_ID(0xA101)
 APPLET_NAME("CoWriter BetaWise")
#if BW_FUZZ
 APPLET_INFO("TEST ONLY: plain editor fuzz driver; do not install")
#else
 APPLET_INFO("Visible Markdown, smart punctuation and native editing")
#endif
 APPLET_FLAGS(APPLET_FLAG_HIDDEN)
#if BW_FUZZ
 APPLET_VERSION(0,0,"t")
#else
 APPLET_VERSION(0,2,"e")
#endif
 APPLET_LANGUAGE_EN_US
APPLET_HEADER_END

struct Control {uint8_t state,action;uint32_t length;const uint8_t* text;};
_Static_assert(sizeof(struct Control)==10,"CoWriter companion record ABI");
/* Read-only diagnostics used by the deterministic regression harness. */
volatile struct {
 uint32_t magic,serial,command,done,error,keys,chars,hotkeys,preview,alpha,editor;
 uint32_t length,caret,gap_start,gap_end,caret_flags,viewport,source_length;
 uint32_t before_length,before_caret,before_gap_start,before_gap_end,selected;
 uint8_t source[256];
 uint32_t clip_length;uint8_t clip[128];uint32_t clipboard_format;
} g_probe;
volatile struct {uint32_t events,rewrites,fastpath,decoded,parsed,message,param;uint16_t phase,reserved;} g_perf;
volatile uint32_t g_seed_length;
#if BW_PROFILE
volatile uint16_t g_work_phase;
#define WORK(n) (g_work_phase=(n))
#else
#define WORK(n) ((void)0)
#endif
static TextEditor_t* ed;
static uint8_t smart_quotes=1,smart_dashes=1;

static int locate(void){
 uint32_t index=AppletFindById(0xa000),base;const uint8_t* header;
 if(!index)return 0;
 /* Fail closed for different AlphaWord images rather than assuming their A5 layout. */
 header=*(const uint8_t**)(0xe0a+4*index);
 if(!header||*(const uint32_t*)(header+4)!=106684||*(const uint32_t*)(header+148)!=0x48e73f3a)return 0;
 base=*(volatile uint32_t*)(0x355e + 4*index);
 if(base<0x1000||base+3472>=0x80000)return 0;
 ed=(TextEditor_t*)(base+0x12);g_probe.alpha=base;g_probe.editor=(uint32_t)ed;
 return ed->file_id!=0;
}
#include "Markdown.inc"

#if BW_FUZZ
uint32_t FuzzTestBatch(const uint8_t*,uint32_t);
#endif
void ProcessMessage(Message_e message,uint32_t param,uint32_t* status){
 unbind_view();
#if BW_FUZZ
 if((uint32_t)message==0x10000f0){const uint8_t* p=(const uint8_t*)param;*status=FuzzTestBatch(p+4,*(const uint32_t*)p);return;}
#endif
 struct Control* control=(struct Control*)status;
 if(message==MSG_INIT){g_probe.magic=0x4d445052;g_probe.command=10;return;}
 if(message<0x1000000||message>0x1000005){*status=0;return;}
 control->state=message==0x1000004?0:1;control->action=1;control->length=0;control->text=0;
 ++g_probe.serial;g_probe.command=10; /* Markers are always visible. */
 if(message==0x1000004)return; /* State query, not focus loss. */
 if(message==0x1000002){live_file=0;return;}
 if(message==0x1000000){
  WORK(40);
  if(locate()){
#if BW_HISTORY
   /* Owned files already carry their derived face controls. Opening them does
    * not change source or invalidate that formatting. Rebuild local lexical
    * cache lazily, without reformatting the entire document on each switch. */
   HRoot root;g_probe.error=h_root(&root)==1?0:live_restyle();
#else
   g_probe.error=live_restyle();
#endif
   live_observe();control->action=3;
  }
  WORK(41);return;
 }
 if(message==0x1000001||message==0x1000003){
  adopt_plain=0;
  if(message==0x1000001)++g_probe.chars;else ++g_probe.keys;
  g_perf.message=message;g_perf.param=param;g_history_phase=1;
#if BW_HISTORY
  if(h_event(message,param,control)){g_history_phase=2;return;}
#endif
  live_event(message,param,control);
#if BW_HISTORY
  if(h_active){int e=h_finish();if(e)g_probe.error=e;}
#endif
  g_history_phase=2;
 }
}

#if BW_FUZZ
#include "FuzzTest.inc"
#endif
