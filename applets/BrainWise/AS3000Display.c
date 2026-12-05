#include "os3k.h"
#include "AS3000Display.h"
#include "PracticeMenu.h"
#include <string.h>

/* Last rendered text lives in the unused tail of the borrowed workspace. */
static char *previous;
void bw_as_bind(uint8_t *storage){previous=(char *)storage;if(previous)memset(previous,0xff,160);}
static void put(char *row,unsigned x,const char *text){
 while(*text&&x<39)row[x++]=*text++;
}
static unsigned number(char *row,unsigned x,uint32_t n){
 char text[12];bw_uint(text,n);put(row,x,text);return x+strlen(text);
}
void bw_as_draw(const BWGame *g,const BWHunt *h){
 char rows[4][40],text[40];unsigned i,x;
 memset(rows,' ',sizeof(rows));
 if(g->mode==BW_MENU){
  put(rows[0],0,g->menu_row==BW_MENU_GAME?">Game: ":" Game: ");
  put(rows[0],7,g->activity==BW_ACTIVITY_HUNT?"Number Hunt":"Math Defense");
  put(rows[1],0,g->menu_row==BW_MENU_TOPIC?">Practice: ":" Practice: ");put(rows[1],11,bw_topics[g->topic]);
  put(rows[2],0,g->menu_row==BW_MENU_LEVEL?">Level: ":" Level: ");
  put(rows[2],8,g->difficulty==0?"Starter":g->difficulty==1?"Standard":"Challenge");
  put(rows[3],0,g->menu_row==BW_MENU_START?">Start: Enter":"Arrows:choose Tab:field Enter:start");
 }else{
  if(g->activity==BW_ACTIVITY_HUNT){
   put(rows[0],0,"Find:");x=number(rows[0],5,h->target);
   put(rows[0],x," HP:");x=number(rows[0],x+4,g->lives);put(rows[0],x," Pts:");number(rows[0],x+5,g->score);
   for(i=0;i<BW_HUNT_CELLS;++i){
    unsigned row=1+i/BW_HUNT_COLS,col=(i%BW_HUNT_COLS)*10;
    rows[row][col]=i==h->cursor?'[':' ';
    if(!(h->eaten&(1UL<<i)))put(rows[row],col+1,h->cells[i].expression);
    rows[row][col+8]=i==h->cursor?']':' ';
   }
  }else{
   put(rows[0],0,"BrainWise HP:");x=number(rows[0],13,g->lives);
   put(rows[0],x," Pts:");x=number(rows[0],x+5,g->score);
   put(rows[0],x," Ans:");put(rows[0],x+5,g->lock?"WAIT":g->input[0]?g->input:"_");
   for(i=0;i<g->lanes;++i){
    const BWEnemy *e=&g->enemies[i];rows[i+1][0]='>';
    if(e->active){
     unsigned length=strlen(e->expression);
     x=2+(e->x>60?e->x-60:0)*(37-length)/204;
     if(g->beam_ms&&g->beam_lane==i)for(unsigned j=1;j<x;++j)rows[i+1][j]='-';
     put(rows[i+1],x,e->expression);
    }
   }
  }
  if(g->mode==BW_PAUSE||g->mode==BW_OVER){
   memset(rows[1],' ',120);
   put(rows[1],0,g->mode==BW_PAUSE?"Paused - Space resumes":"Game over - Enter retries");
   put(rows[2],0,"Escape: practice menu");
  }
 }
 for(i=0;i<4;++i)if(memcmp(previous+40*i,rows[i],40)){
  ClearRowCols(i+1,1,40);SetCursor(i+1,1,CURSOR_MODE_HIDE);
  memcpy(text,rows[i],39);text[39]=0;PutStringRaw(text);
  memcpy(previous+40*i,rows[i],40);
 }
 SetCursorMode(CURSOR_MODE_HIDE);
}
