#include "tools/i18n.h"
#include "tools/z_ucs.h"
#include "locales/locale_data.h"
#include "locales/libfizmo_locales.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#define A16 'a','a','a','a','a','a','a','a','a','a','a','a','a','a','a','a'
static const z_ucs template[]={A16,A16,A16,A16,A16,A16,A16,A16,
 '\\','{','0','s','}','/','\\','{','1','d','}','/','\\','{','2','x','}',0};
static z_ucs code[]={'e','n','_','G','B',0},name[]={'t','e','s','t',0};
static void exact(z_ucs *actual,const char *expected) {
 assert(actual);
 for(size_t i=0;;++i) {if(actual[i]!=(unsigned char)expected[i]) { for(size_t j=0;actual[j];++j)fputc(actual[j],stderr);fputc('\n',stderr);assert(0); }if(!expected[i])break;}
 free(actual);
}
int main(void) {
 init_libfizmo_locales();register_locale_module(libfizmo_module_name,&locale_module_libfizmo);
 assert(set_current_locale_name("en_GB")==0);
 for(int i=0;i<2;++i)
  exact(i18n_translate_to_string(libfizmo_module_name,
    i18n_libfizmo_FUNCTION_CALL_P0S_RETURNED_ERROR_CODE_P1D,"READ",7L),
    "Call of function \"READ\" returned error code 7.");
 z_ucs *ptrs[]={(z_ucs*)template};locale_messages messages={1,ptrs};
 locale_module module={create_stringmap(),name};
 add_stringmap_element(module.messages_by_localcode,code,&messages);
 register_locale_module(name,&module);
 char expected[160];memset(expected,'a',128);strcpy(expected+128,"XYZ/-42/feed");
 for(int i=0;i<2;++i)exact(i18n_translate_to_string(name,0,"XYZ",-42L,0xfeedL),expected);
 puts("PASS read-only locale parameters and long prefixes");
}
