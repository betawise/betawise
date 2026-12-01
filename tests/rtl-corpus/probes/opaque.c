int opaque(int x) { __asm__ volatile ("" : "+d"(x) : : "memory"); return x; }
extern int setjmp(void *);
int abnormal(void *p) { return setjmp(p); }
