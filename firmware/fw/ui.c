// SPDX-License-Identifier: MIT
// rt95-open: the screen. The channel screen is drawn here from scratch; every other stock screen keeps its layout and gets
// our fonts and colours, because the stock character and rectangle routines are replaced. All drawing goes through the
// stock routines that drive the display's bus, with their signal order and timing.
#include "stock.h"
#include "ui.h"
#include "fonts.h"

extern void s_window(u32, u32, u32, u32);	// x0, y0, x1, y1
extern void s_cmd(u32);
extern void s_data(u32);			// one byte to the display
extern void s_redraw_all(void);
extern void s_main_text(u32, u32);			// name, frequency or number of the selected side
extern void s_type_freq(u32, u32);			// a frequency being typed
extern void s_type_chan(u32, u32);			// a channel number being typed
extern void s_sub_text(u32, u32);			// the other side, or the offset
extern void s_type_offs(u32, u32);
extern void s_popup(u32, u32);
extern void s_signal(u32, u32);			// a received or sent ID
extern void s_dtmf_tx(u32, u32);
extern void s_dtmf_rx(u32, u32);
extern u32 s_freq(const u8 *, u32);		// record, 1: the frequency it transmits on
extern void s_tone_scan(u32, u32);

#define VOLTS		V16(0x20000052u)		// tenths
#define DC_ALARM	V8(0x20000079u)
#define OFFSET_EDIT	V8(0x200000CCu)
#define KEYMAP(i)	V8(0x200014A0u + V8(0x200000E3u) * 6u + (i))
#define KEYNAME(c)	(((const char *const *)0x0801AE04u)[c])
#define POPUP		V8(0x200000ECu)			// 3 squelch, 4 volume
#define SUBRECORD	((const u8 *)V32(0x200000B8u))
#define TONES		((const u16 *)0x080172F8u)	// CTCSS, tenths of a hertz

// Colours, RGB 5:6:5. The style number sits in settings byte 3, which no stock code uses; stock saves it with the rest
enum { BG, CARD, DIM, TXT, ACC, YEL, GREEN, RED,			// receive is GREEN, transmit and alarms are RED
	BAR, CHIP, BOX, COLORS };					// and what these are painted with just now
#define STYLE		(OPT(3) % 10u)			// the sound settings have the rest of the byte: fw/sound.c
#define CUSTOM		9u
#define RGB(h)		(u16)((h) >> 8 & 0xF800u) | (u16)((h) >> 5 & 0x07E0u) | (u16)((h) >> 3 & 0x001Fu)
// This table sits in stock's own character routine, which is never entered now that ours replaces it
__attribute__((section(".dead"))) static const u16 PRESET[CUSTOM][6] = {	// background, panel, labels, text, highlight, shift
	{ RGB(0x000000), RGB(0x1B1E22), RGB(0x8E959E), RGB(0xF5F6F7), RGB(0xC2C8CF), RGB(0xFFB224) },		// grey
	{ RGB(0x000000), RGB(0x151C2B), RGB(0x8A97A6), RGB(0xF4F7FA), RGB(0x2EA6FF), RGB(0xFFB224) },		// blue
	{ RGB(0x000000), RGB(0x10201F), RGB(0x86A09C), RGB(0xF2F8F7), RGB(0x1FD0B8), RGB(0xFFB224) },		// teal
	{ RGB(0x000000), RGB(0x122014), RGB(0x8AA08C), RGB(0xF3F8F3), RGB(0x5BD672), RGB(0xFFB224) },		// green
	{ RGB(0x000000), RGB(0x1B1729), RGB(0x9A92AE), RGB(0xF6F4FA), RGB(0x9B7BFF), RGB(0xFFB224) },		// violet
	{ RGB(0x000000), RGB(0x231B12), RGB(0xA8998A), RGB(0xFAF7F3), RGB(0xFF9A3C), RGB(0xFFE066) },		// orange
	{ RGB(0x000000), RGB(0x25161E), RGB(0xAE94A0), RGB(0xFAF4F7), RGB(0xFF6FA8), RGB(0xFFB224) },		// pink
	{ RGB(0x000000), RGB(0x200808), RGB(0x9A3228), RGB(0xFF6A58), RGB(0xD0342A), RGB(0xFF9A3C) },		// night
	{ RGB(0xFFFFFF), RGB(0xDDE2E8), RGB(0x56606B), RGB(0x101418), RGB(0x3A4450), RGB(0xB35A00) } };	// day
// Codes inside a line of text: a colour from the list above, or the font from here on
#define cD "\2"
#define cT "\3"
#define cA "\4"
#define cY "\5"
#define cR "\7"
#define cM "\10"
#define cN "\11"
#define cB "\12"
#define cS "\13"

typedef struct { const u8 *d; const char *set; u8 n, up, rows; } font_t;
static const font_t FONTS[4] = { { F_MED, NULL, 95, UP_MED, ROWS_MED }, { F_NUM, C_BIG + 27, 12, UP_NUM, ROWS_NUM },	// in the order of the codes
	{ F_BIG, C_BIG, sizeof(C_BIG) - 1, UP_BIG, ROWS_BIG }, { F_SMALL, NULL, 65, UP_SMALL, ROWS_SMALL } };		// SMALL has no lower case
#define MED	FONTS[0]
#define NUM	FONTS[1]
#define BIG	FONTS[2]
#define SMALL	FONTS[3]

enum { E_CHIP, E_STAT, E_VOLT, E_CH, E_TAGS, E_MAIN, E_UNDER, E_HEAD, E_NAME, E_FREQ, E_TOAST, E_ZONE, E_KEY, E_TITLE = E_KEY + 6, E_PEAK, E_FOUND, E_RANGE, E_LINES,
	E_BAR = E_LINES, E_LEVEL, E_CARD, E_METER, E_METER2, E_BOX, E_DOTS, E_N };
