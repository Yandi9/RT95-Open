// SPDX-License-Identifier: MIT
// rt95-open: spectrum and activity search between the frequencies of sides A and B, with a tone search on what it finds.
// Tuning goes through the same record command stock's own VFO scan uses, marked "do not save", so nothing is written to the
// memory chip until the user keeps a frequency. All of it runs in the main loop; the keys only leave a request.
#include "stock.h"
#include "ui.h"

extern void s_to_bcd(u32, u8 *);
extern u32 s_from_bcd(const u8 *);
extern void s_vfo_step(u32);
#define RXFREQ		V32(0x200000BCu)
#define RXFREQ2		V32(0x200000C4u)
#define STEPS		((const u16 *)0x08017372u)	// 10 Hz units
#define UHF(f)		((f) > 20000000u)

// The 104 DCS codes in use, one bit for each of the 512 there could be. An inverted code is another one of the list the
// right way up, so trying these finds every signal
static const u8 DCS[64] = {
	0x00,0x00,0x68,0x46,0x88,0x1A,0x20,0x1E,0x00,0x70,0x24,0x16,0x28,0x64,0x24,0x14,
	0x20,0x04,0x68,0x00,0x78,0x26,0x6A,0x12,0x40,0x22,0x20,0x06,0x48,0x42,0x30,0x02,
	0x00,0x0E,0x08,0x06,0x60,0x34,0x74,0x00,0x48,0x40,0x48,0x04,0x40,0x00,0x20,0x00,
	0x40,0x04,0x90,0x06,0x00,0x10,0x14,0x00,0x08,0x04,0x08,0x16,0x08,0x10,0x00,0x00 };

static u8 *record(void) { return (u8 *)V32(0x200000B4u); }
static void commit(u8 how) { record()[32] = how; s_send(0x89u + W.side); }	// bit 0 tune, 1 do not save, 2 tones only

// Tone number k of the search into the record. False: there are no more
static bool set_tone(u8 *r, u32 k)
{
	if (k < 51u) { r[11] = 5; r[12] = r[13] = (u8)k; }
	else {
		u32 c = 0;
		for (k -= 50u; c < 512u; c++) if (DCS[c >> 3] >> (c & 7u) & 1u && !--k) break;
		if (c == 512u) return false;
		r[11] = 10; r[14] = r[16] = (u8)c; r[15] = r[17] = (u8)(c >> 8);
	}
	r[20] = 1;
	return true;
}

void listen(u32 how) { LISTEN = (u8)((LISTEN & 0xFCu) | how); V8(0x20000065u) = 0; V8(0x20000064u) = 1; }

static void start(void)
{
	u32 a = RXFREQ, b = RXFREQ2;
	u8 *r = record();
	W.side = SIDE;
	if (SCREEN < 8 || SCREEN > 13 || !(CHFLAGS(W.side) & 1u) || TXFLAGS & 1u) return;
	SCREEN = 8;					// a message still on the screen gives way
	if (a > b) { u32 x = a; a = b; b = x; }
	if (a == b || UHF(a) != UHF(b)) { a = RXFREQ - 100000u; b = RXFREQ + 100000u; }	// no range set: 1 MHz either way
	W.f0 = a; W.step = STEPS[OPT(1) < 9u ? OPT(1) : 6u];
	W.n = (u16)((b - a) / W.step + 1u); W.per = (u16)((W.n + 149u) / 150u); W.cols = (u8)((W.n + W.per - 1u) / W.per);
	for (u32 i = 0; i < 32; i++) W.rec[i] = r[i];
	zero(W.bar, sizeof(W.bar));
	r[9] &= 0x7Cu; r[10] &= 0xFDu; r[11] = 0; r[20] = 0;		// simplex, no reverse, no tone
	W.i = W.peak = 0; W.top = W.high = W.held = 0; W.st = SW_TUNE; W.wait = 0; W.cur = 0xFF;
	SCANNING = 4;					// not one stock knows: it leaves the radio alone but still sends us the keys
	s_touch();
	W.mode = 1;
	x_off();
}

static void finish(bool keep)
{
	u8 *r = record(), found[7];
	u32 f = W.f0 + W.step * W.i;
	bool toned = W.held && W.st == SW_DONE && W.tone <= SW_TONES;
	if (W.mode == 1) f = W.f0 + W.step * (W.cur < W.cols ? W.cur * W.per : W.peak);
	else keep &= W.held;			// nothing found yet: nothing to stay on
	for (u32 i = 0; i < 7; i++) found[i] = r[11 + i];
	for (u32 i = 0; i < 32; i++) r[i] = W.rec[i];
	if (keep) {
		s_to_bcd(f, r);
		if (toned) for (u32 i = 0; i < 7; i++) r[11 + i] = found[i];
	}
	commit(keep ? 1 : 3);
	RXFREQ = s_from_bcd(r);
	listen(0);
	SCANNING = 0;
	W.mode = 0;
	x_off();
}

