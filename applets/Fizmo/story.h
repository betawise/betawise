#ifndef NEO_STORY_H
#define NEO_STORY_H
#include <stdint.h>
#include <stddef.h>
/* Immutable random-access source. context may identify a native RAM file,
 * a resource applet, or an archived ROM extent. No address is assumed writable
 * or stable across firmware allocation/compaction. */
typedef struct {
 void *context;
 uint32_t length;
 size_t (*read)(void *context,uint32_t offset,void *output,size_t length);
 const uint8_t *mapped; /* Stable ROM mapping only; NULL for movable RAM. */
} NeoStorySource;
struct z_file_struct;
const NeoStorySource *neo_story_source(struct z_file_struct *file);
/* Call before starting the session; provider must outlive the session. */
int neo_use_story_source(const NeoStorySource *source);
int neo_use_rom_story(const void *bytes, uint32_t length);
int neo_validate_story(const NeoStorySource *source);
void *neo_open_story(const NeoStorySource *source);
#endif