// Where each line of text goes: left, right, top, bottom, baseline, then how: its font, what it is on, and 0 left, 1 centre, 2 right
#define HOW(font, on, side)	(((font)[0] - 8) << 2 | (on) << 4 | (side))
static const u8 PLACE[E_LINES][6] = {
	[E_CHIP] = { 4, 17, 2, 10, 9, HOW(cS, CHIP, 1) }, [E_STAT] = { 23, 126, 1, 11, 9, HOW(cS, BAR, 0) }, [E_VOLT] = { 127, 156, 1, 11, 9, HOW(cS, BAR, 2) },
	[E_CH] = { 29, 47, 15, 23, 22, HOW(cS, CHIP, 1) }, [E_TAGS] = { 54, 134, 14, 24, 22, HOW(cS, BG, 0) },
	[E_MAIN] = { 0, 159, 27, 51, 49, HOW(cB, BG, 1) }, [E_UNDER] = { 26, 133, 60, 73, 70, HOW(cM, BG, 1) },
	[E_HEAD] = { 7, 106, 76, 86, 84, HOW(cS, CARD, 0) }, [E_NAME] = { 7, 0, 87, 99, 97, HOW(cM, CARD, 0) }, [E_FREQ] = { 0, 152, 87, 99, 97, HOW(cM, CARD, 2) },
	[E_TOAST] = { 6, 153, 108, 121, 119, HOW(cM, BOX, 1) }, [E_ZONE] = { 28, 131, 105, 118, 115, HOW(cM, BG, 1) },
	[E_KEY + 0] = { 4, 24, 14, 24, 23, HOW(cS, BG, 0) }, [E_KEY + 1] = { 4, 24, 59, 69, 68, HOW(cS, BG, 0) }, [E_KEY + 2] = { 4, 26, 103, 113, 112, HOW(cS, BG, 0) },
	[E_KEY + 3] = { 135, 155, 14, 24, 23, HOW(cS, BG, 2) }, [E_KEY + 4] = { 135, 155, 59, 69, 68, HOW(cS, BG, 2) }, [E_KEY + 5] = { 133, 155, 103, 113, 112, HOW(cS, BG, 2) },
	[E_TITLE] = { 4, 156, 1, 11, 9, HOW(cS, BG, 0) }, [E_PEAK] = { 0, 159, 14, 38, 36, HOW(cN, BG, 1) },		// the spectrum
	[E_FOUND] = { 5, 154, 47, 60, 57, HOW(cM, BG, 1) }, [E_RANGE] = { 5, 154, 113, 126, 123, HOW(cS, BG, 1) } };

typedef struct {
	u32 magic;
	u8 grab, red, n, style, full; signed char oy; u8 toast;
	u16 p[COLORS];				// the colours in use
	u32 h[E_N];
	char buf[44];				// text caught from a stock routine
} ui_t;
#define U (*(ui_t *)0x20004A80u)			// just above the main-loop stack
_Static_assert(sizeof(ui_t) == 0xC4 && sizeof(sweep_t) == 232, "tests/test_stack.py counts on these sizes");
_Static_assert(sizeof(state_t) <= 0x200, "leave the main-loop stack its room");
#define UI_STACK	"0x20005000"		// grows down to the state above: 980 bytes, the display task only. RAM ends here at the earliest
#define UI_MAGIC	0x55495F33u

__attribute__((noinline)) void zero(void *p, u32 n) { while (n) ((u8 *)p)[--n] = 0; }

// Set the colours up. The first screens are drawn before anything else of ours has run
static __attribute__((noinline)) void theme(void)
{
	if (U.magic == UI_MAGIC && (SCREEN < 8 || U.style == STYLE)) return;	// while switching off, the settings in memory are not to be trusted
	zero(&U, sizeof(ui_t));
	U.magic = UI_MAGIC; U.style = STYLE; U.full = 1;
	for (u32 i = 0; i < 6; i++) U.p[i] = PRESET[U.style < CUSTOM ? U.style : 0][i];
	U.p[GREEN] = RGB(0x34D17E); U.p[RED] = RGB(0xFF4B4B);
	if (U.style == CUSTOM && S.set.flags & X95_F_COLORS) for (u32 i = 0; i < 8; i++) U.p[i] = S.set.color[i];
}
void ui_reset(void) { U.magic = 0; theme(); }

// --- Pixels ---
static void px(u32 c) { s_data(c >> 8); s_data(c & 0xFFu); }

__attribute__((noinline, used)) void x_paint(u32 x0, u32 y0, u32 x1, u32 y1, u32 c)
{
	if (x0 > x1 || y0 > y1) return;
	s_window(x0, y0, x1, y1); s_cmd(0x2C);
	for (u32 n = (x1 - x0 + 1u) * (y1 - y0 + 1u); n; n--) px(c);
}
static void box(u32 x0, u32 y0, u32 x1, u32 y1, u32 c) { x_paint(x0, y0 + U.oy, x1, y1 + U.oy, c); }

// One in a fixed place: left, top, right, bottom in one word
#define AT(x0, y0, x1, y1) ((x0) | (y0) << 8 | (x1) << 16 | (u32)(y1) << 24)
static __attribute__((noinline)) void area(u32 at, u32 c) { box(at & 0xFFu, at >> 8 & 0xFFu, at >> 16 & 0xFFu, at >> 24, c); }

static u32 mix(u32 a, u32 b, u32 k)			// k thirds of b over a
{
	u32 r = ((a >> 11) * (3u - k) + (b >> 11) * k + 1u) / 3u, g = ((a >> 5 & 63u) * (3u - k) + (b >> 5 & 63u) * k + 1u) / 3u;
	return r << 11 | g << 5 | ((a & 31u) * (3u - k) + (b & 31u) * k + 1u) / 3u;
}

// A filled rectangle with soft corners, on a background
static void card(u32 x0, u32 y0, u32 x1, u32 y1, u32 c, u32 bg)
{
	box(x0, y0, x1, y1, c);
	for (u32 i = 0; i < 12; i++) {			// three pixels in each
		u32 x = i & 1u ? x1 - (i >> 2 & 1u) : x0 + (i >> 2 & 1u), y = i & 2u ? y1 - (i >> 3) : y0 + (i >> 3);
		box(x, y, x, y, mix(bg, c, i > 3u));
	}
}

// --- Text ---
// The width of a character, in its font: a font without it hands over to the medium one
static const u8 *glyph(const font_t **f, u32 c)
{
	const font_t *t = *f;
	u32 i = c - 32u;
	if (c >= 'a' && c <= 'z' && t->n < 95) i = (c -= 32u) - 32u;
	if (t->set) {
		for (i = 0; i < t->n && (u8)t->set[i] != c; i++) { }
		if (i == t->n) { *f = t = &MED; i = c - 32u; }
	}
	return t->d + (i < t->n ? i : 0);
}
static u32 advance(const font_t *f, u32 c) { return *glyph(&f, c); }

