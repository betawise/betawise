#include "os3k_applet.h"
#include "os3k_dialog.h"
#include "os3k_file.h"
#include "os3k_markup.h"
#include "os3k_stdlib.h"

/* ELF uses hidden A0 storage; these six ROM calls use hidden A1 instead.
 * Private entry thunks load A1 from a trailing explicit output argument.
 * Return a normal ELF aggregate and normalize the ROM's undefined success
 * offset and padding. These are the only remaining aggregate ABI adapters. */
extern void _OS3K_CallMarkupParse(const char* begin, const char* end,
                                        MarkupElement_t* elements, int8_t capacity,
                                        MarkupFilter_t filter, MarkupResult_t* result);
extern void _OS3K_CallMarkupGetAttribute(const MarkupElement_t* element,
                                               const char* name, char* output,
                                               int16_t capacity, int16_t* length, MarkupResult_t* result);
extern void _OS3K_CallMarkupGetText(const MarkupElement_t* element,
                                          char* output, int16_t capacity, int16_t* length, MarkupResult_t* result);
extern void _OS3K_CallMarkupFindElements(const MarkupElement_t* parent,
                                               const char* path, MarkupElement_t* elements,
                                               int8_t capacity, int8_t* count, MarkupResult_t* result);
extern void _OS3K_CallMarkupGetChildAttribute(const MarkupElement_t* parent,
                                                    const char* path, const char* name,
                                                    char* output, uint32_t ignored,
                                                    int16_t* length, MarkupResult_t* result);
extern void _OS3K_CallMarkupGetChildText(const MarkupElement_t* parent,
                                               const char* path, char* output,
                                               int16_t capacity, int16_t* length, MarkupResult_t* result);

static MarkupResult_t normalizeMarkupResult(MarkupResult_t native) {
    MarkupResult_t result = {native.status, 0, 0};

    if (native.status != MARKUP_OK) {
        result.offset = native.offset;
    }
    return result;
}

MarkupResult_t MarkupParse(const char* begin, const char* end,
                           MarkupElement_t* elements, int8_t capacity,
                           MarkupFilter_t filter) {
    MarkupResult_t native;
    _OS3K_CallMarkupParse(begin, end, elements, capacity, filter, &native);
    return normalizeMarkupResult(native);
}

MarkupResult_t MarkupGetAttribute(const MarkupElement_t* element, const char* name,
                                  char* output, int16_t capacity, int16_t* length) {
    MarkupResult_t native;
    _OS3K_CallMarkupGetAttribute(element, name, output,
                                                          capacity, length, &native);
    return normalizeMarkupResult(native);
}

MarkupResult_t MarkupGetText(const MarkupElement_t* element, char* output,
                             int16_t capacity, int16_t* length) {
    MarkupResult_t native;
    _OS3K_CallMarkupGetText(element, output, capacity, length, &native);
    return normalizeMarkupResult(native);
}

MarkupResult_t MarkupFindElements(const MarkupElement_t* parent, const char* path,
                                  MarkupElement_t* elements, int8_t capacity,
                                  int8_t* count) {
    MarkupResult_t native;
    _OS3K_CallMarkupFindElements(parent, path, elements,
                                                          capacity, count, &native);
    return normalizeMarkupResult(native);
}

MarkupResult_t MarkupGetChildAttribute(const MarkupElement_t* parent, const char* path,
                                       const char* name, char output[18], int16_t* length) {
    MarkupResult_t native;
    _OS3K_CallMarkupGetChildAttribute(parent, path, name,
                                                               output, 0, length, &native);
    return normalizeMarkupResult(native);
}

MarkupResult_t MarkupGetChildText(const MarkupElement_t* parent, const char* path,
                                  char* output, int16_t capacity, int16_t* length) {
    MarkupResult_t native;
    _OS3K_CallMarkupGetChildText(parent, path, output,
                                                          capacity, length, &native);
    return normalizeMarkupResult(native);
}
