#ifndef NEO_VM_MEMORY_H
#define NEO_VM_MEMORY_H
#include <stdint.h>
#include <stddef.h>
typedef uint32_t zaddr;
#define VM_ADDR_NONE UINT32_MAX
struct z_file_struct;
uint8_t *vm_load(struct z_file_struct *file, uint32_t length);
uint8_t vm_byte(zaddr address);
uint16_t vm_word(zaddr address);
void vm_store_byte(zaddr address, uint8_t value);
void vm_store_word(zaddr address, uint16_t value);
uint8_t *vm_dynamic(zaddr address, size_t length);
void vm_read(zaddr address, void *out, size_t length);
size_t vm_string_length(zaddr address, size_t limit);
void vm_copy(zaddr to, zaddr from, int size);
size_t vm_write_file(zaddr address, size_t length, struct z_file_struct *file);
extern uint32_t vm_dynamic_bytes;
#endif
