unsigned pixel(void *p, unsigned i) { return ((unsigned short *)p)[i]; }
void set_pixel(void *p, unsigned i, unsigned c) { ((unsigned short *)p)[i] = c; }
