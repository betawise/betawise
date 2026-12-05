#include "os3k_display_internal.h"

static struct {
    char key[8];
    uint8_t key_index, key_count;
} input;

void _ConsoleInputReset(void) {
    input.key_index = input.key_count = 0;
}

int getchar(void) { return _ConsoleGetChar(); }

int _ConsoleGetChar(void) {
    if(input.key_index < input.key_count) return (uint8_t)input.key[input.key_index++];
    int c = ConsoleReadPending();
    if(c >= 0) return c;
    for(;;) {
        while(!IsKeyReady()) ScanKeyboard();
        input.key_count = ConsoleKeySequence(GetKey(false), input.key);
        if(input.key_count) { input.key_index = 1; return (uint8_t)input.key[0]; }
    }
}

int fgetc(FILE* stream) {
    return stream == stdin ? _ConsoleGetChar() : _OS3K_fgetc(stream);
}

int getc(FILE* stream) { return fgetc(stream); }

char* fgets(char* str, int size, FILE* stream) {
    if(size <= 0) return NULL;
    int n = 0;
    while(n + 1 < size) {
        int c = fgetc(stream);
        if(c < 0) { if(!n) return NULL; break; }
        str[n++] = c;
        if(c == '\n' || c == '\r') break;
    }
    str[n] = 0;
    return str;
}
