extern int global;
int probe(int x) { return x > 3 ? global + x : x - 1; }
