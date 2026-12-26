// SPDX-License-Identifier: MIT
// rt95-open: the other start-up scenes. Only one is in a radio: tools/build.py --scene N. Part of ui.c.
// Each draws moment t of itself, 40 ms each, from the call sign alone, and says if there is more to come.
// Not there: 0, the one in ui.c.
#define NI __attribute__((noinline))

// The line under the name
static __attribute__((unused)) NI void under(u32 w) { if (w > 16u) w = 16u; if (w) box(80u - w, 77, 79u + w, 78, U.p[ACC]); }
static __attribute__((unused)) NI void fade(const char *s, u32 k) { if (k && k < 4u) letters(s, 0, 9, mix(U.p[BG], U.p[TXT], k)); }

#if SCENE == 1			// Fade: the name comes up from black while the line grows from the middle
static bool launch(const char *s, u32 t)
{
	if (!(t & 7u)) fade(s, t >> 3);
	under(t * 2u / 3u);
	NOTES(t == 19u);
	return t < 28u;
}

#elif SCENE == 2		// Spectrum: a sweep raises the bars, they fall back and leave the line
static u32 bar_h(u32 i, u32 t)
{
	u32 at = i / 2u, top = 3u + ((i * 73u + 11u) ^ (i * i * 5u)) % 6u, h;
	if (i > 10u && i < 14u) top = 9;
	if (t <= at) return 0;
	h = (t - at) * 3u; if (h > top) h = top;
	at += 14u;
	return t <= at ? h : (t - at) >= h ? 0 : h - (t - at);
}
static bool launch(const char *s, u32 t)
{
	for (u32 i = 0; i < 25u; i++) {
		u32 a = t ? bar_h(i, t - 1u) : 0, b = bar_h(i, t), x = 5u + i * 6u;
		for (u32 k = a < b ? a : b; k < (a > b ? a : b); k++) box(x, 74u - 4u * k, x + 4u, 76u - 4u * k, k < b ? heat(k + 1u) : U.p[BG]);
	}
	if (t >= 34u) { if (!(t & 1u)) fade(s, (t - 32u) / 2u); under((t - 33u) * 3u); }
	NOTES(t == 33u);
	return t < 40u;
}

#elif SCENE == 3		// Scope: a sine wave dies away into the line
static int sine(u32 x, u32 t, u32 amp)
{
	u32 p = x * 3u + t * 11u, q = p & 63u;
	int y = (int)(q * (64u - q) * amp) >> 10;
	return p & 64u ? -y : y;
}
static NI void trace(u32 t, u32 amp, u32 c)
{
	int y0 = sine(3, t, amp);
	for (u32 x = 5; x < 155u; x += 2) {
		int y = sine(x, t, amp), a = y < y0 ? y : y0, b = y < y0 ? y0 : y;
		box(x, (u32)(68 + a), x + 1u, (u32)(69 + b), c);
		y0 = y;
	}
}
static u32 amp(u32 t) { return t < 8u ? 26u : t < 21u ? 26u - (t - 8u) * 2u : 0; }
static bool launch(const char *s, u32 t)
{
	if (t < 24u) { if (t) trace(t - 1u, amp(t - 1u), U.p[BG]); if (t < 23u) trace(t, amp(t), t < 21u ? U.p[GREEN] : mix(U.p[BG], U.p[GREEN], 23u - t)); }
	else { if (!(t & 1u)) fade(s, (t - 22u) / 2u); under((t - 23u) * 3u); }
	NOTES(t == 23u);
	return t < 30u;
}

#elif SCENE == 4		// Sweep line: a line of light crosses the screen and leaves the letters behind it
static bool launch(const char *s, u32 t)
{
	u32 x = name_x(s) - 8u, end = 159u - x, at;
	if (t < 12u) { box(x, 62u - t * 3u / 2u, x + 1u, 62u + t * 3u / 2u, U.p[ACC]); return true; }	// first it comes up
	t -= 12u;
	at = x + t * 5u;
	if (t && at < end + 5u) box(at - 5u, 45, at - 4u, 79, U.p[BG]);
	for (u32 i = 0; s[i]; i++) {
		x += i ? advance(&BIG, (u8)s[i - 1u]) : 8u;
		u32 past = at - x - advance(&BIG, (u8)s[i]);
		if (past < 10u) letters(s, i, i + 1u, past < 5u ? U.p[ACC] : U.p[TXT]);
		LETTER(past < 5u);
	}
	if (at < end) box(at, 45, at + 1u, 79, U.p[ACC]);
	else under((at - end) / 2u);
	NOTES(at + 25u - end < 5u);
	return t < (end - name_x(s)) / 5u + 11u;
}

#elif SCENE == 5		// Counter: digits roll in every place and lock to the letters one after the other
static bool launch(const char *s, u32 t)
{
	u32 x = name_x(s), n = 0;
	while (s[n]) n++;
	for (u32 i = 0; i < n; i++) {
		u32 a = advance(&BIG, (u8)s[i]), lock = 21u + 4u * i;
		if (t < lock && a > 9u) cell(x, 49, 73, 71, &BIG, '0' + (t * 7u + i * 3u + (t >> 2)) % 10u, U.p[DIM], U.p[BG], a);
		else if (t == lock) cell(x, 49, 73, 71, &BIG, (u8)s[i], U.p[TXT], U.p[BG], 0);
		LETTER(t == lock);
		x += a;
	}
	n = 21u + 4u * n;
	under(t * 16u / n);
	NOTES(t + 9u == n);
	return t < n + 1u;
}

