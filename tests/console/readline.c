/* Exercise the port callbacks against a small scrolling, deferred-wrap display. */
#include "os3k.h"
#include <assert.h>
void mp_hal_move_cursor_back(unsigned int count);
void mp_hal_erase_line_from_cursor(unsigned int count);
static char cells[4][8];
static unsigned row,col;
int putchar(int c) {
    if(c=='\b') {
        if(col) --col;
        else { assert(row);--row;col=7; }
    } else {
        assert(c>=32);
        if(col==8) { ++row;col=0; }
        if(row==4) {
            for(unsigned y=0;y<3;++y) for(unsigned x=0;x<8;++x) cells[y][x]=cells[y+1][x];
            for(unsigned x=0;x<8;++x) cells[3][x]=' ';
            row=3;
        }
        cells[row][col++]=c;
    }
    return c;
}
static void write_text(const char *s) { while(*s) putchar(*s++); }
static void reset(void) {
    row=col=0;
    for(unsigned y=0;y<4;++y)for(unsigned x=0;x<8;++x)cells[y][x]=' ';
}
int main(void) {
    reset();write_text("abcdefgh");
    assert(row==0 && col==8);
    mp_hal_move_cursor_back(1);putchar('Z');
    assert(row==0 && col==8 && cells[0][7]=='Z');
    reset();write_text("abcdefghijklmnop");
    mp_hal_move_cursor_back(12);
    assert(row==0 && col==4);
    mp_hal_erase_line_from_cursor(12);
    assert(row==0 && col==4 && cells[0][3]=='d');
    for(unsigned x=4;x<8;++x)assert(cells[0][x]==' ');
    for(unsigned x=0;x<8;++x)assert(cells[1][x]==' ');
    reset();row=1;write_text(">>> abcdefghijklm");
    assert(row==3 && col==1);
    mp_hal_move_cursor_back(9);mp_hal_erase_line_from_cursor(9);
    assert(row==2 && col==0);
    for(unsigned y=2;y<4;++y)for(unsigned x=0;x<8;++x)assert(cells[y][x]==' ');
    mp_hal_move_cursor_back(0);mp_hal_erase_line_from_cursor(0);
    assert(row==2 && col==0);
    return 0;
}
