#include "NumberHunt.h"
#include "MathDefenseDisplay.h"
#include <string.h>

static uint32_t next_seed(uint32_t seed){
 seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;return seed?seed:1;
}
void bw_hunt_cache(BWHunt *h,const BWGame *g,uint8_t *storage){
 unsigned i;BWGame generator=*g;
 h->cells=(BWHuntCell *)storage;if(!storage||!h->seed)return;
 generator.random=h->seed;generator.lanes=3;
 for(i=0;i<BW_HUNT_CELLS;++i){
  BWEnemy e={0};BWHuntCell *cell=&h->cells[i];unsigned attempt;
  /* Retry deterministic candidates until the expression fits one grid cell. */
  for(attempt=0;attempt<256;++attempt){if(!bw_generate(&generator,&e))continue;
   if(e.width<=33&&e.height<=19&&strlen(e.expression)<sizeof(cell->expression)&&
      (!BW_AS3000||strlen(e.expression)<=7))break;
  }
  if(attempt==256){
   static const char examples[][8]={"2+2","3-1","2*2","4/2","2/2","2^2","2+2"};
   BWMath math;uint32_t answer;
   strcpy(e.expression,examples[g->topic]);bw_parse(&math,e.expression);bw_answer(&math,&answer);
   bw_uint(e.answer,answer);e.width=math.nodes[math.root].width;
   e.height=math.nodes[math.root].ascent+math.nodes[math.root].descent;
  }
  strcpy(cell->expression,e.expression);cell->answer=0;
  for(const char *p=e.answer;*p;++p)cell->answer=cell->answer*10+*p-'0';
  cell->width=e.width;cell->height=e.height;
 }
 h->target=h->cells[(h->seed>>8)%BW_HUNT_CELLS].answer;
}
static void new_board(BWHunt *h,BWGame *g){
 uint8_t *storage=(uint8_t *)h->cells;
 h->seed=g->random?g->random:1;g->random=next_seed(h->seed);
 h->eaten=0;h->cursor=0;++h->round;bw_hunt_cache(h,g,storage);
}
void bw_hunt_start(BWHunt *h,BWGame *g,uint8_t *storage){
 memset(h,0,sizeof(*h));h->cells=(BWHuntCell *)storage;
 g->mode=BW_PLAY;g->lives=3;g->score=g->hits=g->misses=0;
 g->lock=g->elapsed=g->motion=g->spawn=0;g->beam_ms=0;
 g->input[0]=0;g->input_length=0;
 for(unsigned i=0;i<BW_MAX_ENEMIES;++i)g->enemies[i].active=0;
 new_board(h,g);
}
void bw_hunt_move(BWHunt *h,const BWGame *g,int dx,int dy){
 int x=h->cursor%BW_HUNT_COLS,y=h->cursor/BW_HUNT_COLS;
 if(g->mode!=BW_PLAY)return;
 x+=dx;y+=dy;
 if(x>=0&&x<BW_HUNT_COLS&&y>=0&&y<BW_HUNT_ROWS)h->cursor=y*BW_HUNT_COLS+x;
}
void bw_hunt_collect(BWHunt *h,BWGame *g){
 unsigned i;
 if(g->mode!=BW_PLAY||(h->eaten&(1UL<<h->cursor)))return;
 if(h->cells[h->cursor].answer!=h->target){
  ++g->misses;if(!--g->lives)g->mode=BW_OVER;return;
 }
 h->eaten|=1UL<<h->cursor;++g->hits;g->score+=10*(g->difficulty+1);
 for(i=0;i<BW_HUNT_CELLS;++i)
  if(!(h->eaten&(1UL<<i))&&h->cells[i].answer==h->target)return;
 new_board(h,g);
}
void bw_hunt_render(const BWHunt *h,const BWGame *g,BWCanvas *c){
 char number[12];unsigned i;BWMath math;
 bw_clear(c);bw_ui_text(c,1,1,"BrainWise");
 for(i=0;i<64;++i)bw_pixel(c,53,i);
 for(i=0;i<g->lives;++i)bw_heart(c,4+16*i,14);
 bw_small_text(c,1,27,"Points:");bw_uint(number,g->score);bw_ui_text(c,1,35,number);
 bw_ui_text(c,1,45,"Find:");bw_uint(number,h->target);bw_ui_text(c,3,55,number);
 for(i=0;i<BW_HUNT_CELLS;++i){
  int x=54+(i%BW_HUNT_COLS)*35,y=(i/BW_HUNT_COLS)*21;
  const BWHuntCell *cell=&h->cells[i];
  if(x+35<=c->x||x>=c->x+c->width||y+21<=c->y||y>=c->y+c->height)continue;
  bw_rect(c,x,y,35,21);
  if(!(h->eaten&(1UL<<i))&&bw_math_layout(&math,cell->expression))
   bw_math_draw(&math,c,x+(35-cell->width)/2,y+(21-cell->height)/2);
  if(i==h->cursor)bw_invert(c,x+1,y+1,33,19);
 }
 if(g->mode==BW_PAUSE||g->mode==BW_OVER){
  bw_erase(c,76,14,181,37);bw_rect(c,76,14,181,37);
  bw_ui_text(c,82,18,g->mode==BW_PAUSE?"PAUSED":"BASE LOST");
  bw_ui_text(c,82,30,g->mode==BW_PAUSE?"SPACE RESUME":"ENTER RETRY");
  bw_ui_text(c,82,41,"ESC PRACTICE MENU");
 }
}
void bw_hunt_draw(const BWHunt *h,const BWGame *g){
 uint8_t band[BW_WIDTH];BWCanvas canvas;
 for(unsigned y=0;y<64;y+=8){
  bw_canvas(&canvas,band,BW_WIDTH,8,0,y);bw_hunt_render(h,g,&canvas);
  bw_lcd_bitmap(0,y,BW_WIDTH,8,band);
 }
}
