/* Test the real source preflight with immutable memory (future ROM) and
 * independently authored invalid headers. No emulator or firmware stubs. */
#include "story.h"
#include <assert.h>
#include <string.h>
#include <stdio.h>
static const unsigned char header[64]={
 [0]=3,[4]=5,[6]=5,[8]=4,[10]=2,[11]=0x20,
 [13]=0x40,[14]=4,[26]=4
};
static size_t read_source(void *context,uint32_t offset,void *out,size_t n) {
 const unsigned char *data=context;
 if(offset>sizeof header||n>sizeof header-offset)return 0;
 memcpy(out,data+offset,n);return n;
}
int main(void) {
 NeoStorySource source={(void*)header,2048,read_source};
 assert(neo_validate_story(&source)==0);
 unsigned char modified[64];memcpy(modified,header,64);source.context=modified;
 for(unsigned version=0;version<10;++version) {
  modified[0]=version;
  if(version!=3&&version!=5&&version!=8)assert(neo_validate_story(&source)<0);
 }
 memcpy(modified,header,64);modified[14]=0;modified[15]=63;
 assert(neo_validate_story(&source)<0); /* writable memory shorter than header */
 memcpy(modified,header,64);modified[26]=5;
 assert(neo_validate_story(&source)<0); /* declared story exceeds source */
 source.context=(void*)header;source.length=63;
 assert(neo_validate_story(&source)<0);
 source.length=2048;source.read=NULL;
 assert(neo_validate_story(&source)<0);
 assert(neo_validate_story(NULL)<0);
 puts("PASS immutable source and invalid story headers");
}
