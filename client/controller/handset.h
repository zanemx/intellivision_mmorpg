// SPDX-License-Identifier: GPL-2.0-or-later
#ifndef PARALELLIA_HANDSET_H
#define PARALELLIA_HANDSET_H
#include "SDL.h"
extern unsigned handset_buttons, handset_direction;
void handset_open(SDL_Window *parent);
void handset_close(void);
void handset_fit_game(SDL_Renderer *renderer, SDL_Rect *dest, int base_w, int base_h);
int handset_event(SDL_Event *event);
// Return and highlight what the controller reports (0 right, 1 left, active high).
unsigned handset_input(int side, unsigned bits, Uint64 cycles);
#endif
