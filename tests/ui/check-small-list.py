#!/usr/bin/env python3
"""Small-menu navigation, lazy models, rendering and unsupported-display contracts."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = r'''
#include "os3k.h"
#include <assert.h>
#include <string.h>
static uint8_t pixels[256*12];
static FontHeader_t font;
static unsigned width=264, reads, first, last, glyphs, clears, erases, queries;
static unsigned expected_first, expected_last;
static bool available=true;
bool CallSysInt(uint32_t unused, SysInt_e selector, void* out) {
 (void)unused;
 if(selector==SYS_INT_GET_LCD_WIDTH) *(uint32_t*)out=width;
 else if(selector==SYS_INT_GET_SMALL_FONT_PTR) {*(FontHeader_t**)out=available?&font:0;++queries;}
 else assert(0);
 return true;
}
void SetCursor(uint8_t row,uint8_t column,CursorMode_e mode) {
 assert(row==1 && column==1 && mode==CURSOR_MODE_HIDE);
}
void ClearScreen(void) {++clears;}
void RasterOp(uint16_t x,uint16_t y,uint16_t w,uint16_t h,uint8_t* p,RopCode_e op) {
 assert(x==0 && w==264 && h==9 && y+h<=64 && !p);
 assert(op==ROP_DSTINVERT || op==ROP_WHITENESS);
 if(op==ROP_WHITENESS)++erases;
}
void DrawBitmap(uint16_t x,uint16_t y,uint16_t w,uint16_t h,const uint8_t* p) {
 assert(w==6 && h==9 && y+h<=64 && x+w<=258 && p>=pixels && p<pixels+sizeof pixels);
 ++glyphs;
}
static void Paint(const FontHeader_t* font,SmallListItem item,uint16_t y,bool selected,void* context) {
 assert(context==&width && item>=expected_first && item<=expected_last);
 assert(y>=10 && y<=55 && (y-10)%9==0);
 if(!reads)first=item;
 last=item;++reads;
 unsigned previous=glyphs;
 SmallListText(font,6,y,selected?30:258,"AAAAAA");
 assert(glyphs-previous==(selected?4:6));
}
/* A non-indexed model deliberately uses non-contiguous, non-sorted identities. */
static SmallListItem Neighbor(SmallListItem item,int direction) {
 static const SmallListItem ids[]={19,0,42,3,200,7,80};
 if(item==SMALL_LIST_NO_CHOICE)return direction>0?19:80;
 for(unsigned i=0;i<7;++i)if(ids[i]==item) {
  if(direction>0)return i==6?SMALL_LIST_NO_CHOICE:ids[i+1];
  return i?ids[i-1]:SMALL_LIST_NO_CHOICE;
 }
 assert(0);return SMALL_LIST_NO_CHOICE;
}
int main(void) {
 _Static_assert(sizeof(SmallListState)==4,"word-aligned byte menu position");
 _Static_assert(_Alignof(SmallListState)==2,"68000 snapshot alignment");
 _Static_assert(sizeof(FontPickerState)==6,"compact picker state");
 font.height=9;font.max_width=6;font.max_bytes=12;font.bitmap_data=pixels;
 SmallListView view={"Title","Footer",Paint,&width,0,9};
 SmallListState state;
 SmallListBeginIndexed(&state,8,view.count,5);
 assert(state.choice==8 && state.top==4 && state.row==4);
 width=40;assert(!SmallListAvailable());
 assert(!SmallListDraw(&view,&state));assert(!clears && !reads);
 width=264;available=false;assert(!SmallListAvailable());
 available=true;assert(SmallListAvailable());
 expected_first=4;expected_last=8;queries=0;
 assert(SmallListDraw(&view,&state));
 assert(first==4 && last==8 && reads==5 && queries==1);
 SmallListState before=state;
 assert(SmallListNavigateIndexed(&state,SMALL_LIST_PREVIOUS,view.count,5));
 assert(state.choice==7 && state.top==4 && state.row==3);
 reads=0;unsigned full=clears;queries=0;
 assert(SmallListDrawSelection(&view,&before,&state));
 assert(reads==2 && erases==2 && clears==full && queries==1);
 assert(SmallListNavigateIndexed(&state,SMALL_LIST_FIRST,view.count,5));
 assert(state.choice==0 && state.top==0 && state.row==0);
 assert(!SmallListNavigateIndexed(&state,SMALL_LIST_PREVIOUS,view.count,5));
 assert(SmallListNavigateIndexed(&state,SMALL_LIST_LAST,view.count,5));
 assert(!SmallListNavigateIndexed(&state,SMALL_LIST_NEXT,view.count,5));
 assert(!SmallListNavigateIndexed(&state,SMALL_LIST_ACCEPT,view.count,5));
 SmallListBeginIndexed(&state,SMALL_LIST_NO_CHOICE,view.count,5);
 reads=0;expected_first=0;expected_last=4;
 assert(SmallListDraw(&view,&state) && reads==5 && first==0 && last==4);
 view.footer=0;reads=0;expected_last=5;
 assert(SmallListDraw(&view,&state) && reads==6 && last==5);
 view.count=0;SmallListBeginIndexed(&state,0,view.count,5);
 assert(state.choice==SMALL_LIST_NO_CHOICE && state.top==SMALL_LIST_NO_CHOICE);
 assert(!SmallListNavigateIndexed(&state,SMALL_LIST_NEXT,view.count,5));
 assert(!SmallListNavigateIndexed(&state,SMALL_LIST_LAST,view.count,5));
 view.count=1;assert(SmallListNavigateIndexed(&state,SMALL_LIST_NEXT,view.count,5));
 assert(state.choice==0 && !SmallListNavigateIndexed(&state,SMALL_LIST_NEXT,view.count,5));
 SmallListBegin(&state,7,5,Neighbor);
 assert(state.choice==7 && state.top==0 && state.row==4);
 assert(SmallListNavigate(&state,SMALL_LIST_NEXT,5,Neighbor));
 assert(state.choice==80 && state.top==42 && state.row==4);
 assert(!SmallListNavigate(&state,SMALL_LIST_NEXT,5,Neighbor));
 assert(SmallListNavigate(&state,SMALL_LIST_FIRST,5,Neighbor));
 assert(state.choice==19 && state.top==19 && state.row==0);
 assert(SmallListNavigate(&state,SMALL_LIST_LAST,6,Neighbor));
 assert(state.choice==80 && state.top==0 && state.row==5);
 /* Opening a nested destination picker must leave its parent viewport intact. */
 SmallListState parent=state, destination;
 SmallListBeginIndexed(&destination,0,8,5);
 assert(SmallListNavigateIndexed(&destination,SMALL_LIST_LAST,8,5));
 assert(destination.choice==7 && destination.top==3 && destination.row==4);
 assert(state.choice==parent.choice && state.top==parent.top && state.row==parent.row);
 SmallListBeginIndexed(&destination,SMALL_LIST_NO_CHOICE,8,5);
 assert(SmallListNavigateIndexed(&destination,SMALL_LIST_PREVIOUS,8,5));
 assert(destination.choice==7 && destination.top==3 && destination.row==4);
 /* The highest valid index must not wrap into the no-selection sentinel. */
 SmallListBeginIndexed(&state,254,255,5);
 assert(state.choice==254 && state.top==250 && state.row==4);
 assert(!SmallListNavigateIndexed(&state,SMALL_LIST_NEXT,255,5));
 assert(SmallListNavigateIndexed(&state,SMALL_LIST_PREVIOUS,255,5));
 assert(state.choice==253 && state.top==250 && state.row==3);
 assert(SmallListNavigateIndexed(&state,SMALL_LIST_LAST,255,5));
 view.count=255;view.footer="Footer";expected_first=250;expected_last=254;reads=0;
 assert(SmallListDraw(&view,&state) && reads==5 && first==250 && last==254);
 assert(SmallListDecode(MSG_KEY,KEY_UP)==SMALL_LIST_PREVIOUS);
 assert(SmallListDecode(MSG_KEY,KEY_DOWN|KEY_MOD_CAPS_LOCK)==SMALL_LIST_NEXT);
 assert(SmallListDecode(MSG_KEY,KEY_DOWN|KEY_MOD_KEY_UP)==SMALL_LIST_NONE);
 assert(SmallListDecode(MSG_KEY,KEY_DOWN|KEY_MOD_CTRL)==SMALL_LIST_NONE);
 assert(SmallListDecode(MSG_CHAR,13)==SMALL_LIST_ACCEPT);
 assert(SmallListDecode(MSG_CHAR,27)==SMALL_LIST_CANCEL);
 assert(SmallListDecode(MSG_REFRESH,KEY_DOWN)==SMALL_LIST_NONE);
 font.height=8;assert(!SmallListAvailable());font.height=9;
 font.max_width=17;assert(!SmallListAvailable());font.max_width=6;
 font.bitmap_data=0;assert(!SmallListAvailable());font.bitmap_data=pixels;
 available=false;unsigned previous=glyphs;
 assert(!SmallListDraw(&view,&state) && glyphs==previous);
 return 0;
}
'''
with tempfile.TemporaryDirectory(prefix='small-list-contract-') as tmp:
    tmp = Path(tmp)
    (tmp/'check.c').write_text(SOURCE)
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-I'+str(ROOT/'os3k'), str(tmp/'check.c'),
                    str(ROOT/'os3k/os3k_small_list.c'), '-o', str(tmp/'check')], check=True)
    subprocess.run([str(tmp/'check')], check=True)
print('PASS small menu: indexed/lazy navigation, empty/singleton lists, keys, partial redraw, clipping and display guards')
