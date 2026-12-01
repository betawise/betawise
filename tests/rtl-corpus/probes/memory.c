extern int global;
int *address(void) { return &global; }
int indexed(int *p, unsigned i) { return p[i] + global; }
int walk(volatile int *p, unsigned n) { int s=0; while(n--) s += *p++; return s; }
