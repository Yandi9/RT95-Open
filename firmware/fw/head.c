// SPDX-License-Identifier: MIT
// rt95-open: hooks into the stock front-panel firmware, LCD V1.41 (20231202). Addresses are for that image only.
// This code reads the radio's memory chip (0xA6, state 3) and writes one thing to it itself: the call sign, when it was changed in the menu.
#include "stock.h"
#include "ui.h"

// The stock main-loop task has about 280 bytes of stack and uses nearly all of them. Our work in that task runs on a
// stack of our own, and stock routines are entered at the depth they always were. Only that task may use it: the keys task,
// which reaches some of these hooks too, has its stack below 0x20001000, with room to spare
__attribute__((naked, used)) void on_own_stack(void)		// calls r12
{
	__asm volatile("push {r4, lr}\n mov r4, sp\n movw lr, #0x1000\n movt lr, #0x2000\n cmp sp, lr\n bls 1f\n movw lr, #0x4A80\n movt lr, #0x2000\n mov sp, lr\n"
		"1: blx r12\n mov sp, r4\n pop {r4, pc}\n");
}
#define HOOK(name, body)		__attribute__((naked)) void name(void) { __asm volatile("ldr r12, =" body "\n b.w on_own_stack\n .ltorg\n"); }
#define HOOK_THEN(name, body, stock)	__attribute__((naked)) void name(void) { __asm volatile("push {r4, lr}\n ldr r12, =" body "\n bl on_own_stack\n pop.w {r4, lr}\n b.w " stock "\n .ltorg\n"); }	// then the stock call it replaced

static void copy(char *d, const char *s) { while ((*d++ = *s++)) { } }
static u8 pat(u8 i) { return (u8)(i * 0x35u + 0x9Bu); }

// Read one 16-byte block through the RF board. The buffer holds a pattern until the reply replaces it
static bool ee_read(u16 addr, u8 *dst)
{
	bool got = false;
	EEBUF[0] = 3; EEBUF[1] = 0; V16(0x2000044Eu) = addr;
	for (u8 i = 0; i < 16; i++) EEBUF[4 + i] = pat(i);
	s_send(0xA6);
	if (V8(0x2000006Au) == 0) {
		for (u8 n = 0; n < 24 && !got; n++) {
			s_delay(1);
			if (V16(0x2000044Eu) != addr) break;
			for (u8 i = 0; i < 16; i++) if (EEBUF[4 + i] != pat(i)) got = true;
		}
	}
	if (got) for (u8 i = 0; i < 16; i++) dst[i] = EEBUF[4 + i];
	EEBUF[0] = 0;
	return got;
}

// The call sign to the memory chip, the way a PC writes: 16 bytes at a time. The RF board marks its settings "being written" with
// it, and saving them takes the mark away again. It reads the text when the radio is switched on
static void save_call(void)
{
	if (!ee_read(0x1980, S.blk)) return;		// what follows the text stays as it is
	S.unsaved = 0;
	for (u8 i = 0; i < 16; i++) EEBUF[4 + i] = i < 7 ? (u8)CALLSIGN[i] : S.blk[i];
	EEBUF[0] = 4;						// the address is still there
	s_send(0xA6);
	s_delay(6);
	EEBUF[0] = 0;
	s_send(0x8D);
}

static const u8 *zone_map(u8 side) { return S.zones_on ? x95_zone_map(S.raw, S.zone[side]) : NULL; }

// --- Hooks ---

// Every start and every restart after a programming session
__attribute__((used)) void boot_body(void)
{
	u32 change = V32(MENU_CHANGE), keep = S.stock_change, scene = S.intro;	// after a programming session our own pointer is still there
	zero(&S, sizeof(state_t));
	copy(S.lbl_pop, "DIR"); copy(S.lbl_key, "DIR"); copy(S.lbl_null, "NULL FREQ");
	for (u8 i = 0; i <= X95_ZONES; i++) S.last[0][i] = S.last[1][i] = 0xFF;
	S.nch[0] = S.nch[1] = S.nseen[0] = S.nseen[1] = 0xFF;
	zero(&W, sizeof(sweep_t));
	S.stock_change = change != (u32)&x_change ? change : keep; S.intro = scene;
	if (EEBUF[0] == 1) S.link = TICKS | 1u;			// what a PC program leaves there when it is done
	V32(MENU_CHANGE) = (u32)&x_change; V32(MENU_DRAW) = (u32)&x_item;
	ui_reset();
}
HOOK_THEN(x_boot, "boot_body", "s_boot")

