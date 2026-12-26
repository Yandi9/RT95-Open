// SPDX-License-Identifier: MIT
// rt95-open: feature core for the Retevis RT95 VOX (RT95-P) front panel. No libc, no heap, no hardware access.
// Data lives inside CHIRP's clone range (0x0000-0x329F), so any CHIRP backs it up and restores it.
#ifndef X95_H
#define X95_H
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>

typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32;

#define X95_VERSION	"0.7"
#define X95_CHANNELS	200u

#define X95_A_NAMES	0x1C80u		// stock 5-tone entries 1-99, reused: 16-byte header, then 200 x 15
#define X95_A_ZONES	0x30F0u		// 272 bytes that no stock code reads
#define X95_A_SET	0x3220u		// 32 bytes that no stock code reads

// Settings block. Invalid or blank: every feature is off and the radio behaves as stock
enum { X95_F_NAMES = 1, X95_F_ZONES = 2, X95_F_COLORS = 4 };
enum { X95_TX_STOCK = 0, X95_TX_CONFIRM = 1, X95_TX_HAMONLY = 2 };
#define X95_SET_LEN	32u
typedef struct { u8 flags, tx_policy, zone[2], dwell, spare; u16 color[8]; } x95_set_t;		// as in the memory chip, from its third byte on
bool x95_set_load(x95_set_t *s, const u8 raw[X95_SET_LEN]);

// Long names: 14 characters and a check byte over the channel they were written for
#define X95_NAME_LEN	14u
#define X95_NAME_REC	15u
u32 text(char *out, const volatile u8 *in, u32 n);	// without the spaces at the end. Gives the length
u16 x95_name_addr(u8 ch);			// ch 0-199
bool x95_name_hdr_ok(const u8 hdr[16]);
u8 x95_name_check(const u8 name[X95_NAME_LEN], const u8 *chan);	// chan: 32-byte stock record
bool x95_name_get(const u8 rec[X95_NAME_REC], const u8 *chan, char out[X95_NAME_LEN + 1]);

// Zones: 8 header bytes, then 8 x { 8-character name, 200-bit map }
#define X95_ZONES	8u
#define X95_ZONE_NAME	8u
#define X95_ZONE_LEN	272u
u16 x95_crc16(const u8 *p, u32 n);
bool x95_zones_ok(const u8 *raw);
void x95_zone_name(const u8 *raw, u8 zone, char out[X95_ZONE_NAME + 1]);	// zone 1-8
const u8 *x95_zone_map(const u8 *raw, u8 zone);				// NULL: all channels
static inline bool x95_bit(const u8 *m, u8 i) { return (m[i >> 3] >> (i & 7u)) & 1u; }
u8 x95_zone_first(const u8 *map, const u8 *occ);	// first live channel, 0xFF none
u8 x95_zone_step(const u8 *raw, const u8 *occ, u8 zone, bool up);

// Same contract as the stock stepper: `ch` (0-199) is already moved one place; returns the first channel at or past it
// that every given map allows, or 0xFF
u8 x95_seek(u8 ch, bool up, const u8 *occ, const u8 *zone, const u8 *scan, const u8 *skip);

// Transmit guard. Frequencies in 10 Hz units, as the stock code holds them
typedef struct { u32 f10, tick; u8 armed; } x95_guard_t;
bool x95_tx_allowed(x95_guard_t *g, u8 policy, u32 f10, u32 tick, u32 window, bool can_confirm);
#endif
