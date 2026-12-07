struct __attribute__((packed)) S { char c; unsigned x; };
unsigned f(struct S *p) { return p->x; }
void store(struct S *p, unsigned x) { p->x = x; }