// The pixels of a character come out of a range coder, a column at a time. Each is guessed from its neighbours
typedef struct { const u8 *d; u32 code, range; } coder_t;
static __attribute__((noinline)) u32 answer(coder_t *s, u32 odds)
{
	while (s->range < 1u << 24) { s->range <<= 8; s->code = s->code << 8 | *s->d++; }
	u32 b = (s->range >> 8) * odds;
	if (s->code < b) { s->range = b; return 1; }
	s->code -= b; s->range -= b;
	return 0;
}
static __attribute__((noinline)) void column(coder_t *s, u8 *col, u32 h)		// `col` has the column to the left, and gets this one
{
	u32 up = 0, over = 0;
	for (; h--; col++) {
		u32 left = (*col + 1u) / 2u;
		const u8 *p = ODDS[(up * 3u + left) * 3u + over];
		over = left;
		*col = (u8)(up = answer(s, p[0]) ? 0 : answer(s, p[1]) ? 3 : 2u - answer(s, p[2]));
	}
}

// One character cell, every row from y0 to y1. `fixed`: 0 its own width, TIGHT one pixel less, else that width.
// Returns the x after it
#define TIGHT 1u
static u32 cell(u32 x, u32 y0, u32 y1, u32 base, const font_t *f, u32 c, u32 fg, u32 bg, u32 fixed)
{
	const u8 *g = glyph(&f, c), *k = f->d, *size = k + f->n;
	coder_t s = { size + (f->n + 7u) / 8u, 0, 1 };
	u32 lut[4], adv = *g, left = 0, top = base - f->up;
	u8 col[32];
	if (fixed == TIGHT) adv--;
	else if (fixed) { left = (fixed - adv) / 2u; adv = fixed; }
	if (x + adv > 160u) return x;
	for (; g - k >= 8; k += 8) s.d += *size++;	// to its group of eight, then past those before it
	for (;; k++) {
		zero(col, 32);
		if (k == g) break;
		for (u32 n = *k; n--; ) column(&s, col, f->rows);
	}
	for (u32 i = 0; i < 4; i++) lut[i] = mix(bg, fg, i);
	s_window(x, y0, x + adv - 1u, y1); s_cmd(0x2C);
	for (u32 i = 0; i < adv; i++) {
		bool in = i - left < *g;
		if (in) column(&s, col, f->rows);
		for (u32 y = y0; y <= y1; y++) px(lut[in && y - top < f->rows ? col[y - top] : 0]);
	}
	return x + adv;
}

static u32 width(const font_t *f, const char *s)
{
	u32 w = 0;
	for (; *s; s++) {
		if (*s >= 32) w += advance(f, (u8)*s);
		else if (*s >= 8) f = &FONTS[*s - 8];
	}
	return w;
}

// Has this part of the screen changed since it was last drawn?
static bool changed(u32 e, const char *s, u32 k)
{
	u32 h = 0x811C9DC5u ^ k;
	while (*s) h = (h ^ (u8)*s++) * 0x01000193u;
	h |= 1u;
	if (U.h[e] == h) return false;
	U.h[e] = h;
	return true;
}

static __attribute__((noinline)) bool fresh(u32 e, u32 k) { return changed(e, "", k); }

// `ink` is a place in the list of colours
static __attribute__((noinline)) void line_at(u32 e, u32 x0, u32 x1, u32 ink, const char *s)
{
	const u8 *p = PLACE[e];
	const font_t *f = &FONTS[p[5] >> 2 & 3u];
	u32 fg = U.p[ink], bg = U.p[p[5] >> 4], w, x = x0, y0 = p[2], y1 = p[3], base = p[4] + U.oy, tight = 0;
	if (!changed(e, s, fg << 16 ^ bg ^ x0 ^ x1 << 20)) return;
	if (p[5] >> 4 == CHIP) card(x0 - 2u, y0 - 1u, x1 + 2u, y1 + 1u, bg, U.p[e == E_CHIP ? BAR : BG]);
	w = width(f, s);
	if (e == E_MAIN) {
		if (*s == 8) base -= 4u;
		if (w > 158u) for (tight = TIGHT, x = 1; s[x]; x++) w--;	// only a name gets this long
		x = x0;
	}
	if (x0 + w <= x1) x = (p[5] & 3u) == 0 ? x0 : p[5] & 1u ? (x0 + x1 + 1u - w) / 2u : x1 + 1u - w;
	if (x > x0) box(x0, y0, x - 1u, y1, bg);
	for (; *s; s++) {
		u32 c = (u8)*s;
		if (c < 8) { fg = U.p[c]; continue; }
		if (c < 12) { f = &FONTS[c - 8u]; continue; }
		if (x + advance(f, c) - tight > x1 + 1u) break;
		x = cell(x, y0 + U.oy, y1 + U.oy, base, f, c, fg, bg, tight);
	}
	if (x <= x1) box(x, y0, x1, y1, bg);
}
static void line(u32 e, u32 ink, const char *s) { line_at(e, PLACE[e][0], PLACE[e][1], ink, s); }

// --- Building text ---
static char *put(char *d, const char *s) { while (*s) *d++ = *s++; *d = 0; return d; }
static char *num(char *d, u32 v, u32 digits) { for (u32 i = digits; i--; v /= 10u) d[i] = (char)('0' + v % 10u); d[digits] = 0; return d + digits; }
static __attribute__((noinline)) char *plain(char *d, u32 v) { return num(d, v, v > 99u ? 3 : v > 9u ? 2 : 1); }
// A frequency in 10 Hz steps as MHz, with at least `min` decimals
static char *mhz(char *d, u32 f, u32 min)
{
	u32 n = 5;
	d = plain(d, f / 100000u);
	*d++ = '.';
	num(d, f % 100000u, 5);
	while (n > min && d[n - 1u] == '0') n--;
	if (!n) d--;
	d[n] = 0;
	return d + n;
}
static u32 bcd(const u8 *p) { u32 v = 0; for (u32 i = 0; i < 4; i++) v = v * 100u + (p[i] >> 4) * 10u + (p[i] & 15u); return v; }

// The tone of a channel record
static char *tone(char *d, const u8 *r)
{
	u32 enc = r[11] & 3u, dec = r[11] >> 2 & 3u;
	if ((enc ? enc : dec) & 1u) {
		u32 i = enc ? r[13] : r[12];
		d = put(d, enc ? dec ? "TSQ " : "T " : "R ");
		if (i > 50u) return put(d, "CUST");
		i = TONES[i]; d = plain(d, i / 10u); *d++ = '.'; return plain(d, i % 10u);
	}
	if (enc | dec) {
		const u8 *q = r + (enc ? 16 : 14);
		*d++ = 'D'; d = num(d, (q[1] & 1u) * 400u + (q[0] >> 6) * 100u + (q[0] >> 3 & 7u) * 10u + (q[0] & 7u), 3);
		return put(d, q[1] & 2u ? "I" : "N");
	}
	*d = 0;
	return d;
}

