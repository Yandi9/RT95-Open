// SPDX-License-Identifier: MIT
// Addresses in the stock front-panel firmware LCD V1.41 (20231202), and the state rt95-open keeps in unused memory.
#ifndef STOCK_H
#define STOCK_H
#include "x95.h"

#define V8(a)		(*(volatile u8 *)(a))
#define V16(a)		(*(volatile u16 *)(a))
#define V32(a)		(*(volatile u32 *)(a))
#define FN(a, ret, ...)	((ret (*)(__VA_ARGS__))((a) | 1u))

// Stock routines
extern void s_send(u32);			// send one frame to the RF board, wait for its ack
extern void s_delay(u32);			// sleep, 5 ms ticks
extern void x_off(void);			// draw everything again
extern void s_redraw(u32);
extern void s_wait(u32, u32);
extern void s_touch(void);
extern void s_ch_step(u32, u32);
extern void s_scan_stop(void);
extern void s_dir_toggle(void);
extern void s_tx_check(u8 *);
extern u32 s_textbox(u32, u32, u32, u32, u32, const char *, u32, u32);
extern u32 s_text(u32, u32, u32, const char *, u32, u32);
extern u32 s_center(u32, u32, u32, u32, const char *, u32, u32);
extern void s_fill(u32, u32, u32, u32, u32);	// x0, y0, x1, y1, colour
extern u32 s_width(u32, u32);		// widest a character can be: code - 0x20, font
extern u32 s_step_occ(u32, u32);
extern u32 s_step_scan(u32, u32);

// Stock state
#define LISTEN		V8(0x2000005Cu)		// to the RF board. bit 0: measure and open the squelch, bit 1: speaker off, except for its own sounds
#define SCREEN		V8(0x20000114u)		// 8 channel screen, 13 pop-up, 6 PC mode
#define POPUP_VAL	V8(0x200000EBu)
#define ASKED		V32(0x20000110u)		// what is to be drawn again, until the display task takes it
#define FLAGS		V32(0x2000010Cu)		// what to draw again
#define TXFLAGS		V8(0x20000078u)
#define TICKS		V32(0x20000334u)
#define SCANNING	V8(0x200002C8u)		// 1 memory scan, 2 VFO scan
#define SCAN_HELD	V8(0x200002CCu)
#define STATUS2		V8(0x20000054u)		// bit 4: carrier
#define EDITING		V8(0x20000146u)		// a menu item is being changed
#define CALLSIGN	((volatile char *)0x20000138u)	// the start-up text: 7 characters and a 0
#define PRESSED		(KEY + V8(0x200000E6u))		// changes with any key: the one being handled, and the last one the key scanner sent
#define KEY		V8(0x2000007Cu)
#define KEY_LONG	V8(0x200000E8u)
#define TESTMODE	V8(0x200002D8u)
#define PCMODE		V8(0x20000018u)
#define FG		V16(0x20000100u)
#define BEEP		V8(0x200002DAu)
#define TXFREQ		V32(0x200000C0u)
#define SIDE		(V8(0x2000148Bu) & 1u)
#define CHAN(side)	V8(0x200000A8u + 2u * (side))
#define CHFLAGS(side)	V8(0x200000A9u + 2u * (side))	// bit 0: VFO
#define RECORD		((const u8 *)V32(0x200000B4u))	// the selected side's 32-byte channel record
#define OCC		((const u8 *)0x20000FE4u)
#define SCANMAP		((const u8 *)0x20000FFDu)
#define OPT(i)		V8(0x20001480u + (i))		// the stock settings block, as at 0x3200 in the memory chip
#define PAPER		V16(0x20000102u)
#define EEBUF		((volatile u8 *)0x2000044Cu)
#define MENU_CHANGE	0x2000008Cu			// FUNC MENU: routine that changes an item
#define MENU_DRAW	0x20000124u			// and the one that draws it
#define POPUP_ITEMS	0x20000174u			// table: pop-up code -> its value strings

enum { LOAD_SET, LOAD_NAMES = 2, LOAD_ZONES = 3, LOAD_DONE = 20, READY, FAILED };

#define INTRO	0x494E5452u
typedef struct {
	char lbl_pop[8], lbl_key[4], lbl_null[12];	// referenced by the patched string tables
	char zname[X95_ZONE_NAME + 1];
	const char *zval[2];
	x95_set_t set;
	x95_guard_t guard;
	u8 phase, tries, names_on, zones_on;
	u8 zone[2];
	u8 last[2][X95_ZONES + 1];			// last channel used in each zone, 0xFF none
	u8 skip[25];
	u32 zpop_tick;
	u8 nrec[2][X95_NAME_REC], nch[2], nseen[2], alt;	// long name record of the channel on each side
	u32 nseen_tick[2];
	u8 raw[X95_ZONE_LEN];
	u8 blk[32];
	u32 stock_change;
	u32 link;					// when a computer last had the radio open, 0 not lately
	u32 intro;					// INTRO: the start-up scene is still to be played
	u8 own;						// a sound of ours is being sent, or the one that starts the receiver: others wait
	u8 spot, unsaved;				// the call sign item: which letter, and whether it has changed
} state_t;

// Spectrum and search. Written by the main loop; the keys only ask
enum { SW_TUNE, SW_LOOK, SW_SURE, SW_TONE, SW_DONE };
enum { SW_STOP = 1, SW_KEEP, SW_SKIP, SW_START };
#define SW_TONES	155u			// 51 CTCSS tones, then the 104 DCS codes in use
typedef struct {
	u8 mode;				// 0 off, 1 spectrum, 2 search
	u8 ask, st, held, tone, armed, cols, cur, top, high, fresh, side, row, spare[3];
	u16 n, i, per, peak, high_at;
	u32 f0, step, t, wait, heard;
	u8 rec[32];				// the channel record as it was
	u8 bar[150];
} sweep_t;
#define W (*(sweep_t *)0x20004B44u)		// between the screen's state and its stack
#define S (*(state_t *)0x20004600u)			// above everything the stock image uses (it ends at 0x200045E8)
#endif
