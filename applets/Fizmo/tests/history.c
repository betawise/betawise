#include "interpreter/history.h"
#include "tools/i18n.h"
#include "locales/locale_data.h"
#include "locales/libfizmo_locales.h"
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
void (*paragraph_removal_function)(int,int);
int main(void) {
 init_libfizmo_locales();register_locale_module(libfizmo_module_name,&locale_module_libfizmo);
 set_current_locale_name("en_GB");
 OUTPUTHISTORY*h=create_outputhistory(0,256,64,2,9,1,0);assert(h);
 z_ucs text[63];for(unsigned i=0;i<63;++i)text[i]='x';
 for(unsigned i=0;i<100;++i) {
  store_data_in_history(h,text,63,true);
  assert(h->history_buffer_back_index_foreground==2);
  assert(h->history_buffer_back_index_background==9);
  assert(h->history_buffer_back_index_font==1);
  assert(h->history_buffer_back_index_style==0);
 }
 destroy_outputhistory(h);
 h=create_outputhistory(0,256,64,2,9,1,0);assert(h);
 store_metadata_in_history(h,HISTORY_METADATA_TYPE_COLOUR,3,4);
 assert(h->history_buffer_front_index_foreground==3);
 assert(h->history_buffer_front_index_background==4);
 destroy_outputhistory(h);
 puts("PASS bounded history wrap and colour metadata round-trip");
}
