/* Test-only packaged-app benchmark; excluded from normal release builds. */
#include "MathDefenseDisplay.h"
#include <string.h>
BWGame bench_game;
static BWView bench_view;
#define MARKER (*(volatile uint16_t *)0x3f100)
#define ITERATION (*(volatile uint16_t *)0x3f104)
void bw_benchmark(unsigned scenario,unsigned repeats){
 static const char *const expressions[3][4]={
  {"7*8","12+9","99-37","8*9"},
  {"8/10*20","3/4*8","1/3*9",""},
  {"2^(3^2)","(2^3)^2","3^4",""}
 };
 unsigned kind=scenario/2,step=scenario%2+1,i,n;
 BWMath math;
 bw_game_init(&bench_game,1);bw_view_reset(&bench_view);
 bench_game.mode=BW_PLAY;bench_game.lives=3;bench_game.lanes=kind?3:4;
 for(i=0;i<bench_game.lanes;++i){
  BWEnemy *e=&bench_game.enemies[i];uint32_t answer;
  strcpy(e->expression,expressions[kind][i]);
  if(!bw_parse(&math,e->expression)||!bw_answer(&math,&answer)){MARKER=0xffff;return;}
  e->width=math.nodes[math.root].width;e->height=math.nodes[math.root].ascent+math.nodes[math.root].descent;
  bw_uint(e->answer,answer);e->x=BW_WIDTH-e->width-1;e->active=1;
#if BW_CACHE_BITMAPS
  {BWCanvas c;bw_canvas(&c,e->bitmap,e->width,e->height,0,0);bw_clear(&c);bw_math_draw(&math,&c,0,0);}
#endif
 }
 bw_view_draw(&bench_view,&bench_game,true);
 for(n=0;n<repeats;++n){
  for(i=0;i<bench_game.lanes;++i)bench_game.enemies[i].x-=step;
  ITERATION=n;MARKER=0x10;
  bw_view_draw(&bench_view,&bench_game,false);
  MARKER=0x11;
 }
 MARKER=2;
}