static void ready(void)
{
	bool set = x95_set_load(&S.set, S.blk);
	S.phase = READY;
	if (S.set.flags & X95_F_COLORS) { ui_reset(); x_off(); }
	S.zones_on = set && (S.set.flags & X95_F_ZONES) && x95_zones_ok(S.raw);
	if (S.zones_on) {
		S.zone[0] = S.set.zone[0]; S.zone[1] = S.set.zone[1];
		for (u8 i = 0; i < 2; i++)
			if (S.zone[i] > X95_ZONES || x95_zone_first(x95_zone_map(S.raw, S.zone[i]), OCC) == 0xFF) S.zone[i] = 0;
		copy(S.lbl_pop, "ZONE"); copy(S.lbl_key, "ZON");
		s_redraw(1);
	}
}

static void load_step(void)
{
	u16 a; u8 *d; u8 tmp[16];
	if (S.phase < LOAD_NAMES) { a = (u16)(X95_A_SET + 16u * S.phase); d = S.blk + 16u * S.phase; }
	else if (S.phase == LOAD_NAMES) { a = X95_A_NAMES; d = tmp; }
	else { a = (u16)(X95_A_ZONES + 16u * (S.phase - LOAD_ZONES)); d = S.raw + 16u * (S.phase - LOAD_ZONES); }
	if (!ee_read(a, d)) { if (++S.tries > 5) S.phase = FAILED; return; }
	S.tries = 0;
	if (S.phase == LOAD_NAMES) S.names_on = x95_name_hdr_ok(tmp);
	if (S.phase == 1 && S.blk[0] != 'Y') { S.phase = FAILED; return; }	// never set up: stay stock, read no more
	if (++S.phase == LOAD_DONE) ready();
}

// One pass of the stock main loop (every 10 ms or so)
__attribute__((used)) void loop_body(void)
{
	u8 scr = SCREEN, side, ch;
	u32 now = TICKS;
	// The symbol for a computer: on while one has the radio open, then for 15 seconds. The radio cannot feel the cable itself
	if (PCMODE | V8(0x20000019u)) { bool first = !S.link; S.link = now | 1u; if (first) s_redraw(4); }
	else if (S.link && now - S.link > 3000u) { S.link = 0; s_redraw(4); }
	if (W.mode | W.ask) { sweep_body(); return; }
	if (S.unsaved && !EDITING && scr >= 8 && !PCMODE && !(TXFLAGS & 1u)) { save_call(); return; }
	if (scr < 8 || scr > 13 || PCMODE || TESTMODE || (TXFLAGS & 1u)) return;
	if (S.phase < LOAD_DONE) { load_step(); return; }
	if (!S.names_on || !(S.set.flags & X95_F_NAMES)) return;
	side = S.alt ^= 1u;
	ch = CHAN(side);
	if ((CHFLAGS(side) & 1u) || ch >= X95_CHANNELS || ch == S.nch[side]) return;
	if (ch != S.nseen[side]) { S.nseen[side] = ch; S.nseen_tick[side] = TICKS; S.tries = 0; }
	else if (TICKS - S.nseen_tick[side] > 30u) {			// settled for 150 ms
		u16 a = x95_name_addr(ch);
		if (ee_read((u16)(a & ~15u), S.blk) && ee_read((u16)((a & ~15u) + 16u), S.blk + 16)) {
			S.nch[side] = 0xFF;
			for (u8 i = 0; i < X95_NAME_REC; i++) S.nrec[side][i] = S.blk[(a & 15u) + i];
			S.nch[side] = ch;
			s_redraw(0x2000);
		} else if (++S.tries > 3) S.nch[side] = ch, S.nrec[side][0] = 0;
	}
}
HOOK_THEN(x_loop, "loop_body", "s_loop")

