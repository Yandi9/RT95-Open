// SPDX-License-Identifier: MIT
#ifndef UI_H
#define UI_H
#include "x95.h"
void zero(void *p, u32 n);
void ui_reset(void);
#define START_OFF	(OPT(3) / 50u & 1u)			// the setting BOOT SND. fw/sound.c
void beep(u32 k);
void listen(u32 how);
void sweep_body(void);
void sweep_key(void);
void x_item(u32 y, u32 i, u32 chosen, u32 value_only);
void x_change(u32 i, u32 up);
#endif
