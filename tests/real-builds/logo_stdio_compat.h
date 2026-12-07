/* Newlib expresses streams and some stdio calls as macros. The OS3K Logo
 * runtime supplies these exact interfaces itself, treating FILE* as opaque
 * tokens. Restore the out-of-line declarations used by that runtime. */
#include <stdio.h>
#undef stdin
#undef stdout
#undef stderr
#undef feof
#undef clearerr
#undef getc
#undef putc
extern FILE *stdin;
extern FILE *stdout;
extern FILE *stderr;
