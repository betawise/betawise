#include "tools/filesys.h"
#include "os3k_file.h"
#include "story.h"
#include <stdarg.h>
#include <limits.h>
/* A small bounded table; story remains read-only and independent of save files. */
typedef struct { z_file file; NeoStorySource source; uint32_t pos; uint16_t id; bool used; char name[16]; } Handle;
static Handle handles[6];
static uint16_t story_id;
static NeoStorySource selected_source;
static Handle *allocate(void) {
 for(unsigned i=0;i<6;++i) if(!handles[i].used) {
  Handle *h=&handles[i]; memset(h,0,sizeof *h);h->used=true;
  h->file.file_object=h; h->file.filename=h->name; return h;
 } return NULL;
}
static size_t native_read(void *ctx,uint32_t off,void *buf,size_t n) {
 uint16_t id=(uintptr_t)ctx;
 if(FileSeek(id,off,FILE_SEEK_START)<0) return 0;
 int32_t got=FileReadBuffer(id,buf,n); return got<0?0:(size_t)got;
}
static uint16_t word(const unsigned char *p) { return (p[0]<<8)|p[1]; }
int neo_validate_story(const NeoStorySource *s) {
 unsigned char h[64];
 if(!s||!s->read||s->length<64||s->length>512*1024||s->read(s->context,0,h,64)!=64) return -1;
 if(h[0]!=3&&h[0]!=5&&h[0]!=8) return -1;
 uint32_t extent=word(h+26)*(h[0]==3?2:h[0]==5?4:8);
 if(!extent||extent>s->length||word(h+14)<64||word(h+14)>extent) return -1;
 if(word(h+4)<word(h+14)||word(h+4)>=extent||word(h+12)+480u>word(h+14)) return -1;
 if(h[0]==3&&extent>128*1024u) return -1;
 return 0;
}
void *neo_open_story(const NeoStorySource *source) {
 if(neo_validate_story(source)) return NULL;
 Handle *h=allocate(); if(!h) return NULL;
 h->source=*source; strcpy(h->name,"story");
 h->file.fileaccess=FILEACCESS_READ;h->file.filetype=FILETYPE_DATA;
 neo_memory.story_bytes=source->length; return &h->file;
}
static z_file *open_file(char *name,int type,int access) {
 if(!name||!name[0]||strlen(name)>15||strchr(name,'/')||strchr(name,'\\')||!strcmp(name,"story")) return NULL;
 uint16_t id=0;
 /* Save names are applet-local. Native record IDs are opaque. */
 for(uint32_t i=1;i<65536;++i) {
  char found[16];
  if(i==FILE_ID_CLIPBOARD||(i>=0xfc&&i<=0xff)) continue;
  if(FileAccessName(i,found,0)&&!strcmp(found,name)) {id=i;break;}
 }
 if(story_id && id==story_id) return NULL;
 if(!id&&access!=FILEACCESS_READ) {int32_t r=FileCreate(0,name,0,512);if(r<0)return NULL;id=r;}
 if(!id)return NULL;
 Handle *h=allocate();if(!h)return NULL;
 h->id=id;strcpy(h->name,name);h->file.filetype=type;h->file.fileaccess=access;
 if(access==FILEACCESS_WRITE) {
  if(FileOpen(id,FILE_OPEN_REWIND)<0||FileSetCurrentLength(0)<0) {h->used=false;return NULL;}
 }
 if(access==FILEACCESS_APPEND) { int32_t n=FileQuerySize(id);if(n<0){h->used=false;return NULL;}h->pos=n; }
 return &h->file;
}
static int close_file(z_file *f) { ((Handle*)f->file_object)->used=false;return 0; }
static size_t read_bytes(void *buf,size_t n,z_file *f) {
 Handle *h=f->file_object; size_t got;
 int32_t measured=h->source.read?(int32_t)h->source.length:FileQuerySize(h->id);
 if(measured<0)return 0;
 uint32_t len=measured;
 if(h->pos>=len)return 0;if(n>len-h->pos)n=len-h->pos;
 got=h->source.read?h->source.read(h->source.context,h->pos,buf,n):native_read((void*)(uintptr_t)h->id,h->pos,buf,n);
 h->pos+=got;return got;
}
static int read_char(z_file *f) { unsigned char c;return read_bytes(&c,1,f)==1?c:-1; }
static size_t write_bytes(void *p,size_t n,z_file *f) {
 Handle *h=f->file_object;if(h->source.read||f->fileaccess==FILEACCESS_READ)return 0;
 if(FileSeek(h->id,h->pos,FILE_SEEK_START)<0)return 0;
 int32_t wrote=FileWriteBuffer(h->id,p,n,FILE_WRITE_OVERWRITE);
 if(wrote<0)return 0;h->pos+=wrote;return wrote;
}
static int write_char(int c,z_file *f) { unsigned char b=c;return write_bytes(&b,1,f)==1?b:-1; }
static int string(char *s,z_file *f) { size_t n=strlen(s);return write_bytes(s,n,f)==n?0:-1; }
static int ucs(z_ucs *s,z_file *f) { while(*s){unsigned c=*s++;if(write_char(c<128?c:'?',f)<0)return -1;}return 0; }
static int vfprint(z_file *f,char *fmt,va_list ap) { char b[256];int n=vsnprintf(b,sizeof b,fmt,ap);return n<0||n>=sizeof b?-1:(int)write_bytes(b,n,f); }
static int fprint(z_file *f,char *fmt,...) { va_list ap;va_start(ap,fmt);int n=vfprint(f,fmt,ap);va_end(ap);return n; }
static long position(z_file *f) { return ((Handle*)f->file_object)->pos; }
static int seek(z_file *f,long off,int origin) {
 Handle *h=f->file_object;
 long len=h->source.read?h->source.length:FileQuerySize(h->id);
 long base=origin==SEEK_SET?0:origin==SEEK_CUR?h->pos:origin==SEEK_END?len:-1;
 if(base<0||off < -base||off>len-base)return -1;
 h->pos=base+off;return 0;
}
static int unread(int c,z_file *f) {Handle*h=f->file_object;if(c<0||!h->pos)return -1;--h->pos;return c;}
static int flush(z_file *f) {(void)f;return 0;}
static time_t timestamp(z_file *f) {(void)f;return 0;}
static char *cwd(void) {return strdup("");}
static bool isdir(char *s) {(void)s;return false;}
static struct z_filesys_interface fs={.openfile=open_file,.closefile=close_file,
 .readchar=read_char,.readchars=read_bytes,.writechar=write_char,.writechars=write_bytes,
 .writestring=string,.writeucsstring=ucs,.fileprintf=fprint,.vfileprintf=vfprint,
 .getfilepos=position,.setfilepos=seek,.unreadchar=unread,.flushfile=flush,
 .get_last_file_mod_timestamp=timestamp,.get_cwd=cwd,.is_filename_directory=isdir};
void neo_register_storage(void) { fizmo_register_filesys_interface(&fs); }
z_file *neo_select_story(void) {
 if(selected_source.read) {story_id=0;return neo_open_story(&selected_source);}
 /* First version: explicitly tag the uploaded RAM story as 0x5a33. */
 int32_t id=FileFindByTag(0x5a33); if(id<0)return NULL; story_id=id;
 int32_t length=FileQuerySize(id);if(length<64)return NULL;
 NeoStorySource s={(void*)(uintptr_t)id,length,native_read,NULL};
 return neo_open_story(&s);
}

const NeoStorySource *neo_story_source(z_file *f) {
 Handle *h=f->file_object;return h->source.read?&h->source:NULL;
}

int neo_use_story_source(const NeoStorySource *source) {
 if(neo_validate_story(source)) return -1;
 selected_source=*source;return 0;
}
static size_t rom_read(void *context,uint32_t offset,void *out,size_t n) {
 memcpy(out,(const uint8_t*)context+offset,n);return n;
}
int neo_use_rom_story(const void *bytes,uint32_t length) {
 if(!bytes)return -1;
 NeoStorySource s={(void*)bytes,length,rom_read,bytes};
 return neo_use_story_source(&s);
}
