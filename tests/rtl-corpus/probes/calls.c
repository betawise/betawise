extern int callee(int,int,int,int,int);
int direct(int x) { return callee(x,2,3,4,5)+x; }
int indirect(int (*f)(int),int x) { return f(x)+x; }
int tail(int x) { return callee(x,2,3,4,5); }
