#include "PracticeMenu.h"
#include <string.h>

static const FontHeader_t *menu_font;
void bw_practice_font(const FontHeader_t *font){
 menu_font=font&&font->height==9&&font->max_width<=16?font:0;
}
static unsigned bounded(unsigned value,int direction,unsigned count){
 if(direction<0)return value?value-1:0;
 return value+1<count?value+1:value;
}
void bw_practice_move(BWGame *g,int direction){
 if(g->mode!=BW_MENU)return;
 if(g->menu_row==BW_MENU_TOPIC)g->topic=bounded(g->topic,direction,BW_TOPICS);
 else if(g->menu_row==BW_MENU_LEVEL)g->difficulty=bounded(g->difficulty,direction,3);
 else if(g->menu_row==BW_MENU_GAME)g->activity=bounded(g->activity,direction,BW_ACTIVITY_COUNT);
}
void bw_practice_tab(BWGame *g){if(g->mode==BW_MENU)g->menu_row=(g->menu_row+1)%BW_MENU_ROWS;}
static void text(BWCanvas *c,int x,int y,int limit,const char *s){
 if(!menu_font){bw_ui_text(c,x,y+1,s);return;}
 while(*s){
  unsigned ch=(uint8_t)*s++,w=menu_font->width_table?menu_font->width_table[ch]:menu_font->max_width;
  unsigned offset=menu_font->offset_table?menu_font->offset_table[ch]:ch*menu_font->max_bytes;
  if(x+(int)w>limit)break;
  bw_bitmap(c,x,y,w,menu_font->height,menu_font->bitmap_data+offset);x+=w;
 }
}
static void arrow(BWCanvas *c,int x,int y,bool right){
 unsigned column,dy;
 for(column=0;column<4;++column){
  unsigned radius=right?3-column:column;
  for(dy=0;dy<radius*2+1;++dy)bw_pixel(c,x+column,y+3-radius+dy);
 }
}
static const char *suffix(unsigned topic){
 switch(topic){
 case BW_ADD:return " (+)";case BW_SUB:return " (-)";
 case BW_MULT:return " (x)";case BW_DIV:return " (/)";
 case BW_FRACTIONS:return " (1/2)";case BW_POWERS:return " (2^3)";
 default:return " (+-x/)";
 }
}
static void preview(BWCanvas *c,unsigned topic){
 text(c,183,14,260,"Practice");
 switch(topic){
 case BW_ADD:bw_text(c,209,28,"+",2);break;
 case BW_SUB:bw_text(c,209,28,"-",2);break;
 case BW_MULT:bw_text(c,209,28,"*",2);break;
 case BW_DIV:
  bw_line(c,207,34,14);bw_line(c,207,35,14);
  bw_line(c,213,27,2);bw_line(c,213,28,2);
  bw_line(c,213,41,2);bw_line(c,213,42,2);break;
 case BW_FRACTIONS:
  bw_glyph(c,212,26,'1',0);bw_line(c,207,35,15);bw_glyph(c,212,38,'2',0);break;
 case BW_POWERS:
  bw_text(c,205,30,"2",2);bw_glyph(c,217,24,'3',0);break;
 default:bw_text(c,201,28,"+",2);bw_text(c,217,28,"*",2);break;
 }
}
void bw_practice_menu(const BWGame *g,BWCanvas *c){
 unsigned i,first=g->topic>=4?g->topic-3:0;
 text(c,4,1,96,"BrainWise");text(c,101,1,128,"Game");
 bw_rect(c,130,0,130,12);text(c,146,1,253,g->activity==BW_ACTIVITY_HUNT?"Number Hunt":"Defense");
 if(g->activity)arrow(c,135,3,false);
 if(g->activity+1<BW_ACTIVITY_COUNT)arrow(c,251,3,true);
 if(g->menu_row==BW_MENU_GAME)bw_invert(c,130,0,130,12);
 for(i=0;i<4&&first+i<BW_TOPICS;++i){
  char label[32];unsigned topic=first+i;int y=13+9*i;
  strcpy(label,bw_topics[topic]);strcat(label,suffix(topic));
  text(c,6,y,164,label);
  if(topic==g->topic){
   if(g->menu_row==BW_MENU_TOPIC)bw_invert(c,2,y,164,9);
   else bw_line(c,3,y+8,160);
  }
 }
 for(i=13;i<49;++i)bw_pixel(c,171,i);
 preview(c,g->topic);
 text(c,5,52,48,"Level");bw_rect(c,50,51,141,13);
 if(g->difficulty)arrow(c,56,54,false);
 text(c,70,52,174,g->difficulty==0?"Starter":g->difficulty==1?"Standard":"Challenge");
 if(g->difficulty<2)arrow(c,180,54,true);
 if(g->menu_row==BW_MENU_LEVEL)bw_invert(c,50,51,141,13);
 bw_rect(c,204,51,56,13);text(c,217,52,257,"Start");
 if(g->menu_row==BW_MENU_START)bw_invert(c,204,51,56,13);
}
