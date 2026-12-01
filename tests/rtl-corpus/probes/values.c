unsigned narrow(unsigned char a, short b) { return a + b; }
long long wide(long long a, long long b) { return a + b; }
unsigned partial(unsigned x, unsigned char y) { return (x & ~255u) | y; }
