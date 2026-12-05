/* Host-only LCD model. Production has no full-screen RAM allocation. */
#include "MathDefenseDisplay.h"
#include <assert.h>
#include <string.h>
uint8_t test_panel[BW_WIDTH*8];
uint32_t test_blits,test_clears,test_pixels;
void bw_lcd_bitmap(unsigned x,unsigned y,unsigned w,unsigned h,const uint8_t *bits){
 unsigned xx,yy;
 assert(w&&h&&x+w<=BW_WIDTH&&y+h<=BW_HEIGHT);
 ++test_blits;test_pixels+=w*h;
 for(yy=0;yy<h;++yy)for(xx=0;xx<w;++xx){
  unsigned dst=((y+yy)/8)*BW_WIDTH+x+xx;uint8_t bit=1u<<((y+yy)&7);
  if(bits[(yy/8)*w+xx]&(1u<<(yy&7)))test_panel[dst]|=bit;
  else test_panel[dst]&=~bit;
 }
}
void bw_lcd_clear(unsigned x,unsigned y,unsigned w,unsigned h){
 uint8_t zero[BW_WIDTH]={0};
 ++test_clears;
 while(h){unsigned rows=h>8?8:h;bw_lcd_bitmap(x,y,w,rows,zero);y+=rows;h-=rows;}
}
void bw_lcd_capture(unsigned x,unsigned y,unsigned w,unsigned h,uint8_t *bits){
 unsigned xx,yy;
 assert(w&&h&&x+w<=BW_WIDTH&&y+h<=BW_HEIGHT);
 memset(bits,0,w*((h+7)/8));
 for(yy=0;yy<h;++yy)for(xx=0;xx<w;++xx)
  if(test_panel[((y+yy)/8)*BW_WIDTH+x+xx]&(1u<<((y+yy)&7)))bits[(yy/8)*w+xx]|=1u<<(yy&7);
}
