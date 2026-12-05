#include "Pixels.h"

/* Original 5x7 pixel alphabet, stored as rows. No runtime font dependency. */
static const uint8_t digits[10][7] = {
 {14,17,19,21,25,17,14},{4,12,4,4,4,4,14},
 {14,17,1,2,4,8,31},{30,1,1,14,1,1,30},
 {2,6,10,18,31,2,2},{31,16,16,30,1,1,30},
 {14,16,16,30,17,17,14},{31,1,2,4,8,8,8},
 {14,17,17,14,17,17,14},{14,17,17,15,1,1,14}
};
static const uint8_t letters[26][7] = {
 {14,17,17,31,17,17,17},{30,17,17,30,17,17,30},
 {14,17,16,16,16,17,14},{30,17,17,17,17,17,30},
 {31,16,16,30,16,16,31},{31,16,16,30,16,16,16},
 {14,17,16,23,17,17,15},{17,17,17,31,17,17,17},
 {14,4,4,4,4,4,14},{7,2,2,2,18,18,12},
 {17,18,20,24,20,18,17},{16,16,16,16,16,16,31},
 {17,27,21,21,17,17,17},{17,25,21,19,17,17,17},
 {14,17,17,17,17,17,14},{30,17,17,30,16,16,16},
 {14,17,17,17,21,18,13},{30,17,17,30,20,18,17},
 {15,16,16,14,1,1,30},{31,4,4,4,4,4,4},
 {17,17,17,17,17,17,14},{17,17,17,17,17,10,4},
 {17,17,17,21,21,21,10},{17,17,10,4,10,17,17},
 {17,17,10,4,4,4,4},{31,1,2,4,8,16,31}
};
static const uint8_t tiny[10][5] = {
 {7,5,5,5,7},{2,6,2,2,7},{7,1,7,4,7},{7,1,7,1,7},
 {5,5,7,1,1},{7,4,7,1,7},{7,4,7,5,7},{7,1,1,1,1},
 {7,5,7,5,7},{7,5,7,1,7}
};
static const uint8_t lower[26][7] = {
 {0,0,14,1,15,17,15},{16,16,30,17,17,17,30},
 {0,0,14,16,16,17,14},{1,1,15,17,17,17,15},
 {0,0,14,17,31,16,14},{6,9,8,28,8,8,8},
 {0,15,17,17,15,1,14},{16,16,30,17,17,17,17},
 {4,0,12,4,4,4,14},{2,0,6,2,2,18,12},
 {16,16,18,20,24,20,18},{12,4,4,4,4,4,14},
 {0,0,26,21,21,21,21},{0,0,30,17,17,17,17},
 {0,0,14,17,17,17,14},{0,0,30,17,30,16,16},
 {0,0,15,17,15,1,1},{0,0,22,25,16,16,16},
 {0,0,15,16,14,1,30},{8,8,28,8,8,9,6},
 {0,0,17,17,17,19,13},{0,0,17,17,17,10,4},
 {0,0,17,17,21,21,10},{0,0,17,10,4,10,17},
 {0,0,17,17,15,1,14},{0,0,31,2,4,8,31}
};
/* Only the small label letters currently needed: P A n o i t s w e r. */
static const uint8_t mini[10][5]={
 {6,5,6,4,4},{2,5,7,5,5},{0,6,5,5,5},{0,2,5,5,2},
 {2,0,2,2,2},{2,7,2,2,3},{0,3,6,1,6},{0,5,5,7,7},
 {0,2,5,6,3},{0,6,5,4,4}
};
static unsigned small_row(char ch,unsigned y) {
 const char *p="PAnoitswer";unsigned i;
 if(ch>='0'&&ch<='9')return tiny[ch-'0'][y];
 for(i=0;p[i];++i)if(ch==p[i])return mini[i][y];
 if(ch==':')return y==1||y==3?2:0;
 return 0;
}
static unsigned row(char c, unsigned y) {
 if(c>='0' && c<='9') return digits[c-'0'][y];
 if(c>='a' && c<='z') return lower[c-'a'][y];
 if(c>='A' && c<='Z') return letters[c-'A'][y];
 switch(c) {
 case '+': return y==3?31:(y>=1&&y<=5?4:0);
 case '-': return y==3?31:0;
 case '*': return y==1||y==5?17:(y==2||y==4?10:(y==3?4:0));
 case '/': return 1u<<(y<2?0:y<3?1:y<5?2:y<6?3:4);
 case '(': return y==0||y==6?2:(y==1||y==5?4:8);
 case ')': return y==0||y==6?8:(y==1||y==5?4:2);
 case '=': return y==2||y==4?31:0;
 case '>': return y==1||y==5?8:(y==2||y==4?4:(y==3?2:0));
 case ':': return y==2||y==5?4:0;
 case '.': return y==6?4:0;
 case '_': return y==6?31:0;
 case '#': return y==2||y==4?31:10;
 case '!': return y<4||y==6?4:0;
 default: return 0;
 }
}
void bw_canvas(BWCanvas *c,uint8_t *bits,unsigned w,unsigned h,int x,int y) {
 c->bits=bits;c->width=w;c->height=h;c->x=x;c->y=y;
}
void bw_clear(BWCanvas *c) {
 unsigned i;for(i=0;i<c->width*((c->height+7u)/8);++i)c->bits[i]=0;
}
void bw_pixel(BWCanvas *c,int x,int y) {
 x-=c->x;y-=c->y;
 if(x>=0&&x<c->width&&y>=0&&y<c->height)c->bits[(y/8)*c->width+x]|=1u<<(y&7);
}
static void change(BWCanvas *c,int x,int y,int w,int h,unsigned invert) {
 int xx,yy,left=x>c->x?x:c->x,top=y>c->y?y:c->y;
 int right=x+w<c->x+c->width?x+w:c->x+c->width;
 int bottom=y+h<c->y+c->height?y+h:c->y+c->height;
 for(yy=top;yy<bottom;++yy)for(xx=left;xx<right;++xx){
  int dx=xx-c->x,dy=yy-c->y;
  unsigned offset=(dy/8)*c->width+dx;uint8_t bit=1u<<(dy&7);
  if(invert)c->bits[offset]^=bit;else c->bits[offset]&=~bit;
 }
}
void bw_erase(BWCanvas *c,int x,int y,int w,int h){change(c,x,y,w,h,0);}
void bw_invert(BWCanvas *c,int x,int y,int w,int h){change(c,x,y,w,h,1);}
void bw_bitmap(BWCanvas *c,int x,int y,unsigned w,unsigned h,const uint8_t *bits) {
 int xx,yy,left=x>c->x?x:c->x,top=y>c->y?y:c->y;
 int right=x+(int)w<c->x+c->width?x+(int)w:c->x+c->width;
 int bottom=y+(int)h<c->y+c->height?y+(int)h:c->y+c->height;
 for(yy=top;yy<bottom;++yy)for(xx=left;xx<right;++xx)
  if(bits[((yy-y)/8)*w+xx-x]&(1u<<((yy-y)&7)))bw_pixel(c,xx,yy);
}
void bw_line(BWCanvas *c,int x,int y,int w) { int i;for(i=0;i<w;++i)bw_pixel(c,x+i,y); }
void bw_rect(BWCanvas *c,int x,int y,int w,int h) {
 int i;bw_line(c,x,y,w);bw_line(c,x,y+h-1,w);
 for(i=1;i<h-1;++i){bw_pixel(c,x,y+i);bw_pixel(c,x+w-1,y+i);}
}
void bw_text(BWCanvas *c,int x,int y,const char *s,unsigned scale) {
 unsigned r,k,a,b,bits;
 if(y+7*(int)scale<=c->y||y>=c->y+c->height)return;
 while(*s){for(r=0;r<7;++r){bits=row(*s,r);for(k=0;k<5;++k)if(bits&(16u>>k))
 for(a=0;a<scale;++a)for(b=0;b<scale;++b)bw_pixel(c,x+k*scale+a,y+r*scale+b);}
 ++s;x+=6*scale;}
}
void bw_glyph(BWCanvas *c,int x,int y,char ch,unsigned small) {
 unsigned r,k,bits;
 if(!small){char s[2]={ch,0};bw_text(c,x,y,s,1);return;}
 for(r=0;r<5;++r){
  bits=ch>='0'&&ch<='9'?tiny[ch-'0'][r]:0;
  if(ch=='+')bits=r==2?7:(r==1||r==3?2:0);
  if(ch=='-')bits=r==2?7:0;
  if(ch=='*')bits=r==1||r==3?5:(r==2?2:0);
  if(ch=='(')bits=r==0||r==4?1:2;
  if(ch==')')bits=r==0||r==4?4:2;
  for(k=0;k<3;++k)if(bits&(4u>>k))bw_pixel(c,x+k,y+r);
 }
}
void bw_ui_text(BWCanvas *c,int x,int y,const char *s) {
 unsigned r,k,used,left,right;
 if(y+7<=c->y||y>=c->y+c->height)return;
 while(*s){
  used=0;for(r=0;r<7;++r)used|=row(*s,r);
  if(!used){x+=3;++s;continue;}
  left=0;while(!(used&(16u>>left)))++left;
  right=4;while(!(used&(16u>>right)))--right;
  if(*s>='0'&&*s<='9'){left=0;right=4;}
  for(r=0;r<7;++r)for(k=left;k<=right;++k)
   if(row(*s,r)&(16u>>k))bw_pixel(c,x+k-left,y+r);
  x+=right-left+2;++s;
 }
}
void bw_small_text(BWCanvas *c,int x,int y,const char *s) {
 unsigned r,k,used,left,right;
 if(y+5<=c->y||y>=c->y+c->height)return;
 while(*s){
  used=0;for(r=0;r<5;++r)used|=small_row(*s,r);
  if(!used){x+=2;++s;continue;}
  left=0;while(!(used&(4u>>left)))++left;
  right=2;while(!(used&(4u>>right)))--right;
  if(*s>='0'&&*s<='9'){left=0;right=2;}
  for(r=0;r<5;++r)for(k=left;k<=right;++k)
   if(small_row(*s,r)&(4u>>k))bw_pixel(c,x+k-left,y+r);
  x+=right-left+2;++s;
 }
}
void bw_parenthesis(BWCanvas *c,int x,int y,unsigned h,bool closing,unsigned small) {
 unsigned yy,width=small?3:5;
 for(yy=0;yy<h;++yy){
  unsigned col=yy==0||yy+1==h?(small?2:3):
   (!small&&(yy==1||yy+2==h)?2:1);
  if(closing)col=width-1-col;
  bw_pixel(c,x+col,y+yy);
 }
}
void bw_heart(BWCanvas *c,int x,int y) {
 static const uint8_t heart[7]={0x36,0x7f,0x7f,0x7f,0x3e,0x1c,0x08};
 unsigned xx,yy;
 for(yy=0;yy<7;++yy)for(xx=0;xx<7;++xx)
  if(heart[yy]&(0x40u>>xx))bw_pixel(c,x+xx,y+yy);
}
void bw_uint(char *out,uint32_t n) {
 char rev[10];unsigned i=0,j=0;
 do{rev[i++]=(char)('0'+n%10);n/=10;}while(n);
 while(i)out[j++]=rev[--i];
 out[j]=0;
}
