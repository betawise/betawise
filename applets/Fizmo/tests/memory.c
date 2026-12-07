/* Exercise actual split-memory accessors, with a movable native-file stand-in
 * and an immutable mapped source. No filesystem or firmware implementation. */
#include "vm_memory.h"
#include "story.h"
#include "tools/filesys.h"
#include <assert.h>
#include <setjmp.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
static NeoStorySource source;
static const uint8_t *backing;
static unsigned reads;
static int truncate;
static jmp_buf failure;
static int expect_failure;
struct z_filesys_interface *fsi;
void __wrap_exit(int status) {
 assert(expect_failure && status!=0);longjmp(failure,1);
}
const NeoStorySource *neo_story_source(z_file *f) {(void)f;return &source;}
static size_t read_source(void *ctx,uint32_t a,void *out,size_t n) {
 (void)ctx;++reads;
 assert(a<=source.length && n<=source.length-a);
 if(truncate)return 0;
 memcpy(out,backing+a,n);return n;
}
#define FAILS(expr) do { expect_failure=1;if(!setjmp(failure)){expr;assert(!"accepted invalid access");}expect_failure=0;}while(0)
int main(void) {
 uint8_t image[4099],moved[4099];
 for(unsigned i=0;i<sizeof image;++i)image[i]=(i*37+11)&255;
 image[14]=1;image[15]=1; /* Odd writable boundary, 257 bytes. */
 memcpy(moved,image,sizeof image);
 for(int mapped=0;mapped<2;++mapped) {
  backing=image;source=(NeoStorySource){NULL,sizeof image,read_source,mapped?image:NULL};
  uint8_t *dynamic=vm_load(NULL,sizeof image);
  assert(vm_dynamic_bytes==257 && vm_dynamic(0,257)==dynamic);
  assert(!memcmp(dynamic,image,257));
  unsigned before=reads;
  assert(vm_byte(257)==image[257]);unsigned filled=reads;
  assert(vm_byte(258)==image[258] && reads==filled);
  assert(vm_byte(2305)==image[2305]);
  assert(vm_byte(257)==image[257]);
  if(!mapped)assert(reads==filled+2);
  assert(vm_word(255)==((image[255]<<8)|image[256]));
  assert(vm_word(256)==((image[256]<<8)|image[257]));
  vm_store_word(255,0x1234);assert(vm_word(255)==0x1234);
  assert(vm_word(256)==(0x3400|image[257]));
  assert(image[255]!=0x12 && image[256]!=0x34);
  for(unsigned i=257;i<sizeof image;++i)assert(vm_byte(i)==image[i]);
  if(mapped)assert(reads==before);else assert(reads>before);
  /* Move backing storage and force conflicting cache pages. */
  backing=moved;
  for(unsigned i=257;i<sizeof moved;++i)assert(vm_byte(i)==moved[i]);
  vm_copy(100,500,10);assert(!memcmp(dynamic+100,image+500,10));
  vm_copy(101,100,9);assert(!memcmp(dynamic+101,image+500,9));
  for(unsigned i=0;i<10;++i)vm_store_byte(100+i,i);
  vm_copy(101,100,-9);for(unsigned i=101;i<110;++i)assert(vm_byte(i)==0);
  uint8_t out[8];vm_read(254,out,8);assert(out[2]==0x34 && out[3]==image[257]);
  FAILS(vm_store_byte(257,0));FAILS(vm_store_word(256,0));
  FAILS(vm_byte(sizeof image));FAILS(vm_word(sizeof image-1));
  FAILS(vm_read(UINT32_MAX,out,2));FAILS(vm_dynamic(250,8));
  FAILS(vm_copy(250,500,8));FAILS(vm_read(sizeof image-1,out,2));
  vm_store_byte(50,'a');vm_store_byte(51,0);
  assert(vm_string_length(50,2)==1);FAILS(vm_string_length(50,1));
  free(dynamic);
 }
 /* Deallocate the old physical extent after a native-file-style move. */
 uint8_t *old=malloc(sizeof image);memcpy(old,image,sizeof image);
 backing=old;source.mapped=NULL;
 uint8_t *state=vm_load(NULL,sizeof image);
 assert(vm_byte(257)==image[257]);backing=moved;free(old);
 for(unsigned i=257;i<sizeof moved;++i)assert(vm_byte(i)==moved[i]);
 free(state);
 source.mapped=NULL;backing=image;
 uint8_t *dynamic=vm_load(NULL,sizeof image);truncate=1;
 FAILS(vm_byte(1024));free(dynamic);
 puts("PASS split RAM/ROM memory, movement, odd words, cache and bounds");
}
