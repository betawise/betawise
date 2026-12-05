#include "MathDefenseDisplay.h"
#include <string.h>

/* Full refreshes and UI changes use a single <=264-byte band on the stack.
 * During play sprites go straight from their spawn-time cache to the ROM. */
static void paint(const BWGame *g,unsigned x,unsigned y,unsigned w,unsigned h) {
 uint8_t band[BW_WIDTH];
 BWCanvas canvas;
 unsigned end=y+h,rows;
 while(y<end){
  rows=end-y>8?8:end-y;
  bw_canvas(&canvas,band,w,rows,x,y);
  bw_game_render(g,&canvas);
  bw_lcd_bitmap(x,y,w,rows,band);
  y+=rows;
 }
}

static BWBox box(const BWGame *g,unsigned i) {
 const BWEnemy *e=&g->enemies[i];
 BWBox b={0};
 if(i<g->lanes&&e->active){
  b.x=e->x;b.y=i*(64/g->lanes)+(64/g->lanes-e->height)/2;
  b.width=e->width;b.height=e->height;b.active=1;
 }
 return b;
}

static void remember(BWView *v,const BWGame *g) {
 unsigned i;
 for(i=0;i<BW_MAX_ENEMIES;++i)v->previous[i]=box(g,i);
 v->score=g->score;memcpy(v->input,g->input,sizeof(v->input));
 v->mode=g->mode;v->lanes=g->lanes;v->lives=g->lives;v->locked=g->lock!=0;
 v->beam_active=g->beam_ms!=0;v->beam_lane=g->beam_lane;v->beam_x=bw_beam_end(g);
 v->initialized=1;
}

void bw_view_reset(BWView *v){memset(v,0,sizeof(*v));}

static void draw_beam(const BWGame *g,unsigned h) {
 /* Keep this scratch array out of the caller's frame: it is never live
  * alongside paint()'s band or bw_lcd_clear()'s erasure scratch. */
 uint8_t beam[BW_WIDTH];unsigned w=bw_beam_end(g)-BW_SIDEBAR-6;
 memset(beam,1,w);bw_lcd_bitmap(BW_SIDEBAR+6,g->beam_lane*h+h/2,w,1,beam);
}
#if !BW_SCREEN_SPRITES
static void draw_enemy(const BWEnemy *e,BWBox next){
#if BW_CACHE_BITMAPS || BW_DIALOG_CACHE
 bw_lcd_bitmap(next.x,next.y,next.width,next.height,e->bitmap);
#else
 uint8_t bitmap[BW_ENEMY_BYTES];
 if(bw_enemy_render(e,bitmap))bw_lcd_bitmap(next.x,next.y,next.width,next.height,bitmap);
#endif
}
#endif

static bool moved(BWBox a,BWBox b) {
 return a.x!=b.x||a.y!=b.y||a.width!=b.width||a.height!=b.height;
}
#if BW_SCREEN_SPRITES
static void move_from_screen(const BWEnemy *e,BWBox old,BWBox next){
 uint8_t bitmap[BW_ENEMY_BYTES];
 if(next.active){
  if(old.active&&old.y==next.y&&old.width==next.width&&old.height==next.height&&next.x<=old.x)
   bw_lcd_capture(old.x,old.y,old.width,old.height,bitmap);
  else if(!bw_enemy_render(e,bitmap))return;
 }
 if(old.active&&(!next.active||moved(old,next))){
  if(next.active&&old.y==next.y&&old.width==next.width&&old.height==next.height&&next.x<old.x&&old.x-next.x<old.width)
   bw_lcd_clear(next.x+next.width,old.y,old.x-next.x,old.height);
  else bw_lcd_clear(old.x,old.y,old.width,old.height);
 }
 if(next.active)bw_lcd_bitmap(next.x,next.y,next.width,next.height,bitmap);
}
#endif

void bw_view_draw(BWView *v,const BWGame *g,bool force) {
 unsigned i,h;
 bool changed;
 if(force||!v->initialized||v->mode!=g->mode||v->lanes!=g->lanes||g->mode==BW_MENU){
  paint(g,0,0,BW_WIDTH,BW_HEIGHT);remember(v,g);return;
 }
 if(g->mode!=BW_PLAY)return;
 h=64/g->lanes;
 changed=v->beam_active!=(g->beam_ms!=0)||
  (v->beam_active&&(v->beam_lane!=g->beam_lane||v->beam_x!=bw_beam_end(g)));
 for(i=0;i<BW_MAX_ENEMIES;++i){
  BWBox next=box(g,i);
  if(v->previous[i].active!=next.active||moved(v->previous[i],next))changed=true;
 }
 if(changed){
  /* Simple layer order on every animation update: erase changed regions,
   * redraw all active sprites, then restore the beam above them. */
  if(v->beam_active)
   bw_lcd_clear(BW_SIDEBAR+6,v->beam_lane*h+h/2,v->beam_x-BW_SIDEBAR-6,1);
#if BW_SCREEN_SPRITES
  /* The old beam stopped before the old sprite, so this capture contains
   * only sprite pixels. Capture before erasing its exposed trailing strip. */
  for(i=0;i<BW_MAX_ENEMIES;++i)
   move_from_screen(&g->enemies[i],v->previous[i],box(g,i));
#else
  for(i=0;i<BW_MAX_ENEMIES;++i){
   BWBox old=v->previous[i],next=box(g,i);
   if(!old.active||(!moved(old,next)&&next.active))continue;
   if(next.active&&old.y==next.y&&old.width==next.width&&old.height==next.height&&
      next.x<old.x&&old.x-next.x<old.width)
    bw_lcd_clear(next.x+next.width,old.y,old.x-next.x,old.height);
   else bw_lcd_clear(old.x,old.y,old.width,old.height);
  }
  for(i=0;i<g->lanes;++i)if(g->enemies[i].active){
   BWBox next=box(g,i);
   draw_enemy(&g->enemies[i],next);
  }
#endif
  if(g->beam_ms)draw_beam(g,h);
 }
 if(g->lives!=v->lives)paint(g,0,14,52,7);
 if(g->score!=v->score)paint(g,0,35,52,7);
 if((g->lock!=0)!=v->locked||memcmp(g->input,v->input,sizeof(v->input)))
  paint(g,0,53,52,11);
 remember(v,g);
}
