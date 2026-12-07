#ifndef NEO_ADAPTER_H
#define NEO_ADAPTER_H
#include <stdint.h>
#include <stdbool.h>
void neo_dimensions(int *, int *);
void neo_cursor(int, int, bool);
void neo_cell(int, int, unsigned, bool);
int neo_key(void);
uint32_t neo_seconds(void);
#endif
