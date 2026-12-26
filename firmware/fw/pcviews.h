// SPDX-License-Identifier: MIT
// rt95-open: the other pictures for while a computer reads or writes the radio. Only one is in a radio:
// tools/build.py --pc N. Part of ui.c. Not there: 2, the one in ui.c.
// `in`: the computer writes. `t` counts the blocks of 16 bytes. Drawn only when the number KEY says is another
#if PCVIEW == 1			// Cable: packets run along it between the radio and the computer
#define PCKEY t
static void pc_view(bool in, u32 pct, u32 t, u32 c)
{
	static const u8 PART[31] = { 8, 74, 37, 95, DIM,  10, 76, 35, 93, BG,  13, 79, 24, 86, ACC,	// the radio, and the computer
		118, 70, 151, 93, DIM,  120, 72, 149, 91, BG,  129, 94, 140, 96, DIM };
	(void)pct;
	if (!U.h[E_LEVEL])				// the first time
		for (const u8 *p = PART; p[0]; p += 5) box(p[0], p[1], p[2], p[3], U.p[p[4]]);
	if (in) t = 0u - t;
	for (u32 x = 40; x < 116u; x += 2) dot(x, 82, 2, 6, U.p[BG] ^ ((x / 2u - t) & 4u ? 0 : U.p[BG] ^ c));
}
#elif PCVIEW == 3		// Memory map: a cell for each piece of the memory
#define PCKEY pct
static void pc_view(bool in, u32 pct, u32 t, u32 c)
{
	(void)in; (void)t;
	for (u32 i = 0; i < 120u; i++) dot(11u + i % 20u * 7u, 67u + i / 20u * 7u, 5, 5, i * 5u < pct * 6u ? c : i * 5u < pct * 6u + 5u ? U.p[TXT] : faint());
}
#elif PCVIEW == 4		// Arrows
#define PCKEY (t / 4u)
static void pc_view(bool in, u32 pct, u32 t, u32 c)
{
	(void)pct;
	for (u32 i = 0; i < 100u; i++) {			// four arrows of 25 rows, each row from edge to edge: the same program may read first and then write
		u32 y = i % 25u, k = i / 25u, x = 38u + k * 22u, ink = mix(faint(), c, (k - t / 4u) & 3u);
		k = y < 13u ? y : 24u - y;
		if (in) { x = 142u - x; k = 14u - k; }
		dot(x, 74u + y, 20, 1, U.p[BG]);
		dot(x + k, 74u + y, 6, 1, ink);
	}
}
#elif PCVIEW == 5		// Bits: they rise to the computer, or fall into the radio
#define PCKEY (t / 8u)
static void pc_view(bool in, u32 pct, u32 t, u32 c)
{
	(void)pct;
	t = t / 8u * 9u;
	if (in) t = 0u - t;
	for (u32 y = 74; y < 119u; y += 9)
		for (u32 x = 9; x < 153u; x += 9) {
			u32 k = x * ((y + t) * 5u + x) >> 3;	// looks random, and moves by a row with each step
			cell(x, y - 8u, y, y, &SMALL, '0' + (k & 1u), k & 6u ? faint() : c, U.p[BG], 8);
		}
}
#elif PCVIEW == 6		// Call sign: it fills up
#define PCKEY pct
static void pc_view(bool in, u32 pct, u32 t, u32 c)
{
	char s[8];
	(void)in; (void)t;
	text(s, (volatile u8 *)CALLSIGN, 7);
	for (u32 x = name_x(s), i = 0; s[i]; i++)
		x = cell(x, 72, 96, 94, &BIG, (u8)s[i], i * 100u < pct * 6u ? (i + 1u) * 100u <= pct * 6u ? c : U.p[TXT] : U.p[CARD], U.p[BG], 0);
}
#endif