// Shift and tone
static char *tags(char *d, const u8 *r)
{
	u32 dup = r[9] & 3u;
	if (r[10] & 1u) d = put(d, cR "NO TX  " cD);
	else if (r[9] & 0x80u) d = put(d, cY "TALK  " cD);
	else if (dup == 3u) d = put(d, cY "SPLIT  " cD);
	else if (dup) { d = put(d, dup == 1u ? cY "+" : cY "-"); d = put(mhz(d, bcd(r + 4), 0), "  " cD); }
	return tone(d, r);
}

// Run a stock drawing routine and keep the text it would have drawn
static __attribute__((noinline)) char *grab(void (*f)(u32, u32), u32 a)
{
	char *s = U.buf;
	U.n = 0; U.red = 0; U.grab = 1;
	f(a, 0);
	U.grab = 0;
	U.buf[U.n] = 0;
	while (U.n && U.buf[U.n - 1u] == ' ') U.buf[--U.n] = 0;
	while (*s == ' ') s++;
	return s;
}
static bool is_freq(const char *s) { return s[0] && s[1] && s[2] && s[3] == '.'; }

static bool long_name(u32 side, const u8 *rec, char *out)
{
	return !(CHFLAGS(side) & 1u) && S.nch[side] == CHAN(side) && x95_name_get(S.nrec[side], rec, out);
}

// Signal strength as a colour: green, yellow, red
static u32 heat(u32 v) { return v < 4u ? mix(U.p[BG], U.p[GREEN], v) : v < 7u ? mix(U.p[GREEN], U.p[YEL], v - 3u) : mix(U.p[YEL], U.p[RED], v - 6u); }
static u32 faint(void) { return mix(U.p[BG], U.p[DIM], 1); }
static void meter(u32 e, u32 x, u32 y, u32 w, u32 level, u32 on)	// two sizes: blocks of 15 with 2 between, or 4 with 1
{
	if (!fresh(e, level << 16 ^ on)) return;
	for (u32 i = 0; i < 9; i++, x += w + (w > 4u) + 1u) box(x, y, x + w - 1u, y + 3u, i < level ? U.p[i == 8 ? RED : on] : faint());
}

// Lists of words, one after the other
static const char WORDS[] = "LOW\0MED\0HIGH\0\0" "12.5K\0" "20K\0" "25K\0\0" "COLOR\0CALL\0BOOT SND\0PC SND\0KEY BEEP\0" "GREY\0BLUE\0TEAL\0GREEN\0VIOLET\0ORANGE\0PINK\0NIGHT\0DAY\0CUSTOM\0"
	"ON\0OFF\0" "SCI-FI\0BLIPS\0SCALE\0PACKETS\0OFF";
enum { W_POWER = 0, W_WIDTH = 4, W_ITEM = 8, W_STYLE = 13, W_ONOFF = 23, W_SOUND = 25 };
static __attribute__((noinline)) const char *word(u32 n) { const char *s = WORDS; while (n) if (!*s++) n--; return s; }

