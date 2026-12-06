#ifndef BRAINWISE_AS3000_DISPLAY_H
#define BRAINWISE_AS3000_DISPLAY_H
void bw_as_rows(char rows[4][40]);
#include "NumberHunt.h"
void bw_as_bind(uint8_t* storage);
void bw_as_draw(const BWGame* game, const BWHunt* hunt);
#endif
