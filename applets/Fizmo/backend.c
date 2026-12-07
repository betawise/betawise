#include "adapter.h"
#include "monospace_interface/monospace_interface.h"
/* Retain cells to implement overlapping copies without terminal scroll regions. */
static struct { uint8_t ch, inverse; } cells[10][66], scratch[10][66];
static int rows,cols,y=1,x=1;
static bool inverse;
static bool no(void) { return false; }
static char *name(void) { return "Neo"; }
static void noop(void) {}
static void go(int yy,int xx) { y=yy; x=xx; neo_cursor(y,x,false); }
static int width(void) { return cols; }
static int height(void) { return rows; }
static void cell(int yy,int xx,unsigned ch,bool inv) {
 if(yy<1||xx<1||yy>rows||xx>cols) return;
 cells[yy-1][xx-1].ch=ch; cells[yy-1][xx-1].inverse=inv;
 neo_cell(yy,xx,ch,inv);
}
static void output(z_ucs *s) {
 while(*s) { unsigned c=*s++;
  if(c=='\n') { ++y; x=1; }
  else { cell(y,x,c>=32&&c<127?c:'?',inverse); ++x; }
 }
}
static void clear(int xx,int yy,int w,int h) {
 for(int j=yy;j<yy+h;++j) for(int i=xx;i<xx+w;++i) cell(j,i,' ',false);
}
static void eol(void) { clear(x,y,cols-x+1,1); }
static void copy(int dy,int dx,int sy,int sx,int h,int w) {
 memcpy(scratch,cells,sizeof cells);
 for(int j=0;j<h;++j) for(int i=0;i<w;++i)
  if(sy+j>=1&&sy+j<=rows&&sx+i>=1&&sx+i<=cols)
   cell(dy+j,dx+i,scratch[sy+j-1][sx+i-1].ch,scratch[sy+j-1][sx+i-1].inverse);
}
static void redraw(void) {
 for(int j=1;j<=rows;++j) for(int i=1;i<=cols;++i)
  neo_cell(j,i,cells[j-1][i-1].ch,cells[j-1][i-1].inverse);
}
static void reset(void) { neo_dimensions(&rows,&cols); if(rows>10)rows=10;if(cols>66)cols=66; clear(1,1,cols,rows); go(1,1); }
static void link_story(struct z_story *s) { (void)s; reset(); }
static void style(z_style s) { inverse=(s&Z_STYLE_REVERSE_VIDEO)!=0; }
static void colour(z_colour a,z_colour b) { (void)a;(void)b; }
static void font(z_font f) { (void)f; }
static z_colour foreground(void) { return Z_COLOUR_BLACK; }
static z_colour background(void) { return Z_COLOUR_WHITE; }
static void cursor(bool v) { neo_cursor(y,x,v); }
static int close_screen(z_ucs *error) { if(error) output(error); return 0; }
static int config(char *k,char *v) { (void)k;(void)v;return -1; }
static char *value(char *k) { (void)k;return NULL; }
static char **options(void) { static char *empty[]={NULL}; return empty; }
static int event(z_ucs *input,int timeout) {
 (void)timeout; neo_cursor(y,x,true); int c=neo_key();
 if(c==8||c==127) return EVENT_WAS_CODE_BACKSPACE;
 if(c==1) return EVENT_WAS_CODE_CTRL_A;
 if(c==5) return EVENT_WAS_CODE_CTRL_E;
 if(c>=EVENT_WAS_CODE)return c;
 *input=c=='\r'?'\n':c; return EVENT_WAS_INPUT;
}
static int prompt(char *name,z_file **file,char *dir,int type,int access) {
 (void)name;(void)file;(void)dir;(void)type;(void)access;return -3;
}
static struct z_screen_monospace_interface screen={
 .prompt_for_filename=prompt,.goto_yx=go,.z_ucs_output=output,.is_input_timeout_available=no,.get_next_event=event,
 .get_interface_name=name,.is_colour_available=no,.is_bold_face_available=no,.is_italic_available=no,
 .parse_config_parameter=config,.get_config_value=value,.get_config_option_names=options,
 .link_interface_to_story=link_story,.reset_interface=reset,.close_interface=close_screen,
 .set_text_style=style,.set_colour=colour,.set_font=font,.output_interface_info=noop,
 .get_screen_width=width,.get_screen_height=height,.update_screen=noop,
 .redraw_screen_from_scratch=redraw,.copy_area=copy,.clear_to_eol=eol,.clear_area=clear,
 .set_cursor_visibility=cursor,.get_default_foreground_colour=foreground,.get_default_background_colour=background,
};
void neo_register_backend(void) { reset(); fizmo_register_screen_monospace_interface(&screen); }

void neo_redraw_backend(void) { redraw(); neo_cursor(y,x,true); }