static void (*const MESSAGE[5])(u32, u32) = { s_popup, NULL, s_signal, s_dtmf_tx, s_dtmf_rx };	// screens 13 to 17
static void channel_screen(void)
{
	u32 side = SIDE, scr = SCREEN, tx = TXFLAGS & 1u, ch = CHAN(side), vfo = CHFLAGS(side) & 1u, acc = U.p[ACC], bg = U.p[BG], panel = U.p[CARD];
	u32 bar = U.p[BAR] = tx ? U.p[RED] : bg, busy, sub_busy, dual = OPT(0x0C), i;
	const u8 *r = RECORD;
	char t[64], name[24], *d, *s;
	const char *toast = NULL;

	busy = !(V8(0x200000A4u) && !V8(0x200000A3u) && V8(0x2000005Du) == side) && (!OPT(4u + side) || V8(0x2000006Cu) || (V8(0x2000005Cu) & 1u));
	sub_busy = !tx && (V8(0x2000006Bu) || !OPT(5u - side));

	// Status line
	if (fresh(E_BAR, bar)) { area(AT(0, 0, 159, 12), bar); if (U.oy) x_paint(0, 0, 159, 1, bar); U.h[E_CHIP] = U.h[E_STAT] = U.h[E_VOLT] = 0; }
	U.p[CHIP] = tx ? U.p[TXT] : busy ? U.p[GREEN] : faint();
	line(E_CHIP, tx ? RED : busy ? BG : TXT, tx ? "TX" : "RX");
	d = put(put(t, S.link ? cA "\"  " : ""), tx ? cT : cD);
	d = put(d, word(W_POWER + (r[9] >> 2 & 3u))); d = put(d, "  "); d = put(d, word(W_WIDTH + (r[10] >> 2 & 3u)));
	if (r[10] & 2u) d = put(d, tx ? "  REV" : cY "  REV" cD);
	if (SCANNING) d = put(d, cA "  SCAN" cD);
	else if (!vfo && !OFFSET_EDIT && x95_bit(SCANMAP, (u8)ch)) d = put(d, "  S");
	if (OPT(0x1C)) d = put(d, "  VOX");
	if (OPT(0x0F)) d = put(d, "  APO");
	line(E_STAT, DIM, t);
	num(t, VOLTS, 3); t[3] = t[2]; t[2] = '.'; put(t + 4, "V");
	line(E_VOLT, tx ? TXT : DC_ALARM ? RED : DIM, t);

	// Channel number, shift and tone
	U.p[CHIP] = (u16)acc;
	t[0] = 0;
	if (scr == 14) { if (V8(0x2000007Du)) { u32 n = V8(0x2000007Fu); num(t, n + 1u, 3); if (x95_bit(OCC, (u8)n)) U.p[CHIP] = U.p[RED]; } }
	else if (vfo) put(t, "VFO");
	else num(t, ch + 1u, 3);
	line(E_CH, BG, t);
	tags(t, r);
	line(E_TAGS, DIM, t);

	// Name or frequency
	s = grab(scr == 9 ? s_type_freq : scr == 11 ? s_type_chan : s_main_text, 0);
	if (!long_name(side, r, name)) name[0] = 0;
	if (!name[0] && !vfo) text(name, r + 24, 6);
	if (is_freq(s)) {
		d = put(t, cN);
		for (i = 0; s[i]; i++) {
			bool here = scr == 12 && i == V8(0x20000104u);
			if (i == 7) d = put(d, cM cD " ");
			if (here) d = put(d, cY);
			*d++ = s[i];
			if (here) d = put(d, cT);
		}
		*d = 0;
		if (scr == 9) name[0] = 0;
	} else {
		bool low = false;
		if (name[0] && scr != 11 && s[2] != '-') s = name;
		put(put(t, cB), s);
		for (i = 0; s[i]; i++) low |= (u32)s[i] - 'a' < 26u;
		if (low || width(&BIG, s) > 160u + i) t[0] = 8;
		mhz(name, tx ? TXFREQ : V32(0x200000BCu), 3);
	}
	line(E_MAIN, TXT, t);
	line(E_UNDER, DIM, name);
	meter(E_METER, 4, 53, 15, V8(0x20000115u), tx ? RED : GREEN);

	// Second channel, offset being set, or what a transmission would use
	if (fresh(E_CARD, panel)) { card(2, 75, 157, 100, panel, bg); U.h[E_HEAD] = U.h[E_NAME] = U.h[E_FREQ] = U.h[E_METER2] = 0; }
	t[0] = 0; name[0] = 0;
	if (OFFSET_EDIT) {
		line(E_HEAD, ACC, "OFFSET");
		s = grab(scr == 10 ? s_type_offs : s_sub_text, 0);
	} else if (dual) {
		const u8 *q = SUBRECORD;
		u32 o = side ^ 1u;
		d = put(t, cA); *d++ = (char)('A' + o); d = put(d, cD "  ");
		if (CHFLAGS(o) & 1u) d = put(d, "VFO"); else d = num(d, CHAN(o) + 1u, 3);
		tags(put(d, "  "), q);
		line(E_HEAD, DIM, t);
		s = grab(s_sub_text, 0);
		if (!is_freq(s)) { mhz(name, V32(0x200000C4u), 3); if (s[2] != '-' && long_name(o, q, t)) s = t; }
	} else {
		line(E_HEAD, ACC, "TX FREQUENCY");
		mhz(t, s_freq(r, 1), 3); s = t;
	}
	if (is_freq(s)) while (U.n > 7u && s == U.buf && s[U.n - 1u] == '0') s[--U.n] = 0;
	i = 7u + width(&MED, s);
	if (i > 152u - 60u) name[0] = 0;
	if (i > 150u) i = 150;
	line_at(E_NAME, 7, i, sub_busy && dual && !OFFSET_EDIT ? GREEN : TXT, s);
	line_at(E_FREQ, i + 1u, 152, DIM, name);
	if (dual && !OFFSET_EDIT) meter(E_METER2, 108, 80, 4, V8(0x20000116u), GREEN);
	else if (fresh(E_METER2, 1u << 31)) area(AT(108, 80, 152, 83), panel);

	// Message
	U.red = 0;
	if (scr == 14) toast = "STORE CHANNEL";
	else if (scr > 12u) toast = grab(MESSAGE[scr - 13u], 0);
	else if (scr == 8 && SCANNING == 3) toast = grab(s_tone_scan, 0);
	else if (scr == 8 && DC_ALARM) { toast = DC_ALARM == 2 ? "LOW VOLTAGE" : "HIGH VOLTAGE"; U.red = 1; }
	if (toast && toast[0]) {
		u32 c = U.p[BOX] = (u16)(U.red ? U.p[RED] : acc);
		for (d = put(t, toast) - 1; d > t; d--) if (*d == ':') *d = ' ';
		if (!U.toast) area(AT(0, 102, 159, 125), bg);
		U.toast = 1;
		if (fresh(E_BOX, c)) { card(2, 105, 157, 125, c, bg); U.h[E_TOAST] = U.h[E_LEVEL] = 0; }
		line(E_TOAST, U.red ? TXT : BG, t);
		i = scr != 13 ? 0 : POPUP == 3 ? 6u + POPUP_VAL * 148u / 9u : POPUP == 4 ? 6u + (POPUP_VAL + 1u) * 37u / 9u : 0;
		if (fresh(E_LEVEL, i)) { area(AT(6, 122, 153, 123), i ? mix(c, bg, 1) : c); if (i > 6u) box(6, 122, i - 1u, 123, bg); }
	} else {
		if (U.toast) { U.toast = 0; area(AT(0, 102, 159, 125), bg); U.h[E_BOX] = U.h[E_ZONE] = U.h[E_DOTS] = U.h[E_KEY + 2] = U.h[E_KEY + 5] = 0; }
		if (S.zones_on && !vfo) {
			u32 z = S.zone[side], x = 78, seen = 1;
			if (z) x95_zone_name(S.raw, (u8)z, t); else put(t, "ALL CHANNELS");
			for (i = 1; i <= X95_ZONES; i++) if (x95_zone_first(x95_zone_map(S.raw, (u8)i), OCC) != 0xFFu) { seen |= 1u << i; x -= 3u; }
			line(E_ZONE, TXT, t);
			if (fresh(E_DOTS, seen << 8 | z))
				for (i = 0; i <= X95_ZONES; i++) if (seen >> i & 1u) { box(x, 120, x + 3u, 122, i == z ? acc : faint()); x += 6u; }
		} else {
			line(E_ZONE, TXT, (const char *)CALLSIGN);
			if (fresh(E_DOTS, 0)) area(AT(28, 120, 131, 122), bg);
		}
	}

	// What the six keys do
	for (i = 0; i < 6; i++) {
		u32 c = KEYMAP(i), x = i / 3u * 158u, y = PLACE[E_KEY + i][2];
		const char *k = c == 4 && !(OPT(0x1B) & 1u) ? vfo ? "FRQ" : "CH" : c < 38u ? KEYNAME(c) : "";
		if (U.toast && i % 3u == 2u) continue;
		if (U.h[E_KEY + i] == 0) box(x, y + 1u, x + 1u, y + 9u, acc);
		line(E_KEY + i, DIM, k);
	}
}

