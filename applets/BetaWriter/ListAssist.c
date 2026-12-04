#include "ListAssist.h"
#include "TextSource.h"

ListPrefix ListAssistDescribe(const TextView* view, uint32_t line_start) {
    TextReader reader = {line_start, 0};
    TextAtom atom;
    ListPrefix prefix = {0};
    uint32_t indentation = 0, digits = 0;
    int available;
    do {
        available = TextSourceNext(view, &reader, &atom);
        if(available > 0 && (atom.character == ' ' || atom.character == '\t'))
            ++indentation;
        else
            break;
    } while(indentation < 48);
    if(available <= 0) return prefix;
    if(atom.character == '-' || atom.character == '+' || atom.character == '*') {
        if(TextSourceNext(view, &reader, &atom) > 0 && atom.character == ' ') {
            prefix.kind = MARKDOWN_LIST_BULLET;
            prefix.length = indentation + 2;
        }
    } else if(atom.character >= '0' && atom.character <= '9') {
        do {
            ++digits;
            available = TextSourceNext(view, &reader, &atom);
        } while(available > 0 && atom.character >= '0' && atom.character <= '9' && digits < 7);
        if(digits <= 6 && available > 0 && (atom.character == '.' || atom.character == ')') &&
           TextSourceNext(view, &reader, &atom) > 0 && atom.character == ' ') {
            prefix.kind = MARKDOWN_LIST_NUMBERED;
            prefix.length = indentation + digits + 2;
        }
    }
    return prefix;
}