static void resume(void) { u8 *r = record(); r[11] = 0; r[20] = 0; W.held = 0; W.st = SW_TUNE; W.wait = 0; if (++W.i >= W.n) W.i = 0; }

void sweep_body(void)
{
	u8 *r = record(), ask = W.ask, how, level, state;
	u32 now = TICKS;
	W.ask = 0;
	if (!W.mode) { if (ask == SW_START) start(); return; }
	if (SCREEN != 8 && !ask) ask = SW_STOP;
	if (ask == SW_STOP || ask == SW_KEEP) { finish(ask == SW_KEEP); return; }
	if (ask == SW_SKIP && W.held) resume();
	how = W.held ? 1 : 3;				// silent while sweeping; what is found is heard
	if ((LISTEN & 3u) != how) listen(how);
	if (now - W.t < W.wait) return;
	W.t = now;
	if (W.st == SW_TUNE) {
		RXFREQ = W.f0 + W.i * W.step;
		s_to_bcd(RXFREQ, r);
		commit(3);
		W.st = SW_LOOK; W.wait = S.set.dwell ? S.set.dwell : 12;	// 60 ms
		return;
	}
	V8(0x20000048u) = 0x9D; s_send(0x8C); s_wait(0x8000, 0x32);	// ask how the signal is
	level = V8(0x20000059u); state = STATUS2;
	if (level > 9) level = 9;
	if (!W.held) {
		u8 *b = &W.bar[W.i / W.per];
		if (W.i % W.per == 0 || level > (*b & 15u)) *b = (u8)((*b & 0xF0u) | level);
		if (level > W.high) { W.high = level; W.high_at = W.i; }
		if (W.mode == 2 && level) {
			if (W.st == SW_LOOK) { W.st = SW_SURE; W.wait = 20; return; }	// give the squelch time to decide
			if (state & 2u) { W.held = 1; W.st = SW_TONE; W.tone = W.armed = 0; W.heard = now; W.wait = 0; s_redraw(4); return; }
		}
		if (++W.i >= W.n) { W.i = 0; W.peak = W.high_at; W.top = W.high; W.high = 0; if (++W.row >= 24) W.row = 0; }
		W.st = SW_TUNE; W.wait = 0;
		s_redraw(4);
		return;
	}
	if (state & 2u) W.heard = now;
	else if (now - W.heard > 600u) { resume(); s_redraw(4); return; }	// gone for 3 seconds
	W.wait = 20;
	if (W.st != SW_TONE) return;
	if (!(state & 2u)) { if (W.armed) { W.armed = 0; W.tone--; } return; }	// a pause: try the same tone again after it
	if (W.armed && state & 4u) { W.st = SW_DONE; beep(1); }
	else if (set_tone(r, W.tone)) { W.tone++; W.armed = 1; commit(6); W.wait = 70; }	// 350 ms each, as stock's tone scan
	else { W.st = SW_DONE; W.tone = SW_TONES + 1u; }
	s_redraw(4);
}

// --- Keys ---
void x_sweepkey(void) { W.ask = SW_START; BEEP = 1; }		// SCN held in VFO mode, where stock only says ERROR
void sweep_key(void)						// any key but the knob's turns
{
	BEEP = 1;
	if (KEY != 8) W.ask = KEY == 0x31 ? SW_KEEP : SW_STOP;
	else { W.ask = SW_SKIP; W.cur = 0xFF; W.mode ^= 3u; s_redraw(4); }
}
void x_tune(u32 up)
{
	if (!W.mode) { s_vfo_step(up); return; }
	if (W.mode == 2) { W.ask = SW_SKIP; return; }
	if (W.cur >= W.cols) W.cur = (u8)(W.peak / W.per);
	else W.cur = (u8)(up ? W.cur + 1u < W.cols ? W.cur + 1u : 0 : (W.cur ? W.cur : W.cols) - 1u);
	s_redraw(4);
}
void x_stop(void) { if (W.mode) W.ask = SW_STOP; else s_scan_stop(); }	// PTT and VOX. The transmit guard holds them off until we are done
