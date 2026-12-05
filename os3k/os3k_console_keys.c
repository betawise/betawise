#include "os3k_display_internal.h"

size_t ConsoleKeySequence(KeyMod_e key, char output[8]) {
    const char *sequence = NULL;
    size_t count = 0;
    if(key == (KeyMod_e)KEY_NONE || (key & KEY_MOD_KEY_UP)) return 0;
    key &= ~KEY_MOD_CAPS_LOCK;
    switch((unsigned)key) {
        case KEY_UP: sequence = "\033[A"; break;
        case KEY_DOWN: sequence = "\033[B"; break;
        case KEY_RIGHT: sequence = "\033[C"; break;
        case KEY_LEFT: sequence = "\033[D"; break;
        /* Preserve the extended keys already supported by MicroPython. */
        case KEY_HOME: sequence = "\033[H"; break;
        case KEY_END: sequence = "\033[F"; break;
        case KEY_DELETE: sequence = "\033[3~"; break;
        case KEY_BACKSPACE: output[0] = '\b'; return 1;
        case KEY_TAB: output[0] = '\t'; return 1;
        case KEY_ENTER: output[0] = '\r'; return 1;
        case KEY_ESC: output[0] = 27; return 1;
        case KEY_APPLETS:
            SystemHandleEvents(SYSTEM_EVENT_SPECIAL_KEYS, key);
            return 0;
        default: break;
    }
    if(sequence) {
        while(*sequence) output[count++] = *sequence++;
        return count;
    }
    int c = (uint8_t)_OS3K_TranslateKeyToChar(key & ~KEY_MOD_CTRL);
    if(key & KEY_MOD_CTRL) {
        if(c == ' ') c = 0;
        else if(c == '?') c = 127;
        else if(c >= 'a' && c <= 'z') c -= 'a' - 1;
        else if(c >= '@' && c <= '_') c &= 0x1f;
        else return 0;
    } else if(!c) return 0;
    output[0] = c;
    return 1;
}
