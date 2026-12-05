#include "MathExpression.h"
#define LIMIT 1000000L
static int expression(BWMath *m,unsigned depth);
static void spaces(BWMath *m){while(*m->input==' ')++m->input;}
static int node(BWMath *m,int kind,int l,int r) {
 BWNode *n;int i;
 if(m->used==BW_NODES){m->error=true;return 0;}
 i=m->used++;n=&m->nodes[i];n->kind=kind;n->left=l;n->right=r;
 n->numerator=0;n->denominator=1;return i;
}
static int primary(BWMath *m,unsigned depth) {
 int i;int32_t n=0;
 if(depth>12){m->error=true;return 0;}
 spaces(m);
 if(*m->input=='('){++m->input;i=expression(m,depth+1);spaces(m);
  if(*m->input!=')'){m->error=true;return 0;}++m->input;return node(m,'(',i,-1);}
 if(*m->input<'0'||*m->input>'9'){m->error=true;return 0;}
 while(*m->input>='0'&&*m->input<='9'){
  if(n>(LIMIT-(*m->input-'0'))/10){m->error=true;return 0;}n=n*10+*m->input++-'0';}
 i=node(m,'n',-1,-1);m->nodes[i].numerator=n;return i;
}
static int unary(BWMath *m,unsigned depth);
static int power(BWMath *m,unsigned depth) {
 int a=primary(m,depth),b;spaces(m);
 if(!m->error&&*m->input=='^'){++m->input;b=unary(m,depth+1);a=node(m,'^',a,b);}return a;
}
static int unary(BWMath *m,unsigned depth) {
 spaces(m);if(depth>12){m->error=true;return 0;}
 if(*m->input=='-'){int a;++m->input;a=unary(m,depth+1);return node(m,'~',a,-1);}
 return power(m,depth);
}
static int product(BWMath *m,unsigned depth) {
 int a=unary(m,depth),b;char op;spaces(m);
 while(!m->error&&(*m->input=='*'||*m->input=='/')){
  op=*m->input++;b=unary(m,depth);a=node(m,op,a,b);spaces(m);}return a;
}
static int expression(BWMath *m,unsigned depth) {
 int a=product(m,depth),b;char op;spaces(m);
 while(!m->error&&(*m->input=='+'||*m->input=='-')){
  op=*m->input++;b=product(m,depth);a=node(m,op,a,b);spaces(m);}return a;
}
static int32_t absolute(int32_t a){return a<0?-a:a;}
static int32_t gcd(int32_t a,int32_t b){int32_t t;a=absolute(a);while(b){t=a%b;a=b;b=t;}return a;}
/* Check before multiplying: no signed overflow, including on 32-bit 68k. */
static bool mul(int32_t a,int32_t b,int32_t *v){
 if(b&&absolute(a)>LIMIT/absolute(b))return false;
 *v=a*b;return true;
}
static bool evaluate(BWMath *m,int i) {
 BWNode *n=&m->nodes[i],*a,*b;int32_t p,q,u,v,g;unsigned j;
 if(n->kind=='n')return true;
 if(!evaluate(m,n->left))return false;
 a=&m->nodes[n->left];
 if(n->kind=='('||n->kind=='~'){
  n->numerator=n->kind=='~'?-a->numerator:a->numerator;n->denominator=a->denominator;return true;}
 if(!evaluate(m,n->right))return false;
 b=&m->nodes[n->right];
 switch(n->kind){
 case '+':case '-':
  g=gcd(a->denominator,b->denominator);
  if(!mul(a->numerator,b->denominator/g,&u)||!mul(b->numerator,a->denominator/g,&v)||
     !mul(a->denominator,b->denominator/g,&q))return false;
  p=n->kind=='+'?u+v:u-v;if(absolute(p)>LIMIT)return false;
  break;
 case '*':case '/':
  u=b->numerator;v=b->denominator;
  if(n->kind=='/'){if(!u)return false;p=u;u=v;v=p;}
  p=a->numerator;q=a->denominator;
  if(v<0){v=-v;u=-u;}
  g=gcd(p,v);p/=g;v/=g;g=gcd(u,q);u/=g;q/=g;
  if(!mul(p,u,&p)||!mul(q,v,&q))return false;
  break;
 case '^':
  if(b->denominator!=1||b->numerator<0||b->numerator>12||(!a->numerator&&!b->numerator))return false;
  p=q=1;for(j=0;j<(unsigned)b->numerator;++j)
   if(!mul(p,a->numerator,&p)||!mul(q,a->denominator,&q))return false;
  break;
 default:return false;
 }
 g=gcd(p,q);n->numerator=p/g;n->denominator=q/g;return true;
}
static unsigned max(unsigned a,unsigned b){return a>b?a:b;}
static void measure(BWMath *m,int i,unsigned small) {
 BWNode *n=&m->nodes[i],*a,*b;unsigned cell=small?4:6,h=small?5:7;char s[12];unsigned len=0;
 n->small=small;
 if(n->kind=='n'){
  bw_uint(s,n->numerator);while(s[len])++len;n->width=len*cell-1;n->ascent=h;n->descent=0;return;}
 measure(m,n->left,small);a=&m->nodes[n->left];
 if(n->kind=='('||n->kind=='~'){
  n->width=a->width+cell*(n->kind=='('?2:1);n->ascent=a->ascent;n->descent=a->descent;return;}
 measure(m,n->right,n->kind=='^'?1:small);b=&m->nodes[n->right];
 if(n->kind=='^'){
  n->width=a->width+b->width+1;n->ascent=a->ascent+b->ascent+b->descent-1;n->descent=a->descent;
 }else if(n->kind=='/'){
  n->width=max(a->width,b->width)+4;
  n->ascent=a->ascent+a->descent+2+(h+1)/2;
  n->descent=b->ascent+b->descent+3-(h+1)/2;
 }else{
  n->width=a->width+b->width+cell+4;
  n->ascent=max(a->ascent,b->ascent);n->descent=max(a->descent,b->descent);
 }
}
static bool parse(BWMath *m,const char *input,bool check_value) {
 unsigned len=0;while(input[len]&&len<BW_EXPR_LEN)++len;
 m->used=0;m->error=false;m->input=input;m->root=0;
 if(!len||len==BW_EXPR_LEN){m->error=true;return false;}
 m->root=expression(m,0);spaces(m);
 if(m->error||*m->input||(check_value&&!evaluate(m,m->root))){m->error=true;return false;}
 measure(m,m->root,0);return true;
}
bool bw_parse(BWMath *m,const char *input){return parse(m,input,true);}
bool bw_math_layout(BWMath *m,const char *input){return parse(m,input,false);}
bool bw_answer(const BWMath *m,uint32_t *answer) {
 const BWNode *n=&m->nodes[m->root];
 if(m->error||n->denominator!=1||n->numerator<0||n->numerator>9999)return false;
 *answer=n->numerator;return true;
}
static void draw(const BWMath *m,int i,BWCanvas *c,int x,int baseline) {
 const BWNode *n=&m->nodes[i],*a,*b;unsigned cell=n->small?4:6,j;char s[12];int top;
 if(n->kind=='n'){
  bw_uint(s,n->numerator);for(j=0;s[j];++j)bw_glyph(c,x+j*cell,baseline-n->ascent,s[j],n->small);return;}
 a=&m->nodes[n->left];top=baseline-(n->small?5:7);
 if(n->kind=='('||n->kind=='~'){
  if(n->kind=='(')bw_parenthesis(c,x,baseline-a->ascent,a->ascent+a->descent,false,n->small);
  else bw_glyph(c,x,top,'-',n->small);
  draw(m,n->left,c,x+cell,baseline);
  if(n->kind=='(')bw_parenthesis(c,x+cell+a->width,baseline-a->ascent,a->ascent+a->descent,true,n->small);
  return;
 }
 b=&m->nodes[n->right];
 if(n->kind=='/'){
  unsigned axis=n->small?3:4;
  draw(m,n->left,c,x+(n->width-a->width)/2,baseline-axis-2-a->descent);
  bw_line(c,x,baseline-axis,n->width);
  draw(m,n->right,c,x+(n->width-b->width)/2,baseline-axis+3+b->ascent);
 }else if(n->kind=='^'){
  draw(m,n->left,c,x,baseline);
  draw(m,n->right,c,x+a->width+1,baseline-a->ascent+1-b->descent);
 }else{
  draw(m,n->left,c,x,baseline);bw_glyph(c,x+a->width+2,top,n->kind,n->small);
  draw(m,n->right,c,x+a->width+cell+4,baseline);
 }
}
void bw_math_draw(const BWMath *m,BWCanvas *c,int x,int y){
 if(!m->error)draw(m,m->root,c,x,y+m->nodes[m->root].ascent);
}
