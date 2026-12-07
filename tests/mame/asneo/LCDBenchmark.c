/* RAM-only Neo 3.15 benchmark. No applet installation or persistent writes.
 * Marker stores are observed by Lua; setup and validation are outside timing.
 * The small font is a benchmark fixture, not a firmware font assumption. */
#include "os3k.h"
#include "LCDBenchmarkAssets.h"

typedef struct {
    volatile uint32_t mode, latency, repeats, iteration, key, done;
    volatile uint16_t marker;
} Control;
#define C ((Control *)0x76000)
static uint8_t framebuffer[264*8];
static uint8_t hudbitmap[264];
static const uint8_t blank[264] = {0};
static uint16_t roll;

static void marker(uint16_t value) { C->marker=value; }
static void setroll(uint16_t value) {
    LCD_CMD_REG_LEFT=LCD_CMD_START_LINE(value);
    LCD_CMD_REG_RIGHT=LCD_CMD_START_LINE(value);
}
static void clearbuffer(void) {
    for (unsigned i=0;i<sizeof(framebuffer);++i) framebuffer[i]=0;
}
static void compose(unsigned offset) {
    clearbuffer();
    for (unsigned n=0;n<8;++n) {
        unsigned x=16+(n&3)*64,y=(n<4?12:40)+offset;
        for (unsigned dx=0;dx<24;++dx)
            for (unsigned dy=0;dy<8;++dy)
                if ((words[n&3][dx]>>dy)&1)
                    framebuffer[((y+dy)/8)*264+x+dx]|=1<<((y+dy)&7);
    }
}
static void draw_words(unsigned count,unsigned offset) {
    for (unsigned n=0;n<count;++n)
        DrawBitmap(16+(n&3)*64,(n<4?12:40)+offset,24,8,words[n&3]);
}
/* Raw physical-ring coordinates: ROM roll byte stays zero in this fixture. */
static void hud(void) {
    for (unsigned dy=0;dy<8;++dy) {
        uint8_t line[264];
        for (unsigned x=0;x<264;++x) line[x]=x<24?((words[1][x]>>dy)&1):0;
        DrawBitmap(0,(roll+dy)&63,264,1,line);
    }
}
static void ringband(unsigned x,unsigned y,unsigned width,const uint8_t *bitmap) {
    unsigned first=64-y;
    if(first>=8) DrawBitmap(x,y,width,8,bitmap);
    else {
        uint8_t remainder[264];
        for(unsigned i=0;i<width;++i) remainder[i]=bitmap[i]>>first;
        DrawBitmap(x,y,width,first,bitmap);
        DrawBitmap(x,0,width,8-first,remainder);
    }
}
static void render(unsigned mode,unsigned iteration) {
    if (mode==1) DrawBitmap(0,0,264,64,framebuffer);
    else if (mode==2) DrawBitmap(0,1,264,63,framebuffer);
    else if (mode==3) { compose(iteration&1);DrawBitmap(0,0,264,64,framebuffer); }
    else if (mode>=4 && mode<=6) {
        unsigned count=mode==4?1:mode==5?4:8;
        for(unsigned n=0;n<count;++n)
            DrawBitmap(16+(n&3)*64,n<4?12:40,24,9,blank);
        draw_words(count,iteration&1);
    } else if (mode>=7) {
        roll=(roll-1)&63;
        if (mode>=8) DrawBitmap(0,roll,264,1,blank);
        setroll(roll);
        if (mode==9) hud();
        if (mode==10) ringband(0,roll,264,hudbitmap);
    }
}
void entry(void) {
    SetIdleSleepEnabled(false);
    ClearScreen();SetCursorMode(CURSOR_MODE_HIDE);
    *(volatile uint8_t*)0x48c1=0;
    roll=0;setroll(0);
    compose(0);
    for(unsigned x=0;x<264;++x) hudbitmap[x]=x<24?words[1][x]:0;
    if(C->mode>=7) draw_words(8,0);
    /* Drain through ScanKeyboard/GetKey, avoiding special-key dispatch. */
    for(unsigned i=0;i<8;++i) { ScanKeyboard();while(GetKey(false)!=KEY_NONE) {} }
    volatile uint32_t *settings=(volatile uint32_t*)0x76040;
    settings[0]=IsSlowKeysEnabled();settings[1]=GetSlowKeyDelay();
    settings[2]=IsStickyKeysEnabled();settings[3]=GetKeyReleaseEvents();
    settings[4]=IsIdleSleepEnabled();settings[5]=IsAutoRepeatEnabled();
    C->key=KEY_NONE;C->done=0;
    marker(1);
    unsigned limit=C->latency?10000:C->repeats;
    for(unsigned i=1;i<=limit;++i) {
        C->iteration=i;
        marker(0x10);
        render(C->mode,i);
        marker(0x11);
        if(C->latency) {
            ScanKeyboard();
            uint16_t key=GetKey(false);
            if(key!=KEY_NONE) {
                C->key=key;marker(4);
                /* Acknowledge at the next controller writes, not a video frame. */
                ringband(240,(roll+56)&63,24,words[0]);
                marker(5);break;
            }
        }
        marker(0x12);
    }
    marker(2);C->done=0x70617373;
}