#elif SCENE == 6		// Dial: the scale of an old receiver runs in and stops, its needle turns into the line
static NI void scale(u32 off, u32 dim)
{
	for (u32 x = 5; x < 155u; x++) {
		u32 v = x + off;
		if (v % 6u) continue;
		box(x, v % 30u ? 64 : 58, x, 71, dim ? mix(U.p[BG], v % 30u ? U.p[DIM] : U.p[TXT], dim) : U.p[BG]);
	}
}
static u32 dial(u32 t) { u32 k = t < 22u ? 22u - t : 0; return 600u - k * k; }
static bool launch(const char *s, u32 t)
{
	if (t < 23u) { if (t) scale(dial(t - 1u), 0); scale(dial(t), 3); box(79, 48, 80, 78, U.p[RED]); }
	else if (t < 26u) { scale(dial(22), 25u - t); if (t == 25u) box(79, 48, 80, 78, U.p[BG]); }
	else { if (!(t & 1u)) fade(s, (t - 24u) / 2u); under((t - 25u) * 3u); }
	NOTES(t == 25u);
	return t < 32u;
}

#elif SCENE == 7		// Waves: rings leave an antenna
static NI void ring(u32 r, u32 c)
{
	int x = (int)r, y = 0, e = 1 - x;
	while (x >= y) {
		for (u32 k = 0; k < 4u; k++) {
			int a = k & 1u ? x : y, b = k & 1u ? y : x;
			u32 px = (u32)(79 + 2 * (k & 2u ? a : -a)), py = (u32)(74 - 2 * b);
			if (b > 1 && py < 74u && px < 158u) box(px, py, px + 1u, py + 1u, c);
		}
		y++; if (e < 0) e += 2 * y + 1; else { x--; e += 2 * (y - x) + 1; }
	}
}
static bool launch(const char *s, u32 t)
{
	for (u32 k = 0; k < 3u; k++) {
		u32 a = t - k * 7u;				// this ring's age
		if (a - 1u < 18u) ring(2u + (a - 1u) * 2u, U.p[BG]);
		if (a < 18u) ring(2u + a * 2u, a < 7u ? U.p[ACC] : mix(U.p[BG], U.p[ACC], a < 13u ? 2 : 1));
	}
	if (t < 32u) { box(79, 68, 80, 78, U.p[TXT]); box(78, 66, 81, 68, U.p[ACC]); }
	else if (t == 32u) box(78, 66, 81, 78, U.p[BG]);
	else { if (t & 1u) fade(s, (t - 31u) / 2u); under((t - 32u) * 3u); }
	NOTES(t == 32u);
	return t < 39u;
}

#elif SCENE == 8		// Morse: each letter is keyed under its place, then lights up
static bool launch(const char *s, u32 t)
{
	u32 at = 4, bg = U.p[BG];
	for (u32 x = name_x(s); *s; s++) {
		u32 c = (u8)*s, a = advance(&BIG, c), q = c - (c < 'a' ? '0' : 'P'), m = q < 43u ? MORSE[q] : 1u, end = at, w;
		for (w = m; w > 1u; w >>= 1) end += (w & 1u) * 2u + 2u;
		w = x + a / 2u + 2u - (end - at) * 5u / 4u;	// its code, centred under it
		for (; m > 1u; m >>= 1) {
			u32 d = (m & 1u) + 1u;
			if (t >= at && t < end) box(w, 80, w + d * 5u - 4u, 82, U.p[ACC]);
			w += d * 5u; at += d * 2u;
		}
		NOTES(t + 5u == end && !s[1]);
		LETTER(t == end);
		if (t == end) { cell(x, 49, 73, 71, &BIG, c, U.p[TXT], bg, 0); box(5, 80, 154, 82, bg); }
		at = end + 2u; x += a;
	}
	if (t > at) under((t - at) * 3u);
	return t < at + 7u;
}

#elif SCENE == 9		// Satellite: it crosses the sky and the letters light up under it
static u32 orbit(u32 x) { int d = (int)x - 80; return 32u + (u32)(d * d) / 260u; }
static NI void sat(u32 x, u32 dim, u32 lit)
{
	u32 y = orbit(x);
	box(x - 5u, y - 1u, x + 5u, y + 1u, dim); box(x - 2u, y - 1u, x + 2u, y + 1u, U.p[BG]); box(x - 1u, y - 1u, x + 1u, y + 1u, lit);
}
static bool launch(const char *s, u32 t)
{
	u32 x = 8u + t * 3u, nx = name_x(s), bg = U.p[BG];
	if (t && t < 50u) { sat(x - 3u, bg, bg); if (t > 3u) dot(x - 12u, orbit(x - 12u), 1, 1, U.p[DIM]); }
	if (t < 49u) sat(x, U.p[DIM], U.p[TXT]);
	for (u32 i = 0; s[i]; i++) {
		nx += advance(&BIG, (u8)s[i]);
		if (x - nx < 3u) letters(s, i, i + 1u, U.p[TXT]);
		LETTER(x - nx < 3u);
	}
	if (t >= 50u) for (u32 k = 0; k < 50u; k++) { u32 q = 8u + k * 3u; if (k / 17u == t - 50u) dot(q, orbit(q), 1, 1, bg); }
	if (t > 16u) under(t - 16u);
	NOTES(x + 15u - nx < 3u);
	return t < 53u;
}
#endif
