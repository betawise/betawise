#include "MathDefense.h"
#include "PracticeMenu.h"
#include <string.h>
const char *const bw_topics[BW_TOPICS]={"Addition","Subtraction","Multiplication","Division","Fractions","Powers","Mixed"};
static uint32_t random_number(BWGame *g,unsigned n){
 uint32_t x=g->random;x^=x<<13;x^=x>>17;x^=x<<5;g->random=x;return x%n;
}
static void append(char *out,const char *s){while(*out)++out;while((*out++=*s++)){} }
static void number(char *out,uint32_t n){char s[12];bw_uint(s,n);append(out,s);}
static void binary(char *s,unsigned a,char op,unsigned b){
 char o[2]={op,0};s[0]=0;number(s,a);append(s,o);number(s,b);
}
bool bw_answers_conflict(const char *a,const char *b){
 while(*a&&*b){if(*a++!=*b++)return false;}return true;
}
bool bw_generate(BWGame *g,BWEnemy *e){
 BWMath m;uint32_t answer;unsigned a,b,d,q,t=g->topic,level=g->difficulty;
 if(t==BW_MIXED)t=random_number(g,6);
 a=1+random_number(g,level==0?9:level==1?12:99);
 b=1+random_number(g,level==0?9:level==1?12:99);
 switch(t){
 case BW_ADD:binary(e->expression,a,'+',b);break;
 case BW_SUB:binary(e->expression,a>b?a:b,'-',a>b?b:a);break;
 case BW_MULT:
  if(level==2){a=2+random_number(g,19);b=2+random_number(g,19);}
  binary(e->expression,a,'*',b);break;
 case BW_DIV:binary(e->expression,a*b,'/',b);break;
 case BW_FRACTIONS:
  d=2+random_number(g,level==0?3:level==1?7:11);q=1+random_number(g,level==0?5:9);
  if(level==0)binary(e->expression,q*d,'/',d);
  else if(level==1){
   a=1+random_number(g,d-1);binary(e->expression,a,'/',d);append(e->expression,"+");
   number(e->expression,q*d-a);append(e->expression,"/");number(e->expression,d);
  }else{
   a=1+random_number(g,d-1);binary(e->expression,a,'/',d);append(e->expression,"*");number(e->expression,d*q);
  }break;
 case BW_POWERS:
  a=2+random_number(g,level==0?4:5);b=2+random_number(g,level==0?2:3);
  if(level<2)binary(e->expression,a,'^',b);
  else if(random_number(g,2)){
   a=2+random_number(g,2);binary(e->expression,a,'^',2);append(e->expression,"^");number(e->expression,2);
  }else{
   e->expression[0]='(';e->expression[1]=0;number(e->expression,2+random_number(g,3));
   append(e->expression,"^2)^2");
  }break;
 default:return false;
 }
 if(!bw_parse(&m,e->expression)||!bw_answer(&m,&answer))return false;
 e->width=m.nodes[m.root].width;e->height=m.nodes[m.root].ascent+m.nodes[m.root].descent;
 if(e->width>BW_ENEMY_WIDTH||e->height>BW_ENEMY_HEIGHT||e->height>64/g->lanes-2)return false;
#if BW_CACHE_BITMAPS || BW_DIALOG_CACHE
#if BW_DIALOG_CACHE
 if(e->bitmap)
#endif
 {BWCanvas canvas;bw_canvas(&canvas,e->bitmap,e->width,e->height,0,0);
 bw_clear(&canvas);bw_math_draw(&m,&canvas,0,0);}
#endif
 bw_uint(e->answer,answer);return true;
}
bool bw_enemy_render(const BWEnemy *e,uint8_t *bits){
 BWMath math;BWCanvas canvas;
 if(!bw_math_layout(&math,e->expression))return false;
 bw_canvas(&canvas,bits,e->width,e->height,0,0);bw_clear(&canvas);
 bw_math_draw(&math,&canvas,0,0);return true;
}
void bw_game_cache(BWGame *g,uint8_t *storage){
#if BW_DIALOG_CACHE
 unsigned i;
 for(i=0;i<BW_MAX_ENEMIES;++i){
  BWEnemy *e=&g->enemies[i];e->bitmap=storage?storage+i*BW_ENEMY_BYTES:0;
  if(e->bitmap&&e->active)bw_enemy_render(e,e->bitmap);
 }
#else
 (void)g;(void)storage;
#endif
}
void bw_enemy_draw(const BWEnemy *e,BWCanvas *c,int x,int y){
#if BW_CACHE_BITMAPS || BW_DIALOG_CACHE
 bw_bitmap(c,x,y,e->width,e->height,e->bitmap);
#else
 BWMath math;
 if(x+e->width<=c->x||x>=c->x+c->width||y+e->height<=c->y||y>=c->y+c->height)return;
 if(bw_math_layout(&math,e->expression))bw_math_draw(&math,c,x,y);
#endif
}
unsigned bw_beam_end(const BWGame *g){
 unsigned end=g->beam_x;
 if(g->beam_lane<g->lanes&&g->enemies[g->beam_lane].active&&g->enemies[g->beam_lane].x<end)
  end=g->enemies[g->beam_lane].x;
 return end;
}
static bool spawn(BWGame *g,unsigned lane){
 BWEnemy candidate={0};unsigned attempt,j;bool conflict;
#if BW_DIALOG_CACHE
 candidate.bitmap=g->enemies[lane].bitmap;
#endif
 for(attempt=0;attempt<128;++attempt){
  if(!bw_generate(g,&candidate))continue;
  conflict=false;
  for(j=0;j<g->lanes;++j)if(g->enemies[j].active&&bw_answers_conflict(candidate.answer,g->enemies[j].answer))conflict=true;
  /* Do not turn a partially entered answer into a different auto-zap target. */
  if(g->input_length&&bw_answers_conflict(candidate.answer,g->input))conflict=true;
  if(conflict)continue;
  candidate.x=BW_WIDTH-candidate.width-1;candidate.active=1;g->enemies[lane]=candidate;return true;
 }
 return false; /* A crowded small answer domain retries later, never violates targeting. */
}
void bw_game_init(BWGame *g,uint32_t seed){
 memset(g,0,sizeof(*g));g->magic=BW_MAGIC;g->random=seed?seed:1;g->lanes=3;g->menu_row=BW_MENU_TOPIC;
}
void bw_game_start(BWGame *g){
 unsigned i;g->mode=BW_PLAY;g->lives=3;g->score=g->hits=g->misses=0;
 g->elapsed=g->motion=g->spawn=g->lock=0;g->beam_ms=0;g->input_length=0;g->input[0]=0;
 g->lanes=BW_AS3000?3:g->topic>=BW_DIV?3:4;
 for(i=0;i<BW_MAX_ENEMIES;++i)g->enemies[i].active=0;
 spawn(g,0);
}
static void check_input(BWGame *g){
 unsigned i,len=g->input_length;bool prefix=false;
 if(!len)return;
 for(i=0;i<g->lanes;++i){BWEnemy *e=&g->enemies[i];
  if(!e->active)continue;
  if(!strcmp(g->input,e->answer)){
   g->score+=10*(g->difficulty+1);++g->hits;g->beam_lane=i;g->beam_x=e->x;g->beam_ms=160;
   e->active=0;g->input[0]=0;g->input_length=0;return;
  }
  if(!strncmp(g->input,e->answer,len))prefix=true;
 }
 if(!prefix){++g->misses;g->lock=550;g->input_length=0;g->input[0]=0;}
}
void bw_game_tick(BWGame *g,uint32_t ms){
 unsigned i,steps,period;
 if(g->mode!=BW_PLAY)return;
 /* Callers pause across suspension; a delayed event cannot cause a time jump. */
 if(ms>250)ms=250;
 g->elapsed+=ms;g->lock=g->lock>ms?g->lock-ms:0;
 g->beam_ms=g->beam_ms>ms?g->beam_ms-ms:0;
 period=g->difficulty==0?180:g->difficulty==1?120:80;
 g->motion+=ms;steps=g->motion/period;g->motion%=period;
 for(i=0;i<g->lanes;++i)if(g->enemies[i].active){
  if(g->enemies[i].x<=BW_SIDEBAR+8+steps){
   g->enemies[i].active=0;if(g->lives)--g->lives;
   if(!g->lives){g->mode=BW_OVER;g->input_length=0;g->input[0]=0;return;}
  }else g->enemies[i].x-=steps;
 }
 g->spawn+=ms;
 if(g->spawn>=3000){g->spawn=0;for(i=0;i<g->lanes;++i)if(!g->enemies[i].active){spawn(g,i);break;}}
 /* If an enemy carrying an input prefix reached the base, discard that input. */
 if(g->input_length){bool prefix=false;
  for(i=0;i<g->lanes;++i)if(g->enemies[i].active&&!strncmp(g->input,g->enemies[i].answer,g->input_length))prefix=true;
  if(!prefix){g->input_length=0;g->input[0]=0;}
 }
}
void bw_game_arrow(BWGame *g,int direction){
 unsigned n;
 if(g->mode!=BW_MENU)return;
 if(g->menu_row==BW_MENU_GAME){n=g->activity;
  if(direction<0&&n)g->activity=n-1;
  else if(direction>0&&n+1<BW_ACTIVITY_COUNT)g->activity=n+1;
 }else if(g->menu_row==BW_MENU_TOPIC||g->menu_row==BW_MENU_LEVEL){n=g->difficulty;
  if(direction<0&&n)g->difficulty=n-1;
  else if(direction>0&&n<2)g->difficulty=n+1;
 }
}
void bw_game_pause(BWGame *g){if(g->mode==BW_PLAY)g->mode=BW_PAUSE;}
void bw_game_char(BWGame *g,char ch){
 if(ch==27){
  if(g->mode==BW_PLAY)g->mode=BW_PAUSE;
  else if(g->mode==BW_PAUSE||g->mode==BW_OVER)g->mode=BW_MENU;
  return;
 }
 if(g->mode==BW_MENU){
  if(ch=='\r'||ch=='\n'||(ch==' '&&g->menu_row==BW_MENU_START))bw_game_start(g);
  else if(ch=='\t')bw_practice_tab(g);
  return;
 }
 if(g->mode==BW_PAUSE){if(ch==' '||ch=='\r'||ch=='\n')g->mode=BW_PLAY;return;}
 if(g->mode==BW_OVER){if(ch=='\r'||ch=='\n')bw_game_start(g);return;}
 if(ch==' '){g->mode=BW_PAUSE;return;}
 if(ch=='\b'){if(g->input_length)g->input[--g->input_length]=0;return;}
 if(g->lock)return;
 if(ch>='0'&&ch<='9'&&g->input_length<4){g->input[g->input_length++]=ch;g->input[g->input_length]=0;check_input(g);}
}
void bw_game_render(const BWGame *g,BWCanvas *c){
 char s[12];unsigned i,y,h;
 bw_clear(c);
 if(g->mode==BW_MENU){bw_practice_menu(g,c);return;}

 for(i=0;i<64;++i)bw_pixel(c,BW_SIDEBAR-1,i);
 bw_ui_text(c,1,1,"BrainWise");
 for(i=0;i<g->lives;++i)bw_heart(c,4+i*16,14);
 bw_small_text(c,1,27,"Points:");
 bw_uint(s,g->score);bw_ui_text(c,1,35,s);
 bw_small_text(c,1,45,"Answer");bw_rect(c,0,53,52,11);
 bw_ui_text(c,3,55,g->lock?"WAIT":g->input_length?g->input:"_");
 if(g->lock)bw_invert(c,0,56,52,8);
 for(i=0;i<g->lanes;++i){
  h=64/g->lanes;y=i*h+h/2;
  bw_rect(c,BW_SIDEBAR+1,y-3,4,7);
  if(g->enemies[i].active)
   bw_enemy_draw(&g->enemies[i],c,g->enemies[i].x,i*h+(h-g->enemies[i].height)/2);
 }
 if(g->beam_ms)bw_line(c,BW_SIDEBAR+6,(g->beam_lane*(64/g->lanes))+(64/g->lanes)/2,bw_beam_end(g)-BW_SIDEBAR-6);
 if(g->mode==BW_PAUSE||g->mode==BW_OVER){
  /* Opaque modal panel, without disturbing the retained game state. */
  bw_erase(c,76,14,181,37);
  bw_rect(c,76,14,181,37);
  bw_ui_text(c,82,18,g->mode==BW_PAUSE?"PAUSED":"BASE LOST");
  bw_ui_text(c,82,30,g->mode==BW_PAUSE?"SPACE RESUME":"ENTER RETRY");
  bw_ui_text(c,82,41,"ESC PRACTICE MENU");
 }
}
