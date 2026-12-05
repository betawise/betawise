/* Streaming source lexer and local formatting-token normalization.
 * Positions exclude the native editor gap. No storage scales with file size. */
typedef struct {const uint8_t* data;uint32_t n,gap,size;} View;
typedef struct {uint32_t pos;uint8_t flags;} Reader;
typedef struct {uint32_t begin,text,end;uint8_t ch,before,flags;} Atom;
typedef struct {uint32_t fence,body;uint8_t base,list,code,pending,quote;} Line;
typedef struct {uint32_t caret,anchor,viewport,io,source_caret,source_anchor,source_viewport;uint16_t selected;uint8_t saved;} Marks;
static View bound_view;
static uint16_t bound_file;
static uint8_t bound_valid;
static void unbind_view(void){bound_valid=0;}
static uint16_t live_file;
static uint8_t adopt_plain;
static uint32_t cache_caret,cache_line,cache_fence;
static uint8_t cache_flags,cache_last,cache_pending,cache_eof,cache_literal,live_changed,cache_plain;
static uint8_t flags_at(const View*,uint32_t);
static int history_native(TextEditor_t*,uint32_t,uint32_t,uint32_t,int32_t*);
static uint32_t h_text_end(const View*);
static int h_is_eof(const View*,uint32_t);
static void h_note_seek(uint32_t);
static int h_run_visible(const View*,uint32_t);
static int history_local(void);
/* Neo 3.15 reserved text-byte classes; literal source needs B0 quoting. */
static int quote_source_byte(uint8_t c){return(c>=0xb0&&c<=0xbf)||c==0x81||c==0x8d||c==0x8f||c==0x9d||c==0xa7||c==0xa8||c==0xad;}
static int live_word(uint8_t c){return(c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9');}
static int live_space(uint8_t c){return !c||c==' '||c=='\t'||c=='\r'||c=='\n';}
static int live_punct(uint8_t c){return c>=33&&c<=126&&!live_word(c);}
static int view_open(View* v){
 int32_t n;
 if(ed->gap_start>ed->gap_end)return TEXT_ERROR_INVALID_TEXT;
 if(bound_valid&&bound_file==ed->file_id&&bound_view.gap==ed->gap_start&&bound_view.size==ed->gap_end-ed->gap_start){*v=bound_view;return 0;}
 n=FileQuerySize(ed->file_id);
 if(n<0)return TEXT_ERROR_FILE;
 v->data=FileBindState(ed->file_id,0,0,0,0);v->gap=ed->gap_start;v->size=ed->gap_end-ed->gap_start;
 if(!v->data||ed->gap_end>(uint32_t)n)return TEXT_ERROR_FILE;
 v->n=n-v->size;bound_view=*v;bound_file=ed->file_id;bound_valid=1;return 0;
}
static uint32_t logical(uint32_t p){return p>=ed->gap_end?p-(ed->gap_end-ed->gap_start):p>ed->gap_start?ed->gap_start:p;}
static uint32_t physical(uint32_t p){return p>=ed->gap_start?p+(ed->gap_end-ed->gap_start):p;}
static inline __attribute__((always_inline)) uint8_t at(const View* v,uint32_t p){return v->data[p>=v->gap?p+v->size:p];}
/* Returns zero at EOF, positive for a character, negative for foreign structure. */
static int next(const View* v,Reader* r,Atom* a){
 uint8_t c,m;a->begin=r->pos;a->before=r->flags;
 while(r->pos<v->n){
  c=at(v,r->pos);
  if(c==0xbf){
   uint32_t n;if(r->pos+3>=v->n)return -1;n=at(v,r->pos+1);
   if(n<4||r->pos+n>v->n||at(v,r->pos+n-2)!=n||at(v,r->pos+n-1)!=c)return -1;
   r->pos+=n;
   a->begin=r->pos;a->before=r->flags;continue;
  }
  if(c==0x8f){++r->pos;a->begin=r->pos;a->before=r->flags;continue;} /* inserted hard word wrap */
  if(c==0xb1||c==0xb2){
   if(r->pos+2>=v->n||at(v,r->pos+2)!=c)return -1;
   m=at(v,r->pos+1);if(m&~13)return -1;
   if(c==0xb1)r->flags|=m;else r->flags&=~m;r->pos+=3;if(m&1){a->begin=r->pos;a->before=r->flags;}continue;
  }
  a->text=r->pos;
  if(c==0xb0){if(r->pos+2>=v->n||at(v,r->pos+2)!=c)return -1;c=at(v,r->pos+1);r->pos+=3;}
  else{if(c==0xa7||c==0xa8||c==0x9d)return -1;++r->pos;if(c==0x81)c=' ';}
  if((c<32&&c!='\r'&&c!='\n'&&c!='\t')||c==127)return -1;
  if(r->flags&1){a->begin=r->pos;a->before=r->flags;continue;}
  a->ch=c;a->end=r->pos;a->flags=r->flags;++g_perf.decoded;return 1;
 }
 a->text=a->end=r->pos;a->ch=0;a->flags=r->flags;return 0;
}
/* Reverse source traversal ignores only the verified three-byte token subset. */
static int previous(const View* v,uint32_t* p,uint8_t* c){
 uint8_t b;
 while(*p){
  b=at(v,*p-1);
  if(b==0xbf){uint32_t n;if(*p<4)return -1;n=at(v,*p-2);if(n<4||n>*p||at(v,*p-n)!=b||at(v,*p-n+1)!=n)return -1;
#if BW_HISTORY >= 2
   if(at(v,*p-n+2)=='E'){
    uint32_t q=*p-n;if(n!=13)return -1;
    /* A visible end packet carries its own identity: no reverse body scan. */
    if(h_run_visible(v,q)){*p=q;continue;}
    while(q){uint8_t x=at(v,q-1);
     if(x==0xbf){uint32_t len;if(q<4)return -1;len=at(v,q-2);if(len<4||len>q||at(v,q-len)!=0xbf||at(v,q-len+1)!=len)return -1;
      if(at(v,q-len+2)=='N'){*p=q-len;break;}q-=len;
     }else if(x==0xb0||x==0xb1||x==0xb2){if(q<3)return -1;q-=3;}else --q;
    }if(!q)return -1;continue;
   }
#endif
   *p-=n;continue;
  }
  if(b==0x8f){--*p;continue;}
  if(b==0xb1||b==0xb2){
   if(*p<3||at(v,*p-3)!=b||(at(v,*p-2)&~13))return -1;
   *p-=3;continue;
  }
  if(b==0xb0){if(*p<3||at(v,*p-3)!=b)return -1;*c=at(v,*p-2);*p-=3;return 1;}
  if(b==0xa7||b==0xa8||b==0x9d)return -1;
  --*p;*c=b==0x81?' ':b;return 1;
 }
 return 0;
}
static uint32_t line_start(const View* v,uint32_t p){
 uint32_t before;uint8_t c;int ok;
 while(p){before=p;ok=previous(v,&p,&c);if(ok<=0)return 0;if(c=='\r'||c=='\n')return before;}
 return 0;
}
/* A line summary needs only counters, even for arbitrarily long paragraphs. */
static Line line_info(const View* v,uint32_t pos,uint32_t fence){
 Reader r={pos,0};Atom a;Line l={fence,0,0,0,0,0,0};
 uint32_t lead=0,run=0,digits=0;uint8_t c=0,sep=0;int ok,only=1,has_tick=0;
 while((ok=next(v,&r,&a))>0&&(a.ch==' '||a.ch=='\t'))++lead;
 if(ok<=0||a.ch=='\r'||a.ch=='\n'){l.code=fence!=0;l.pending=1;return l;}
 c=a.ch;
 if(c=='`'&&lead<=3){
  do{++run;ok=next(v,&r,&a);}while(ok>0&&a.ch=='`');
  while(ok>0&&a.ch!='\r'&&a.ch!='\n'){
   if(a.ch!=' '&&a.ch!='\t')only=0;if(a.ch=='`')has_tick=1;ok=next(v,&r,&a);
  }
  if(fence){l.code=1;if(run>=fence&&only)l.fence=0;return l;}
  if(run>=3&&!has_tick){l.code=1;l.fence=run;return l;}
 }
 if(fence){l.code=1;return l;}
 r.pos=pos;r.flags=0;
 do{ok=next(v,&r,&a);}while(ok>0&&(a.ch==' '||a.ch=='\t'));
 if(ok<=0)return l;
 c=a.ch;
 if(c=='#'){
  do{++run;ok=next(v,&r,&a);}while(ok>0&&a.ch=='#'&&run<7);
  if(run<=6&&ok<=0)l.pending=1;
  if(run<=6&&ok>0&&a.ch==' '){ok=next(v,&r,&a);l.pending=ok<=0||a.ch=='\r'||a.ch=='\n';if(!l.pending)l.base=4;}
 }else if(c=='>'){
  ok=next(v,&r,&a);if(ok<=0)l.pending=1;
  if(ok>0&&a.ch==' '){l.base=8;l.quote=1;l.body=lead+2;}
 }else if(c=='-'||c=='+'||c=='*'){
  ok=next(v,&r,&a);if(ok<=0)l.pending=1;
  if(ok>0&&a.ch==' '){l.list=1;l.body=lead+2;}
 }else if(c>='0'&&c<='9'){
  do{++digits;ok=next(v,&r,&a);}while(ok>0&&a.ch>='0'&&a.ch<='9'&&digits<7);
  sep=a.ch;if(digits<=6&&ok>0&&(sep=='.'||sep==')')&&next(v,&r,&a)>0&&a.ch==' '){l.list=2;l.body=lead+digits+2;}
 }
 return l;
}
/* Lightweight source traversal: no Atom construction, lookahead or per-glyph
 * diagnostic writes. The gap and verified native controls remain explicit. */
static inline __attribute__((always_inline)) int scan_char(const View* v,uint32_t* pos,uint8_t* flags){
 while(*pos<v->n){
  uint32_t p=*pos;uint8_t c=at(v,p++),m;
  if(c==0xbf){uint32_t n;if(p+2>=v->n)return -1;n=at(v,p);if(n<4||*pos+n>v->n||at(v,*pos+n-2)!=n||at(v,*pos+n-1)!=c)return -1;*pos+=n;continue;}
  if(c==0x8f){*pos=p;continue;}
  if(c==0xb1||c==0xb2){if(p+1>=v->n||at(v,p+1)!=c)return -1;m=at(v,p);if(m&~13)return -1;if(c==0xb1)*flags|=m;else *flags&=~m;*pos=p+2;continue;}
  if(c==0xb0){if(p+1>=v->n||at(v,p+1)!=c)return -1;c=at(v,p);p+=2;}
  else if(c==0xa7||c==0xa8||c==0x9d)return -1;
  *pos=p;if(c==0x81)c=' ';
  if((c<32&&c!='\r'&&c!='\n'&&c!='\t')||c==127)return -1;
  if(!(*flags&1))return c+1;
 }return 0;
}
/* Only backtick-led lines can change the inherited Markdown fence state.
 * Inline emphasis, headings and lists are paragraph-local. */
static inline __attribute__((always_inline)) const uint8_t* ascii_span(const uint8_t*,const uint8_t*,int);
static int context(const View* v,uint32_t end,uint32_t* fence,uint8_t* flags){
 uint32_t p=0,start=0,lead=0,f=0,pending=0;uint8_t native=0;int c,prefix=1;WORK(20);
 if(adopt_plain){*fence=0;*flags=0;WORK(21);return 0;}
 /* With no backtick in the prefix, fenced-code state is necessarily zero.
  * Scan ASCII spans without even interpreting paragraph boundaries. Native
  * controls still use the checked decoder; a backtick selects the full pass. */
 {uint32_t q=0;uint8_t fl=0;int slow=0;
  while(q<end){uint32_t limit=q<v->gap&&v->gap<end?v->gap:end;
   const uint8_t* text=v->data+q+(q>=v->gap?v->size:0);
   {const uint8_t* after=ascii_span(text,text+limit-q,1);q+=after-text;}
   if(slow||q>=end)break;if(q==limit)continue;
   if(at(v,q)=='`'){slow=1;break;}
   c=scan_char(v,&q,&fl);if(c<0||c=='`'+1){slow=1;break;}if(!c)break;
  }
  if(!slow){*fence=0;*flags=fl;WORK(21);return 0;}
 }

 while(p<end){
  /* Scan ordinary line bodies directly within one contiguous side of the gap.
   * Controls and line boundaries go through the checked slow path. */
  if(!prefix&&!(native&1)){
   uint32_t limit=p<v->gap&&v->gap<end?v->gap:end;
   const uint8_t* q=v->data+p+(p>=v->gap?v->size:0);
   while(p<limit){uint8_t b=*q;if(b>=0x80||b=='\r'||b=='\n'||b<32&&b!='\t')break;++q;++p;}
   if(p>=end)break;
  }
  c=at(v,p);
  if(c<0x80){++p;if((c<32&&c!='\r'&&c!='\n'&&c!='\t')||c==127)break;if(native&1)continue;}
  else{c=scan_char(v,&p,&native);if(c<=0)break;--c;}
  if(c=='\r'||c=='\n'){f=pending;start=p;prefix=1;lead=0;}
  else if(prefix){if(c==' '||c=='\t'){if(++lead>3)prefix=0;}
   else{prefix=0;if(c=='`'){Line l=line_info(v,start,f);pending=l.fence;}}}
 }
 *fence=f;*flags=native;WORK(21);return 0;
}
static void adjust_mark(uint32_t* p,uint32_t atpos,uint32_t removed,uint32_t added){
 if(*p>=atpos+removed&&(*p>atpos||removed))*p=*p-removed+added;
 else if(*p>atpos)*p=atpos;
}
static int seek_logical(uint32_t p,int draw){
 TextScan_t s;if(TextScanInit(ed,&s,TEXT_POSITION_START))return TEXT_ERROR_FILE;
 s.offset=physical(p);unbind_view();{int e=TextEditorSetScanPosition(&s,draw);unbind_view();if(!e)h_note_seek(p);return e;}
}
/* Validate a pure ASCII span using advancing pointers, not a logical-index
 * address calculation and character-count update for every byte. */
static inline __attribute__((always_inline)) const uint8_t* ascii_span(const uint8_t* p,const uint8_t* end,int fence){
 while(p<end){uint8_t c=*p;if(c>=127||fence&&c=='`'||c<32&&c!='\r'&&c!='\n'&&c!='\t')break;++p;}return p;
}
static uint32_t ascii_end(const View* v,uint32_t p,uint32_t end){
 uint32_t limit=p<v->gap&&v->gap<end?v->gap:end;
 const uint8_t* q=v->data+p+(p>=v->gap?v->size:0);
 return p+(ascii_span(q,q+limit-p,0)-q);
}
/* Ordinary word/space spans cannot change Markdown state. Keep them out of
 * the per-glyph Atom/normalization pipeline when their native face is right. */
static inline __attribute__((always_inline)) int plain_letter(uint8_t c){return c==' '||(uint8_t)(c-'a')<=25||(uint8_t)(c-'A')<=25||(uint8_t)(c-'0')<=9;}
static uint32_t markdown_span(const View* v,uint32_t p){
 uint32_t end=p<v->gap?v->gap:v->n;const uint8_t* q=v->data+p+(p>=v->gap?v->size:0);const uint8_t* begin=q;const uint8_t* stop=q+end-p;
 while(q<stop&&plain_letter(*q))++q;return q-begin;
}
static uint32_t source_index(const View* v,uint32_t pos){
 uint32_t p=0,n=0;uint8_t flags=0;if(pos>v->n)pos=v->n;
 while(p<pos){
  uint32_t limit=p<v->gap&&v->gap<pos?v->gap:pos;
  const uint8_t* q=v->data+p+(p>=v->gap?v->size:0);
  {const uint8_t* stop=ascii_span(q,q+limit-p,0);uint32_t take=stop-q;p+=take;if(!(flags&1))n+=take;}
  if(p==pos)break;
  if(p==limit)continue;
  if(scan_char(v,&p,&flags)<=0)break;if(p<=pos)++n;
 }return n;
}
static uint32_t source_position(const View* v,uint32_t n){
 uint32_t p=0;uint8_t flags=0;
 while(n&&p<v->n){
  uint32_t limit=p<v->gap?v->gap:v->n;
  const uint8_t* q=v->data+p+(p>=v->gap?v->size:0);
  {uint32_t take=limit-p;if(!(flags&1)&&take>n)take=n;const uint8_t* stop=ascii_span(q,q+take,0);take=stop-q;p+=take;if(!(flags&1))n-=take;}
  if(!n)break;if(p==limit)continue;if(scan_char(v,&p,&flags)<=0)break;--n;
 }return p;
}
static uint32_t adopt_count(const View* v){
 uint32_t p=0;adopt_plain=0;
 while(p<v->n){uint32_t end=p<v->gap?v->gap:v->n;const uint8_t* q=v->data+p+(p>=v->gap?v->size:0);const uint8_t* stop=ascii_span(q,q+end-p,1);p+=stop-q;if(p<end)return source_index(v,v->n);}
 adopt_plain=1;return v->n;
}
/* File routines shift the actual bytes, including the untouched editor gap.
 * Only its two physical boundaries need translating for metadata before it. */
static int delete_controls(uint32_t pos,uint32_t n){
 uint32_t part;int32_t result;unbind_view();
 if(pos<ed->gap_start&&pos+n>ed->gap_start){
  part=pos+n-ed->gap_start;
  if(FileSeek(ed->file_id,ed->gap_end,FILE_SEEK_START)<0)return TEXT_ERROR_FILE;
  result=FileDeleteAtPosition(part);if(result!=(int32_t)part)return TEXT_ERROR_FILE;n-=part;
 }
 if(n){
  uint32_t raw=physical(pos);int before=raw<ed->gap_start;
  if(FileSeek(ed->file_id,raw,FILE_SEEK_START)<0)return TEXT_ERROR_FILE;
  result=FileDeleteAtPosition(n);if(result!=(int32_t)n)return TEXT_ERROR_FILE;
  if(before){ed->gap_start-=n;ed->gap_end-=n;}
 }
 return 0;
}
static int insert_controls(uint32_t pos,const uint8_t* bytes,uint32_t n){
 uint32_t raw=physical(pos);int before=raw<ed->gap_start;unbind_view();
 /* Keep a native A7 sentinel. An empty nonzero-offset gap is not a valid
  * editable gap: native normalization can rediscover it at the wrong offset. */
 if(pos==ed->gap_start&&ed->gap_start<ed->gap_end&&n<ed->gap_end-ed->gap_start&&!ed->form_end){
  View v;uint32_t c=logical(ed->caret_offset),a=logical(ed->selection_anchor),w=logical(ed->viewport_offset),i;
  if(view_open(&v))return TEXT_ERROR_FILE;
  for(i=0;i<n;++i)((uint8_t*)v.data)[pos+i]=bytes[i];
  ed->gap_start+=n;unbind_view();
  ed->caret_offset=physical(c);ed->selection_anchor=physical(a);ed->viewport_offset=physical(w);
  return 0;
 }
 if(FileSeek(ed->file_id,raw,FILE_SEEK_START)<0)return TEXT_ERROR_FILE;
 if(FileWriteBuffer(ed->file_id,bytes,n,FILE_WRITE_INSERT)!=(int32_t)n)return TEXT_ERROR_FILE;
 if(before){ed->gap_start+=n;ed->gap_end+=n;}return 0;
}
static int overwrite_controls(uint32_t pos,const uint8_t* bytes,uint32_t n){
 View v;uint32_t i;if(view_open(&v)||pos>v.n||n>v.n-pos)return TEXT_ERROR_FILE;
 /* Metadata overwrites cannot resize/relocate the file. Write the bound RAM
  * directly, preserving the editor gap and the native sequential I/O cursor. */
 for(i=0;i<n;++i)((uint8_t*)v.data)[pos+i>=v.gap?pos+i+v.size:pos+i]=bytes[i];
 return 0;
}
/* Verified Neo 3.15 private incremental layout: starts at retained viewport.
 * Public SetScanPosition always lays out from byte zero. */
static int local_layout(void){
 int e;if(*(volatile uint32_t*)0x42b5d0!=0x48e73f3aUL)return TEXT_ERROR_INVALID_TEXT;
 unbind_view();e=((int32_t(*)(TextEditor_t*,uint32_t))0x42b5d0)(ed,0);unbind_view();return e;
}
static int refresh_editor(void){int e;unbind_view();e=TextEditorRefresh(ed);unbind_view();return e;}
static int normalize(View* v,const Atom* a,uint8_t desired,Marks* marks,uint32_t* delta_out){
 uint8_t bytes[6] __attribute__((aligned(2))),clear=a->before&~desired,set=desired&~a->before;
 uint32_t n=0,i,old=a->text-a->begin,oldsize=v->n;int err;
 if(clear){bytes[n++]=0xb2;bytes[n++]=clear;bytes[n++]=0xb2;}
 if(set){bytes[n++]=0xb1;bytes[n++]=set;bytes[n++]=0xb1;}
 *delta_out=0;
 if(old==n){for(i=0;i<n&&at(v,a->begin+i)==bytes[i];++i){}if(i==n)return 0;}
 if(ed->max_length&&oldsize-old+n>ed->max_length)return TEXT_ERROR_NO_SPACE;
 if(!marks->saved&&history_local()&&!marks->selected){marks->saved=2;}
 if(!marks->saved){
  marks->source_caret=source_index(v,marks->caret);marks->source_anchor=source_index(v,marks->anchor);marks->source_viewport=source_index(v,marks->viewport);marks->saved=1;
 }
 /* TextScanDelete preserves region semantics, so removing a style control can
  * recreate it. Byte-level metadata surgery is required to change that style.
  * Source glyphs are never copied, deleted or rewritten by this function. */
 /* Grow before changing existing controls, so an allocation failure leaves the
  * old group intact. Equal-size changes are pure overwrites, not file shifts. */
 if(n>old){
  if((err=insert_controls(a->begin+old,bytes+old,n-old)))return err;
  if(old&&(err=overwrite_controls(a->begin,bytes,old)))return err;
 }else{
  if(n&&(err=overwrite_controls(a->begin,bytes,n)))return err;
  if(old>n&&(err=delete_controls(a->begin+n,old-n)))return err;
 }
 if((err=view_open(v)))return err;
 if(v->n!=oldsize-old+n)return TEXT_ERROR_INVALID_TEXT;
 adjust_mark(&marks->caret,a->begin,old,n);adjust_mark(&marks->anchor,a->begin,old,n);
 adjust_mark(&marks->viewport,a->begin,old,n);adjust_mark(&marks->io,a->begin,old,n);
 ed->caret_offset=physical(marks->caret);ed->selection_anchor=physical(marks->anchor);ed->viewport_offset=physical(marks->viewport);
 *delta_out=n-old;++g_perf.rewrites;live_changed=1;return 0;
}
static int format_from(uint32_t start,int through_end){
 if(BW_PLAIN)return 0;
 View v;Reader r;Atom a,look;Marks marks;Line line;uint32_t fence=0,linepos=start,index=0,runleft=0,ticks=0;
 uint32_t count,j,delta;uint8_t flags=0,state=0,under=0,before=0,desired=0,ch,after,mask,runflags=0;int ok,err,escaped=0,at_end,plain=1;
 if(ed->read_only)return TEXT_ERROR_READ_ONLY;
 if((err=view_open(&v)))return err;
 marks.caret=logical(ed->caret_offset);marks.anchor=logical(ed->selection_anchor);marks.selected=ed->selection_state;marks.saved=0;
 marks.viewport=logical(ed->viewport_offset);{int32_t p=FileTell(ed->file_id);marks.io=p<0?0:logical(p);}
 at_end=marks.caret==v.n;
 if(live_file==ed->file_id&&cache_eof&&start==cache_line)fence=cache_fence;
 else context(&v,start,&fence,&flags);
 r.pos=start;r.flags=flags;line=line_info(&v,start,fence);
 live_changed=0;
 for(;;){
  ok=next(&v,&r,&a);if(ok<0){g_probe.done=504;return TEXT_ERROR_INVALID_TEXT;}ch=a.ch;
  if(!ok){
   desired=line.code||ticks?0:state|under|line.base;
#if BW_HISTORY >= 2
   /* Inline run boundaries own their style reset; no tokens outside runs. */
   delta=0;
#else
   a.begin=a.text=h_text_end(&v);a.before=r.flags;
   if((err=normalize(&v,&a,desired,&marks,&delta)))return err;
#endif
   if(at_end)marks.caret=v.n;
   cache_plain=plain;cache_flags=desired;cache_pending=line.pending;cache_line=linepos;cache_fence=fence;cache_literal=line.code||ticks;break;
  }
  desired=line.code||ticks?0:state|under|line.base;
  if(!escaped&&!runleft&&!(line.quote&&index<line.body)&&plain_letter(ch)&&a.begin==a.text&&a.flags==desired){
   uint32_t take=markdown_span(&v,r.pos);r.pos+=take;index+=take+1;g_perf.parsed+=take+1;g_perf.decoded+=take;before=take?at(&v,r.pos-1):ch;continue;
  }
  if(ch=='*'||ch=='_'||ch=='`'||ch=='\\'||ch=='#'||ch=='>'||ch=='-'||ch=='+')plain=0;
  desired=line.code||ticks?0:state|under|line.base;
  if(ch=='\r'||ch=='\n')desired=0;
  else if(line.code)desired=0;
  else if(runleft){desired=runflags;--runleft;}
  else if(ch=='`'&&!escaped){
   Reader q=r;count=1;while(next(&v,&q,&look)>0&&look.ch=='`')++count;
   if(!ticks)ticks=count;else if(ticks==count)ticks=0;runleft=count-1;desired=runflags=0;
  }else if(ticks)desired=0;
  else if(line.quote&&index<line.body)desired=0;
  else if(line.list==1&&ch=='*'&&index==line.body-2)desired=0;
  else if((ch=='*'||ch=='_')&&!escaped){
   Reader q=r;count=1;after=0;
   while((j=next(&v,&q,&look))>0&&look.ch==ch)++count;
   if(j)after=look.ch;
   if(count<=3){
    mask=count==1?8:count==2?4:12;
    if(ch=='*'){state^=mask;desired=0;}
    else{
     int left=!live_space(after)&&(!live_punct(after)||live_space(before)||live_punct(before));
     int right=!live_space(before)&&(!live_punct(before)||live_space(after)||live_punct(after));
     int open=(left&&(!right||live_punct(before)))||(!after&&(live_space(before)||live_punct(before)));
     int close=right&&(!left||live_punct(after));
     if(((under&mask)==mask&&close)||open){under^=mask;desired=0;}
    }
   }
   runleft=count-1;runflags=desired;
  }
  if((err=normalize(&v,&a,desired,&marks,&delta)))return err;
  r.pos+=delta;r.flags=desired;
  ++g_perf.parsed;++index;escaped=ch=='\\'&&!escaped;before=ch;
  if(ch=='\r'||ch=='\n'){
   if(!through_end)break;
   fence=line.fence;linepos=r.pos;line=line_info(&v,r.pos,fence);index=runleft=ticks=state=under=0;before=0;escaped=0;plain=1;
  }
 }
 if(live_changed){
  FileSeek(ed->file_id,physical(marks.io),FILE_SEEK_START);
  ed->selection_state=0;
  if(marks.saved==2){
   ed->caret_offset=physical(marks.caret);ed->viewport_offset=physical(marks.viewport);
   if((err=local_layout()))return err;
  }else{
  if((err=refresh_editor()))return err;
  if((err=view_open(&v)))return err;
  /* Native reflow can add/remove 8F word-wrap markers. Source ordinals, not
   * raw byte deltas, keep the caret and selection on their original text. */
  marks.caret=at_end?v.n:source_position(&v,marks.source_caret);
  marks.anchor=source_position(&v,marks.source_anchor);
  marks.viewport=source_position(&v,marks.source_viewport);
  ed->viewport_offset=physical(marks.viewport);ed->viewport_scan_flags=flags_at(&v,marks.viewport);
  if((err=seek_logical(marks.caret,0)))return err;
  if(marks.selected){
   if((err=view_open(&v)))return err;
   ed->selection_anchor=physical(marks.anchor);ed->selection_flags=flags_at(&v,marks.anchor);ed->selection_state=marks.selected;
   if((err=seek_logical(marks.caret,1)))return err;
  }
  }
 }
 if((err=view_open(&v)))return err;
 live_file=ed->file_id;cache_caret=logical(ed->caret_offset);{Reader tail={cache_caret,ed->caret_scan_flags};Atom last;cache_eof=next(&v,&tail,&last)==0;}
 if(cache_eof)cache_line=line_start(&v,cache_caret);
 {uint32_t p=cache_caret;cache_last=0;previous(&v,&p,&cache_last);}
 return 0;
}
static int live_restyle(void){return format_from(0,1);}
static void live_observe(void){
 View v;uint32_t p=0,n=0;uint8_t flags=0;int c;
 if(view_open(&v))return;
 g_probe.length=FileQuerySize(ed->file_id);g_probe.caret=ed->caret_offset;g_probe.gap_start=ed->gap_start;g_probe.gap_end=ed->gap_end;
 g_probe.caret_flags=ed->caret_scan_flags;g_probe.viewport=ed->viewport_offset;g_probe.selected=ed->selection_state;
 while(n<255&&(c=scan_char(&v,&p,&flags))>0)g_probe.source[n++]=c-1;
 g_probe.source[n]=0;g_probe.source_length=n;
}
#include "History.inc"
#include "Editing.inc"
