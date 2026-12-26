// SPDX-License-Identifier: MIT
#include "x95.h"

static u8 crc8(u8 c, const u8 *p, u32 n)
{
	while (n--) {
		c ^= *p++;
		for (u32 i = 0; i < 8; i++) c = (u8)((c << 1) ^ ((c & 0x80u) ? 0x07u : 0u));
	}
	return c;
}
// Text of n characters, spaces at its end left out. Gives its length
__attribute__((noinline)) u32 text(char *out, const volatile u8 *in, u32 n)
{
	u32 end = 0;
	for (u32 i = 0; i < n; i++) {
		u32 c = in[i];
		if (c - 0x21u > 0x5Du) c = ' '; else end = i + 1u;
		out[i] = (char)c;
	}
	out[end] = 0;
	return end;
}

bool x95_set_load(x95_set_t *s, const u8 raw[X95_SET_LEN])
{
	s->flags = 0; s->tx_policy = 0;
	if (raw[0] != 'Y' || raw[1] != 1) return false;
	if (crc8(0x5A, raw, X95_SET_LEN - 1) != raw[X95_SET_LEN - 1]) return false;
	for (u32 i = 0; i < sizeof(*s); i++) ((u8 *)s)[i] = raw[2u + i];
	return true;
}

u16 x95_name_addr(u8 ch) { return (u16)(X95_A_NAMES + 16u + ch * X95_NAME_REC); }
bool x95_name_hdr_ok(const u8 h[16]) { return h[0] == 'Y' && h[1] == 'L' && h[2] == 'N' && h[3] == 1; }

u8 x95_name_check(const u8 name[X95_NAME_LEN], const u8 *chan)
{
	return crc8(crc8(crc8(0x5A, chan, 4), chan + 24, 6), name, X95_NAME_LEN);	// receive frequency, stock name, long name
}

bool x95_name_get(const u8 rec[X95_NAME_REC], const u8 *chan, char out[X95_NAME_LEN + 1])
{
	return text(out, rec, X95_NAME_LEN) && x95_name_check(rec, chan) == rec[X95_NAME_LEN];
}

u16 x95_crc16(const u8 *p, u32 n)
{
	u16 c = 0xFFFF;
	while (n--) {
		c ^= (u16)(*p++ << 8);
		for (u8 i = 0; i < 8; i++) c = (u16)((c << 1) ^ ((c & 0x8000u) ? 0x1021u : 0u));
	}
	return c;
}

bool x95_zones_ok(const u8 *r)
{
	return r[0] == 'Y' && r[1] == 'Z' && r[2] == 1 && r[3] <= X95_ZONES &&
	       x95_crc16(r + 8, X95_ZONE_LEN - 8) == (u16)(r[4] | (r[5] << 8));
}

static const u8 *zrec(const u8 *raw, u8 zone) { return raw + 8 + (zone - 1u) * 33u; }

void x95_zone_name(const u8 *raw, u8 zone, char out[X95_ZONE_NAME + 1])
{
	text(out, zrec(raw, zone), X95_ZONE_NAME);
}

const u8 *x95_zone_map(const u8 *raw, u8 zone)
{
	return (zone == 0 || zone > X95_ZONES) ? NULL : zrec(raw, zone) + X95_ZONE_NAME;
}

u8 x95_zone_first(const u8 *map, const u8 *occ) { return x95_seek(0, true, occ, map, NULL, NULL); }

u8 x95_zone_step(const u8 *raw, const u8 *occ, u8 zone, bool up)
{
	for (u8 n = 0; n <= X95_ZONES; n++) {
		zone = up ? (zone >= X95_ZONES ? 0 : (u8)(zone + 1)) : (zone == 0 ? X95_ZONES : (u8)(zone - 1));
		if (zone == 0 || x95_zone_first(x95_zone_map(raw, zone), occ) != 0xFF) return zone;
	}
	return 0;
}

u8 x95_seek(u8 ch, bool up, const u8 *occ, const u8 *zone, const u8 *scan, const u8 *skip)
{
	if (ch >= X95_CHANNELS) ch = 0;
	for (u8 n = 0; n < X95_CHANNELS; n++) {
		if (x95_bit(occ, ch) && (!zone || x95_bit(zone, ch)) && (!scan || x95_bit(scan, ch)) &&
		    (!skip || !x95_bit(skip, ch))) return ch;
		ch = up ? (ch >= X95_CHANNELS - 1 ? 0 : (u8)(ch + 1)) : (ch == 0 ? X95_CHANNELS - 1 : (u8)(ch - 1));
	}
	return 0xFF;
}

bool x95_tx_allowed(x95_guard_t *g, u8 policy, u32 f10, u32 tick, u32 window, bool can_confirm)
{
	bool go = g->armed && g->f10 == f10 && (u32)(tick - g->tick) <= window;
	if (f10 < 13700000u || f10 - 16237500u <= 20000u) return false;	// aircraft and NOAA weather: never, whatever the setting
	if (policy == X95_TX_STOCK || f10 - 14400000u <= 400000u || f10 - 42000000u <= 3000000u	/* 144-148 and 420-450 MHz */) { g->armed = 0; return true; }
	if (policy == X95_TX_HAMONLY || !can_confirm) return false;
	if (go) { g->tick = tick; return true; }			// each over keeps it confirmed
	g->armed = 1; g->f10 = f10; g->tick = tick;
	return false;
}
