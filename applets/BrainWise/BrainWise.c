#include "os3k.h"
#include "MathDefense.h"
#include "MathDefenseDisplay.h"
#include "PracticeMenu.h"

APPLET_HEADER_BEGIN
 APPLET_ID(0xA1B2)
 APPLET_NAME("BrainWise")
 APPLET_FLAGS(APPLET_FLAG_NEO_REQUIRED)
 APPLET_INFO("Math Defense - BetaWise")
 APPLET_VERSION(BETAWISE_VERSION_MAJOR,BETAWISE_VERSION_MINOR,BETAWISE_VERSION_REVISION)
 APPLET_LANGUAGE_EN_US
APPLET_HEADER_END

/* Public symbols also permit passive native-harness inspection. */
BWGame brain;
static BWView brain_view;
static uint32_t last_tick;
static bool focused;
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
static void rebuild_cache(void){
#if BW_DIALOG_CACHE
 size_t capacity;uint8_t *storage=BorrowForegroundStorage(&capacity);
 bw_game_cache(&brain,storage);
#endif
}
static void redraw(void){bw_view_draw(&brain_view,&brain,false);}
void ProcessMessage(Message_e message,uint32_t param,uint32_t *status){
 uint32_t now,width=0;FontHeader_t *small=0;*status=0;
 switch(message){
 case MSG_INIT:bw_game_init(&brain,1);bw_view_reset(&brain_view);break;
 case MSG_GET_ID:*status=0xA1B2;break;
 case MSG_SETFOCUS:
  focused=true;ClearScreen();SetCursorMode(CURSOR_MODE_HIDE);
  CallSysInt(0,SYS_INT_GET_LCD_WIDTH,&width);
  if(width!=BW_WIDTH){focused=false;PutString("BrainWise requires a Neo.");break;}
#if BW_SCREEN_SPRITES
  width=0;CallSysInt(0,SYS_INT_8000,&width);
  if(!width){focused=false;PutString("Screen sprites need Neo 3.15.");break;}
#endif
  CallSysInt(0,SYS_INT_GET_SMALL_FONT_PTR,&small);bw_practice_font(small);
  rebuild_cache();bw_view_reset(&brain_view);last_tick=GetUptimeMilliseconds();
  if(!brain.hits&&brain.mode==BW_MENU)brain.random=last_tick?last_tick:1;
  redraw();break;
 case MSG_KILLFOCUS:focused=false;bw_game_pause(&brain);bw_game_cache(&brain,0);break;
 case MSG_REFRESH:if(focused){rebuild_cache();bw_view_draw(&brain_view,&brain,true);}break;
 case MSG_IDLE:
  if(!focused||brain.mode!=BW_PLAY)break;
  now=GetUptimeMilliseconds();bw_game_tick(&brain,now-last_tick);last_tick=now;
  redraw();break;
 case MSG_KEY:
  if(!focused)break;
  if(param&KEY_MOD_KEY_UP)break;
  now=GetUptimeMilliseconds();bw_game_tick(&brain,now-last_tick);last_tick=now;
  if((param&0xff)==KEY_UP||(param&0xff)==KEY_DOWN){
   bw_practice_move(&brain,(param&0xff)==KEY_UP?-1:1);
  }else if((param&0xff)==KEY_LEFT)bw_game_arrow(&brain,-1);
  else if((param&0xff)==KEY_RIGHT)bw_game_arrow(&brain,1);
  else if((param&0xff)==KEY_ESC)bw_game_char(&brain,27);
  else if((param&0xff)==KEY_BACKSPACE)bw_game_char(&brain,'\b');
  else break;
  last_tick=GetUptimeMilliseconds();redraw();break;
 case MSG_CHAR:
  if(!focused)break;
  now=GetUptimeMilliseconds();bw_game_tick(&brain,now-last_tick);last_tick=now;
  bw_game_char(&brain,(char)param);last_tick=GetUptimeMilliseconds();redraw();break;
 default:break;
 }
}