// --- Spectrum and search ---
enum { TOP = 62, FALL = 87, FALL_ROWS = 24 };	// the bars, a line with the pointer, then the waterfall
static u32 bar_x(u32 i) { return 5u + i * 150u / W.cols; }	// the bars always fill the width
static void sweep_screen(void)
{
	char t[40], *d;
	u32 hold = W.held, sel = W.mode == 2 ? W.i : W.cur < W.cols ? W.cur * W.per : W.peak, bg = U.p[BG];

	d = put(t, W.mode == 2 ? "SEARCH  " cD : "SPECTRUM  " cD);
	d = num(d, W.step / 100u, 2); if (W.step % 100u) { *d++ = '.'; d = num(d, W.step % 100u, 2); }
	put(d, " KHZ STEP");
	line(E_TITLE, ACC, t);
	d = put(mhz(t, W.f0, 3), " - "); mhz(d, W.f0 + (W.n - 1u) * W.step, 3);
	line(E_RANGE, DIM, t);
	mhz(t, W.f0 + sel * W.step, 3);
	line(E_PEAK, hold ? GREEN : TXT, t);
	if (hold) {
		d = put(t, W.st == SW_TONE ? cD "TRYING " : cT);
		if (W.tone > SW_TONES) put(d, "NO TONE"); else if (W.tone) tone(d, RECORD);
	} else if (W.mode == 2) put(t, "SEARCHING");
	else num(put(t, "LEVEL "), W.cur < W.cols ? W.bar[W.cur] & 15u : W.top, 1);
	line(E_FOUND, DIM, t);
	for (u32 i = 0; i < W.cols; i++) {	// high half of a bar: the level it is drawn at
		u32 v = W.bar[i] & 15u, x = bar_x(i), x1 = bar_x(i + 1u) - 1u;
		if (i == W.i / W.per && !W.fresh) {	// the waterfall: a line for each sweep, round and round
			box(x, FALL + W.row, x1, FALL + W.row, heat(v));
			box(x, FALL + (W.row + 1u) % FALL_ROWS, x1, FALL + (W.row + 1u) % FALL_ROWS, faint());
		}
		if (W.bar[i] >> 4 == v && !W.fresh) continue;
		W.bar[i] = (u8)(v << 4 | v);
		if (W.cols < 50u) x1--;
		box(x, TOP, x1, TOP + 18u - 2u * v, bg);
		box(x, TOP + 19u - 2u * v, x1, TOP + 19u, v ? heat(v) : faint());
	}
	W.fresh = 0;
	if (fresh(E_DOTS, sel << 16 | W.i)) {
		area(AT(4, TOP + 21, 155, TOP + 22), bg);
		for (u32 k = 0; k < 2; k++) {		// where the sweep is, and the pointer
			u32 x = bar_x((k ? sel : W.i) / W.per);
			box(x - 1u, TOP + 21u, x + 1u, TOP + 22u, k ? U.p[ACC] : faint());
		}
	}
}

// --- Start-up ---
// Which of the start-up scenes, PC pictures and start-up tunes this radio gets: tools/build.py. As it comes: 0, 2 and 0
#ifndef SCENE
#define SCENE 0
#define PCVIEW 2
#define TUNE 0
#endif
// The tunes. NOTES: just before the name is complete. LETTER: a letter lights up
#if TUNE == 0			// three rising notes. Sent twice, it skips its long first pause
#define NOTES(when)	if ((when) && !(START_OFF)) { beep(13); beep(13); }
#elif TUNE == 1			// two quick high beeps
#define NOTES(when)	if ((when) && !(START_OFF)) beep(7);
#elif TUNE == 2			// a quick burst of six
#define NOTES(when)	if ((when) && !(START_OFF)) beep(12);
#else				// 3: a beep for each letter. 4: the radio's own chime, in sound.c
#define NOTES(when)
#endif
#if TUNE == 3
#define LETTER(when)	if ((when) && !(START_OFF)) beep(1);
#else
#define LETTER(when)
#endif

// An antenna keys the call sign in Morse. Its waves go up behind the letters, and a satellite passes over
static u32 name_x(const char *s) { return (160u - width(&BIG, s)) / 2u; }
static __attribute__((unused)) void letters(const char *s, u32 from, u32 to, u32 fg)
{
	u32 x = name_x(s);
	for (u32 i = 0; s[i]; i++) {
		if (i >= from && i < to) cell(x, 49, 73, 71, &BIG, (u8)s[i], fg, U.p[BG], 0);
		x += advance(&BIG, (u8)s[i]);
	}
}
static __attribute__((noinline)) void dot(u32 x, u32 y, u32 w, u32 h, u32 c) { box(x, y, x + w - 1u, y + h - 1u, c); }

static __attribute__((unused)) u32 shade(u32 c, u32 far) { return mix(U.p[BG], c, 3u - far / 6u); }	// a wave fades on its way
// Half a circle around the top of the antenna, in blocks of 2 x 2, not across the call sign
static __attribute__((unused)) void wave(u32 r, u32 left, u32 c)
{
	int x = (int)r, y = 0, e = 1 - x;
	while (x >= y) {
		for (u32 k = 0; k < 4u; k++) {
			int a = k & 1u ? x : y, b = k & 1u ? y : x;
			u32 px = (u32)(79 + 2 * (k & 2u ? a : -a)), py = (u32)(100 - 2 * b);
			if (py - 47u > 27u || px + 4u < left || px > 162u - left) dot(px, py, 2, 2, c);
		}
		y++;
		if (e >= 0) { x--; e -= 2 * x; }
		e += 2 * y + 1;
	}
}
#if SCENE == 0
static u32 sky(u32 x) { int d = (int)x - 80; return 8u + (u32)(d * d) / 320u; }
static void satellite(u32 x)
{
	u32 y = sky(x), bg = U.p[BG];
	dot(x - 8u, y - 2u, 15, 7, bg);				// what the last moment left
	if (x > 151u) return;
	dot(x - 6u, y, 13, 3, U.p[DIM]); dot(x - 2u, y - 1u, 5, 5, bg); dot(x - 1u, y - 1u, 3, 5, U.p[TXT]);
}
#endif
#if SCENE == 0 || SCENE == 8
// From 0 to Z. The lowest bit comes first: 0 for a dot, 1 for a dash, and a 1 after the last
static const u8 MORSE[43] = { 63,62,60,56,48,32,33,35,39,47,1,1,1,1,1,1,1,6,17,21,9,2,20,11,16,4,30,13,18,7,5,15,22,27,10,8,3,12,24,14,25,29,19 };

