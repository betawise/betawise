#include "os3k.h"
#include "MathDefense.h"
#include "MathDefenseDisplay.h"
#include "PracticeMenu.h"
#include "NumberHunt.h"
#if BW_AS3000
#include "AS3000Display.h"
#endif

APPLET_HEADER_BEGIN
 APPLET_ID(0xA1B2)
 APPLET_NAME("BrainWise")
#if !BW_AS3000
 APPLET_FLAGS(APPLET_FLAG_NEO_REQUIRED)
#endif
 APPLET_INFO("Math Defense - BetaWise")
 APPLET_VERSION(BETAWISE_VERSION_MAJOR,BETAWISE_VERSION_MINOR,BETAWISE_VERSION_REVISION)
 APPLET_LANGUAGE_EN_US
APPLET_HEADER_END

/* Public symbols also permit passive native-harness inspection. */
BWGame brain;
BWHunt hunt;
static BWView brain_view;
static uint32_t last_tick;
static bool focused;
#if BW_AS3000
static bool saved_sleep,sleep_blocked;
static void maintain_sleep(void){
 bool awake=focused&&brain.mode==BW_PLAY&&brain.activity==BW_ACTIVITY_DEFENSE;
 if(awake&&!sleep_blocked){saved_sleep=IsIdleSleepEnabled();SetIdleSleepEnabled(false);sleep_blocked=true;}
 else if(!awake&&sleep_blocked){SetIdleSleepEnabled(saved_sleep);sleep_blocked=false;}
}
#endif
void bw_lcd_bitmap(unsigned x,unsigned y,unsigned w,unsigned h,const uint8_t *bits){
 DrawBitmap(x,y,w,h,bits);
}
void bw_lcd_capture(unsigned x,unsigned y,unsigned w,unsigned h,uint8_t *bits){
 RasterOp(x,y,w,h,bits,ROP_CAPTURE);
}
void bw_lcd_clear(unsigned x,unsigned y,unsigned w,unsigned h){
 uint8_t blank[BW_WIDTH]={0};
 while(h){unsigned rows=h>8?8:h;DrawBitmap(x,y,w,rows,blank);y+=rows;h-=rows;}
}
static uint8_t *workspace(void){size_t capacity;return BorrowForegroundStorage(&capacity);}
static void rebuild_cache(void){
#if BW_AS3000
 uint8_t *storage=workspace();bw_as_bind(storage+736);
 if(brain.activity==BW_ACTIVITY_HUNT)bw_hunt_cache(&hunt,&brain,storage);
#else
 if(brain.activity==BW_ACTIVITY_HUNT)bw_hunt_cache(&hunt,&brain,workspace());
#if BW_DIALOG_CACHE
 else bw_game_cache(&brain,workspace());
#endif
#endif
}
static void redraw(void){
#if BW_AS3000
 maintain_sleep();brain_view.initialized=0;bw_as_draw(&brain,&hunt);brain_view.initialized=1;
#else
 if(brain.activity==BW_ACTIVITY_HUNT&&brain.mode!=BW_MENU)bw_hunt_draw(&hunt,&brain);
 else bw_view_draw(&brain_view,&brain,false);
#endif
}
static void character(char ch){
 if(brain.activity!=BW_ACTIVITY_HUNT){
  if(brain.mode==BW_MENU&&(ch=='\r'||ch=='\n'||(ch==' '&&brain.menu_row==BW_MENU_START)))rebuild_cache();
  bw_game_char(&brain,ch);return;
 }
 if((brain.mode==BW_MENU&&(ch=='\r'||ch=='\n'||(ch==' '&&brain.menu_row==BW_MENU_START)))||
    (brain.mode==BW_OVER&&(ch=='\r'||ch=='\n'))){
  bw_game_cache(&brain,0);bw_hunt_start(&hunt,&brain,workspace());return;
 }
 if(brain.mode==BW_PLAY){
  if(ch==' '||ch=='\r'||ch=='\n')bw_hunt_collect(&hunt,&brain);
  else if(ch==27)bw_game_pause(&brain);
 }else bw_game_char(&brain,ch);
}
static void tick(uint32_t elapsed){
#if BW_AS3000
 brain_view.initialized=0;
#endif
 if(brain.activity==BW_ACTIVITY_DEFENSE)bw_game_tick(&brain,elapsed);
}
void ProcessMessage(Message_e message,uint32_t param,uint32_t *status){
 uint32_t now;
#if !BW_AS3000
 uint32_t width=0;FontHeader_t *small=0;
#endif
 *status=0;
 switch(message){
 case MSG_INIT:bw_game_init(&brain,1);bw_view_reset(&brain_view);break;
 case MSG_GET_ID:*status=0xA1B2;break;
 case MSG_SETFOCUS:
  focused=true;ClearScreen();SetCursorMode(CURSOR_MODE_HIDE);
#if !BW_AS3000
  CallSysInt(0,SYS_INT_GET_LCD_WIDTH,&width);
  if(width!=BW_WIDTH){focused=false;PutString("BrainWise requires a Neo.");break;}
#if BW_SCREEN_SPRITES
  width=0;CallSysInt(0,SYS_INT_8000,&width);
  if(!width){focused=false;PutString("Screen sprites need Neo 3.15.");break;}
#endif
  CallSysInt(0,SYS_INT_GET_SMALL_FONT_PTR,&small);bw_practice_font(small);
#endif
  rebuild_cache();bw_view_reset(&brain_view);last_tick=GetUptimeMilliseconds();
  if(!brain.hits&&brain.mode==BW_MENU)brain.random=last_tick?last_tick:1;
  redraw();break;
 case MSG_KILLFOCUS:
#if BW_AS3000
 bw_as_bind(0);
#endif
 focused=false;
#if BW_AS3000
 maintain_sleep();
#endif
 bw_game_pause(&brain);bw_game_cache(&brain,0);hunt.cells=0;break;
 case MSG_REFRESH:if(focused){rebuild_cache();bw_view_reset(&brain_view);redraw();}break;
 case MSG_IDLE:
  if(!focused||brain.mode!=BW_PLAY||brain.activity==BW_ACTIVITY_HUNT)break;
  now=GetUptimeMilliseconds();tick(now-last_tick);last_tick=now;
  redraw();break;
 case MSG_KEY:
  if(!focused)break;
  if(param&KEY_MOD_KEY_UP)break;
  now=GetUptimeMilliseconds();tick(now-last_tick);last_tick=now;
  if(brain.activity==BW_ACTIVITY_HUNT&&brain.mode==BW_PLAY&&
     ((param&0xff)==KEY_UP||(param&0xff)==KEY_DOWN||(param&0xff)==KEY_LEFT||(param&0xff)==KEY_RIGHT)){
   bw_hunt_move(&hunt,&brain,(param&0xff)==KEY_LEFT?-1:(param&0xff)==KEY_RIGHT?1:0,
                (param&0xff)==KEY_UP?-1:(param&0xff)==KEY_DOWN?1:0);
  }else if((param&0xff)==KEY_UP||(param&0xff)==KEY_DOWN){
   bw_practice_move(&brain,(param&0xff)==KEY_UP?-1:1);
  }else if((param&0xff)==KEY_LEFT)bw_game_arrow(&brain,-1);
  else if((param&0xff)==KEY_RIGHT)bw_game_arrow(&brain,1);
  else if((param&0xff)==KEY_ESC)character(27);
  else if((param&0xff)==KEY_BACKSPACE)character('\b');
  else break;
  last_tick=GetUptimeMilliseconds();redraw();break;
 case MSG_CHAR:
  if(!focused)break;
  now=GetUptimeMilliseconds();tick(now-last_tick);last_tick=now;
  character((char)param);last_tick=GetUptimeMilliseconds();redraw();break;
 default:break;
 }
}
