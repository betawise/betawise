#include "Settings.h"
#include "History.h"
#include <stddef.h>
#include <string.h>
_Static_assert(sizeof(WriterSettingRequest) == 12, "native setting request");
_Static_assert(offsetof(WriterSettingRequest, data) == 8, "native setting data");
/* Native setting descriptors: selected value followed by permitted bounds or
 * choices. No third-party strings or original AlphaWord code are embedded. */
const uint16_t g_writer_resources[] = {
    0x0102, 0x1010, 12,     0,      51200,  0, 512,    1,      36864,  0x0103, 0x100f, 6,
    0x1002, 0x1001, 0x1002, 0x0103, 0x8002, 6, 0x1002, 0x1001, 0x1002, 0,      0,      0};
static const AppletResource_t* cursor;
static uint16_t result[8], cursor_style;

void WriterSettings(Message_e message, WriterSettingRequest* request, uint32_t* reply) {
    const AppletResource_t* resource;
    unsigned i;
    *reply = 1;
    if(!request) return;
    if(message == MSG_SETTINGS_READ) {
        resource =
            (request->flags & 8) || !cursor ? (const AppletResource_t*)g_writer_resources : cursor;
        if(request->flags & 0x20) resource = (const AppletResource_t*)g_writer_resources;
        while(resource->type) {
            const AppletResource_t* next =
                (const AppletResource_t*)(resource->data + ((resource->length + 1) & ~1));
            if(!(request->flags & 0x20) ||
               (resource->type == request->type && resource->id == request->id)) {
                cursor = next;
                request->type = resource->type;
                request->id = resource->id;
                request->length = resource->length;
                memcpy(result, resource->data, resource->length);
                if(request->id == 0x1010) {
                    result[0] = g_max_length >> 16;
                    result[1] = g_max_length;
                } else
                    result[0] = (request->id == 0x8002 ? FileGetPasswordProtection() : cursor_style)
                                    ? 0x1001
                                    : 0x1002;
                request->data = result;
                *reply = 0;
                return;
            }
            resource = next;
        }
        request->type = 0;
        request->id = 0;
        request->length = 0;
        request->data = NULL;
        return;
    }
    if(message != MSG_SETTINGS_WRITE || !request->data) return;
    if(request->type == 0x0102 && request->id == 0x1010 && request->length == 12) {
        const uint16_t* words = request->data;
        uint32_t maximum = ((uint32_t)words[0] << 16) | words[1];
        if(maximum < 512 || maximum > 102400) return;
        g_max_length = maximum;
        for(i = 0; i < WRITER_SLOTS; ++i) {
            /* Lowering policy never truncates an existing document. */
            TextEditor_t* editor = &g_workspaces[i].editor;
            if(g_workspaces[i].loaded) {
                uint32_t content = HistoryEditorContentLength(editor);
                editor->max_length = content > maximum ? content : maximum;
            }
        }
    } else if(request->type == 0x0103 && request->length == 6 &&
              (request->id == 0x100f || request->id == 0x8002)) {
        uint16_t value = *(const uint16_t*)request->data;
        if(value != 0x1001 && value != 0x1002) return;
        if(request->id == 0x8002)
            FileSetPasswordProtection(value == 0x1001);
        else
            cursor_style = value == 0x1001;
    } else
        return;
    *reply = 0;
}
