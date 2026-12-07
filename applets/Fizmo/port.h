#ifndef NEO_FIZMO_PORT_H
#define NEO_FIZMO_PORT_H
#include "vm_memory.h"
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#undef stdin
#undef stdout
#undef stderr
extern FILE *stdin, *stdout, *stderr;
void neo_session(void);
void neo_register_backend(void);
void neo_register_storage(void);
void neo_memory_reset(void);
extern volatile struct NeoMemory {
    uint32_t signature, used, peak, allocations, rejected, story_bytes;
} neo_memory;
#endif
