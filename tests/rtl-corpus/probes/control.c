int loop(int x) { int s=0; for(int i=0;i<x;i++) s += i ^ x; return s; }
extern int a(int),b(int),c(int),d(int),e(int);
int dispatch(unsigned n,int x) { switch(n) { case 0:return a(x);case 1:return b(x);case 2:return c(x);case 3:return d(x);default:return e(x); } }