#endif
#include "scenes.h"
#if SCENE == 0
// Moment t of it, 40 ms each. False: that was the last one
static bool launch(const char *s, u32 t)
{
	u32 at = TUNE == 3 ? 12 : 6, bg = U.p[BG], left = name_x(s), x = t * 2u + 8u;	// with a beep for each letter, a little later: the RF board must be ready
	if (!t) {
		area(AT(78, 101, 81, 104), U.p[ACC]); area(AT(79, 105, 80, 118), U.p[DIM]); area(AT(74, 119, 85, 120), U.p[DIM]);
	}
	if (x < 154u) {
		satellite(x);
		if (t & 1u && t > 6u) dot(x - 12u, sky(x - 12u) + 1u, 1, 1, U.p[DIM]);
	}
	for (u32 a = t & 7u; a <= t && a < 17u; a += 8u) {
		if (a) wave(a * 2u, left, bg);
		if (a < 16u && t - a < 64u) wave(a * 2u + 2u, left, shade(U.p[ACC], a));
	}
	for (x = left; *s; s++) {
		u32 c = (u8)*s, a = advance(&BIG, c), q = c - (c < 'a' ? '0' : 'P'), m = q < 43u ? MORSE[q] : 1u, end = at, w;
		for (w = m; w > 1u; w >>= 1) end += (w & 1u) * 2u + 2u;
		w = x + a / 2u + 2u - (end - at) * 5u / 4u;	// its code, centred under it
		for (; m > 1u; m >>= 1) {
			u32 d = (m & 1u) + 1u;
			if (t >= at && t < end) dot(w, 80, d * 5u - 3u, 3, U.p[ACC]);
			w += d * 5u; at += d * 2u;
		}
		NOTES(t + 5u == end && !s[1]);
		LETTER(t == end);
		if (!t || t == end) { cell(x, 49, 73, 71, &BIG, c, U.p[t ? TXT : CARD], bg, 0); dot(left - 16u, 80, 192u - 2u * left, 3, bg); }	// at first in the dark
		at = end + 2u; x += a;
	}
	return t < at || t < 74u;
}
#endif

// Power-on screen: only the first moment. Stock draws it before its tasks run and before the display is on
void x_splash(u32 x0, u32 x1, u32 y, u32 size, const char *s)
{
	char name[8];
	(void)x0; (void)x1; (void)y; (void)size; (void)s;
	theme();
	S.intro = INTRO; U.oy = 0;
	text(name, (volatile u8 *)CALLSIGN, 7);
	launch(name, 0);
}
// The rest of it. It starts while stock still waits (screen 0) and goes on in place of the first channel screen (8). The radio
// works by then. A key, a PC or a transmission ends it
static void intro(void)
{
	char name[8];
	u32 t = 0, since = TICKS, key = PRESSED;
	S.intro = 0;
	U.oy = 0;
	text(name, (volatile u8 *)CALLSIGN, 7);
	for (bool more = true; PRESSED == key && !(SCREEN & 0xF7u) && !(TXFLAGS & 1u); s_delay(1)) {
		if (TICKS - since < t * 8u) continue;
		if (!more) break;
		more = launch(name, ++t);
		if (more) continue;
		U.oy = 22; U.h[E_UNDER] = 0;
		line(E_UNDER, DIM, cS "RT95-OPEN " X95_VERSION);
		t += 12u;					// half a second to read it
	}
	listen(0);						// what is received is heard from here on
}

// --- Hooks ---
// A computer reads the radio (state 3) or writes to it (4): waves leave the antenna, or come in to it
#include "pcviews.h"
static void pc_screen(void)
{
	bool in = EEBUF[0] == 4;
	u32 at = V16(0x2000044Eu), done = at * 100u / 0x3270u, c = U.p[in ? YEL : GREEN];
	char s[8];
	if (done > 100u) done = 100;
	put(plain(s, done), cM "%");
	line(E_PEAK, TXT, s);
	line(E_FOUND, DIM, in ? "PC IS WRITING" : "PC IS READING");
#if PCVIEW != 2
	at >>= 4;
	u32 pct = done, t = at;
	if (fresh(E_DOTS, PCKEY)) pc_view(in, pct, t, c);
#else
	at >>= 5;						// a step for every second block
	if (fresh(E_DOTS, at)) {
		area(AT(79, 101, 80, 110), U.p[DIM]);
		for (u32 r = 1; r < 17u; r++) wave(r, 999, (in ? r + at : r - at) & 7u ? U.p[BG] : shade(c, r - 1u));
	}
#endif
	if (fresh(E_LEVEL, done)) {
		done = 8u + done * 144u / 100u;
		box(8, 118, done - 1u, 121, c); box(done, 118, 151, 121, faint());
	}
}
__attribute__((used)) void redraw_body(void)
{
	bool off = V8(0x20000054u) & 0x40u;			// the display is switched off
	bool pc = SCREEN == 6 && EEBUF[0] - 3u < 2u;
	theme();
	if (off || (!pc && S.intro != INTRO && (SCREEN < 8 || SCREEN > 17)) || TESTMODE) { U.full = 1; s_redraw_all(); return; }
	if (S.intro == INTRO) { intro(); x_off(); return; }	// a key may have opened a menu meanwhile: look again
	if (V8(0x20000118u)) { V8(0x20000118u) = 0; FLAGS = 0xFFFFFFFFu; }
	if (FLAGS & 0xC0000000u) U.full = 1;
	if (U.full) {
		FLAGS = (FLAGS & 0x40000000u) | 0x80000000u;	// let the stock routine turn the picture and clear it, nothing more
		s_redraw_all();
		zero(U.h, sizeof(U.h));
		U.full = 0; U.toast = 0; W.fresh = 1;
	}
	FLAGS = 0;
	U.oy = OPT(0x11) ? 0 : 2;				// the panel sits two rows lower one way up than the other
	if (pc) pc_screen(); else if (W.mode) sweep_screen(); else channel_screen();
}
__attribute__((naked)) void x_redraw(void)
{
	__asm volatile("push {r4, lr}\n mov r4, sp\n ldr r12, =" UI_STACK "\n mov sp, r12\n bl redraw_body\n mov sp, r4\n pop {r4, pc}\n .ltorg\n");
}

static bool in_menu(void) { return SCREEN >= 0x12 && SCREEN <= 0x1B; }
static u32 paper(u32 c)					// stock colours of areas
{
	switch (c) {
	case 0x0000: return U.p[BG];
	case 0xFFFF: return U.p[in_menu() ? BG : TXT];
	case 0x961D: return U.p[CARD];
	case 0x0252: return mix(U.p[BG], U.p[ACC], 1);
	case 0x001F: return U.p[ACC];
	case 0x8D9D: return faint();
	case 0xF800: return U.p[RED];
	case 0x07E0: return U.p[GREEN];
	}
	return c;
}
static u32 ink(u32 c) { return c == 0 ? mix(U.p[DIM], U.p[TXT], 2) : c == 0xFFFF ? U.p[TXT] : c == 0x07E0 ? U.p[YEL] : paper(c); }