__attribute__((used)) u32 step_body(u32 ch, u32 up)
{
	u8 r;
	if (!zone_map(SIDE)) return s_step_occ(ch, up);
	r = x95_seek((u8)ch, up != 0, OCC, zone_map(SIDE), NULL, NULL);
	return r == 0xFF ? s_step_occ(ch, up) : r;
}

__attribute__((used)) u32 scan_body(u32 ch, u32 up)
{
	u8 r;
	if (S.phase != READY) return s_step_scan(ch, up);
	r = x95_seek((u8)ch, up != 0, OCC, zone_map(SIDE), SCANMAP, S.skip);
	if (r == 0xFF) r = x95_seek((u8)ch, up != 0, OCC, zone_map(SIDE), NULL, NULL);
	return r == 0xFF ? s_step_scan(ch, up) : r;
}

HOOK(x_step, "step_body")
HOOK(x_scan, "scan_body")

// The DIR key: zone pop-up. The first press shows the zone, then the key or the knob moves it
void x_zone(u32 up)
{
	u8 side = SIDE, z;
	u32 now = TICKS;
	if (!S.zones_on) { s_dir_toggle(); return; }
	z = S.zone[side];
	if (S.zpop_tick && now - S.zpop_tick < 2000u) {
		u8 ch = CHAN(side), to;
		const u8 *m;
		if (ch < X95_CHANNELS && (!zone_map(side) || x95_bit(zone_map(side), ch))) S.last[side][z] = ch;
		z = x95_zone_step(S.raw, OCC, z, up != 0);
		S.zone[side] = z;
		m = zone_map(side);
		if (m && !(CHFLAGS(side) & 1u)) {
			to = S.last[side][z];
			if (to >= X95_CHANNELS || !x95_bit(OCC, to) || !x95_bit(m, to)) to = x95_zone_first(m, OCC);
			if (to != 0xFF && to != ch) {
				CHAN(side) = to;
				s_send(0x90u + side);
				s_wait(2u << side, 0x32);
				s_touch();
			}
		}
	}
	S.zpop_tick = now ? now : 1u;
	if (z) x95_zone_name(S.raw, z, S.zname); else copy(S.zname, "ALL");
	S.zval[0] = S.zval[1] = S.zname;
	V32(POPUP_ITEMS + 4u * 14u) = (u32)S.zval;
	POPUP_VAL = 0;
}

// A key pressed while scanning normally stops the scan. Holding SCN on a stopped channel skips that channel instead
void x_scankey(void)
{
	if (W.mode) { sweep_key(); return; }
	u8 side = SIDE, ch = CHAN(side), bit = (u8)(1u << (ch & 7u));
	if (S.phase == READY && KEY == 8 && KEY_LONG && SCANNING == 1 && (SCAN_HELD || (STATUS2 & 0x10u)) && ch < X95_CHANNELS) {
		S.skip[ch >> 3] |= bit;
		if (x95_seek(ch, true, OCC, zone_map(side), SCANMAP, S.skip) != 0xFF) {
			BEEP = 1;
			s_ch_step(1, 1);
			return;
		}
		S.skip[ch >> 3] &= (u8)~bit;			// the last one left: keep it
		BEEP = 2;
		return;
	}
	s_scan_stop();
}

static void guard(u8 *bad, bool can_confirm)
{
	const char *why = "NULL FREQ";
	s_tx_check(bad);
	if (*bad || TESTMODE) { }
	else if (W.mode) { *bad = 1; why = "SWEEP OFF"; }		// never on a frequency the sweep happens to be at
	else if (!x95_tx_allowed(&S.guard, S.phase == READY ? S.set.tx_policy : X95_TX_STOCK, TXFREQ, TICKS, 1000u, can_confirm)) {
		*bad = 1;
		why = can_confirm && S.guard.armed && S.guard.f10 == TXFREQ ? "PTT AGAIN" : "TX LOCKED";
	}
	copy(S.lbl_null, why);
}
void x_txkey(u8 *bad) { guard(bad, true); }		// PTT (keys task)
void x_txcall(u8 *bad) { guard(bad, false); }		// the CAL key (keys task)
__attribute__((used)) void vox_body(u8 *bad) { guard(bad, false); }
HOOK(x_txvox, "vox_body")	// VOX (main-loop task): nobody there to confirm
