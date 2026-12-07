#include "port.h"
#include "story.h"
#include "vm_memory.h"
#include "tools/filesys.h"
/* Only this module resolves VM offsets. Native RAM file addresses are never
 * retained: firmware may compact files while another applet has focus. */
static NeoStorySource source;
static uint8_t *dynamic;
uint32_t vm_dynamic_bytes;
#define PAGE 256u
#define SLOTS 8u
static struct { uint32_t base; uint8_t bytes[PAGE]; } cache[SLOTS];
static void invalid(void) { fputs("Fizmo: invalid story memory access.\n",stderr); exit(1); }
static void range(zaddr a, size_t n, uint32_t limit) {
 if(a>limit || n>limit-a) invalid();
}
uint8_t *vm_load(z_file *file, uint32_t length) {
 const NeoStorySource *s=neo_story_source(file);
 uint8_t header[64];
 if(!s || length!=s->length || s->read(s->context,0,header,64)!=64) invalid();
 source=*s;
 vm_dynamic_bytes=((uint32_t)header[14]<<8)|header[15];
 if(vm_dynamic_bytes<64 || vm_dynamic_bytes>length) invalid();
 dynamic=malloc(vm_dynamic_bytes);
 if(!dynamic) invalid();
 if(source.read(source.context,0,dynamic,vm_dynamic_bytes)!=vm_dynamic_bytes) invalid();
 for(unsigned i=0;i<SLOTS;++i) cache[i].base=UINT32_MAX;
 return dynamic;
}
uint8_t *vm_dynamic(zaddr a,size_t n) {range(a,n,vm_dynamic_bytes);return dynamic+a;}
uint8_t vm_byte(zaddr a) {
 range(a,1,source.length);
 if(a<vm_dynamic_bytes) return dynamic[a];
 if(source.mapped) return ((const volatile uint8_t*)source.mapped)[a];
 uint32_t base=a&~(PAGE-1), slot=(a/PAGE)%SLOTS;
 if(cache[slot].base!=base) {
  size_t n=source.length-base;if(n>PAGE)n=PAGE;
  if(source.read(source.context,base,cache[slot].bytes,n)!=n) invalid();
  cache[slot].base=base;
 }
 return cache[slot].bytes[a-base];
}
uint16_t vm_word(zaddr a) {uint16_t high=vm_byte(a);return (high<<8)|vm_byte(a+1);}
void vm_store_byte(zaddr a,uint8_t v) {*(volatile uint8_t*)vm_dynamic(a,1)=v;}
void vm_store_word(zaddr a,uint16_t v) {
 volatile uint8_t *p=vm_dynamic(a,2);p[0]=v>>8;p[1]=v;
}
void vm_read(zaddr a,void *out,size_t n) {
 range(a,n,source.length);uint8_t *p=out;
 while(n--) *p++=vm_byte(a++);
}
size_t vm_string_length(zaddr a,size_t limit) {
 range(a,limit,source.length);
 for(size_t n=0;n<limit;++n) if(!vm_byte(a+n))return n;
 invalid();return 0;
}
void vm_copy(zaddr to,zaddr from,int size) {
 unsigned n=size<0?-size:size;
 vm_dynamic(to,n);range(from,n,source.length);
 if(size<0 || to<from) for(unsigned i=0;i<n;++i) vm_store_byte(to+i,vm_byte(from+i));
 else while(n) {--n;vm_store_byte(to+n,vm_byte(from+n));}
}
size_t vm_write_file(zaddr a,size_t n,z_file *file) {
 uint8_t buf[128];size_t done=0;range(a,n,source.length);
 while(done<n) {size_t chunk=n-done;if(chunk>sizeof buf)chunk=sizeof buf;
  vm_read(a+done,buf,chunk);if(fsi->writechars(buf,chunk,file)!=chunk)break;done+=chunk;}
 return done;
}