void x_fill(u32 x0, u32 y0, u32 x1, u32 y1, u32 c)
{
	theme();
	if (U.grab) return;
	x_paint(x0 & 0xFFu, y0 & 0xFFu, x1 & 0xFFu, y1 & 0xFFu, c == 0x0252 && x0 >= 0x94 ? U.p[ACC] : paper(c));
}

// Stock clears the screen past the routine above
void x_clear(u32 c) { theme(); x_paint(0, 0, 159, 127, paper(c)); }

static const font_t *font(u32 size) { return size > 0x10u ? &BIG : size > 0x0Au ? &MED : &SMALL; }
static u32 spread(u32 c, u32 size) { return size != 0x20 ? 0 : c == 'M' || c == 'W' ? 19 : 16; }	// stock sets its largest text on a fixed pitch

u32 x_char(u32 x, u32 y, u32 c, u32 size)
{
	const font_t *f = font(size);
	u32 rows = f == &MED ? 14 : f == &BIG ? 22 : size < 9u ? 8 : 9, top = y & 0xFFu;
	theme();
	if (U.grab) {
		if (U.n < sizeof(U.buf) - 1u) U.buf[U.n++] = (char)c;
		if (FG == 0xF800) U.red = 1;
		return x;
	}
	return cell(x & 0xFFu, top, top + rows - 1u, top + rows - (f == &MED ? 3u : f == &BIG ? 4u : 1u), f, c, ink(FG), paper(PAPER), spread(c, size));
}
u32 x_width(u32 c, u32 size)
{
	return size == 0x20 ? 16 : advance(font(size), size == 8 ? c : c + 32u);
}
u32 x_lead(void) { return 0; }		// blank columns before a character: ours have none

// A letter of an upright key label (the key setup screen)
void x_vchar(u32 x0, u32 x1, u32 y, u32 c) { cell(x0, y, y + 9u, y + 8u, &SMALL, c, ink(FG), paper(PAPER), x1 - x0 + 1u); }

// Menus: no scroll arrows, and "Exit" spelled out
void x_arrow(void) { }
__attribute__((naked)) void x_exit(void) { __asm volatile("adr r2, 1f\n b.w s_menu_text\n .p2align 2\n1: .asciz \"Exit\"\n .p2align 1\n"); }	// the text is the third thing it is given

// Stock draws the two screens around switching off from a task whose stack is too small for it: it runs over into the settings
// in memory. The display task draws them instead, while that task sleeps
__attribute__((noinline)) void x_off(void) { s_redraw(0xFFFFFFFFu); }

// --- The items COLOR, CALL, BOOT SND, PC SND and KEY BEEP at the end of FUNC MENU ---
extern void s_field(u32, u32, u32, u32, u32, u32, u32, const char *);
extern void s_menu_item(u32, u32, u32, u32);
extern u32 s_item(void);
extern void s_press(u32);
enum { COLOR_ITEM = 23, CALL_ITEM, CALL_CHARS = 37 };	// the call sign takes the first characters of C_BIG: a space, A to Z, 0 to 9
// What an item's choice counts for in settings byte 3, how many choices it has, and the first of their words
static const u8 CHOICE[5][3] = { { 1, 10, W_STYLE }, { 0, 0, 0 }, { 50, 2, W_ONOFF }, { 10, 5, W_SOUND }, { 100, 2, W_ONOFF } };
static u32 choice(const u8 *c) { return OPT(3) / c[0] % c[1]; }

static __attribute__((noinline)) void field(u32 x, u32 y, u32 w, u32 tx, const char *s) { s_field(x, y, w, 0x12, tx, y + 2u, 0x10, s); }
void x_item(u32 y, u32 i, u32 chosen, u32 value_only)
{
	char n[3], call[8];
	const char *v = call;
	u32 item = i + (i > 0x15u ? (V8(0x20000055u) >> 4 & 1u) ^ 1u : 0) - COLOR_ITEM;	// stock hides one item when it has no radio mic
	if (item > 4u) {
		if (i < COLOR_ITEM) s_menu_item(y, i, chosen, value_only);	// not the row after the last, there for a moment when a radio mic is unplugged: stock crashes on it
		return;
	}
	num(n, i + 1u, 2);
	PAPER = 0x0252; FG = chosen ? 0xFFFF : 0;
	field(7, y, 0x11, 8, n);
	if (!chosen) PAPER = 0x961D;
	field(27, y, 0x46, 29, word(W_ITEM + item));
	chosen = chosen && EDITING;
	if (item != 1u) { const u8 *c = CHOICE[item]; v = word(c[2] + choice(c)); if (chosen) FG = 0x07E0; }
	else {
		for (i = 0; i < 7u; i++) call[i] = chosen && i == S.spot && CALLSIGN[i] == ' ' ? '_' : CALLSIGN[i];
		text(call, (const u8 *)call, 7);
		if (chosen) { V8(0x20000104u) = S.spot; V16(0x20000106u) = 0x07E0; V8(0x20000108u) = 1; }	// stock can give one letter its own colour
	}
	i = item & 1u ? 80 : 95;			// CALL and PC SND can have seven letters: more room
	field(i, y, 145u - i, i, v);
	FG = 0; PAPER = 0x961D;
}
void x_change(u32 i, u32 up)
{
	u32 item = i - COLOR_ITEM;
	if (item > 4u) { ((void (*)(u32, u32))S.stock_change)(i, up); return; }
	const u8 *c = CHOICE[item];
	if (i != CALL_ITEM) {
		u32 v = choice(c);
		OPT(3) = (u8)(OPT(3) % 200u + ((v + (up ? 1u : c[1] - 1u)) % c[1] - v) * c[0]);
		s_send(0x8D);					// stock's own way to save the settings block
		i = 0xFFFFFFFFu;
	} else {
		for (i = 0; i < CALL_CHARS && C_BIG[i] != CALLSIGN[S.spot]; i++) { }
		CALLSIGN[S.spot] = C_BIG[(i + (up ? 1u : CALL_CHARS - 1u)) % CALL_CHARS];
		S.unsaved = 1;
		i = 2;
	}
	s_redraw(i);
}
// The knob pressed in a menu. Stock starts or ends a change with it; in a call sign it goes to the next letter first
void x_press(u32 a)
{
	if (SCREEN == 0x13 && s_item() == CALL_ITEM) {
		if (EDITING && S.spot < 6u) { S.spot++; s_redraw(2); return; }
		S.spot = 0;
	}
	s_press(a);
}
