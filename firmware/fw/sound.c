// SPDX-License-Identifier: MIT
// rt95-open: sounds. The RF board makes them: the front panel only sends the number of one it knows. docs/hardware.md lists them.
// Settings byte 3 is a sum: the colours 0-9, 10 x the sound of a transfer (0 sci-fi, 1 blips, 2 scale, 3 packets, 4 none),
// 50 with the start-up sound off, 100 with the key beeps off
#include "stock.h"
#include "ui.h"
#ifndef TUNE
#define TUNE 0
#endif

#define TRANSFER	(OPT(3) / 10u % 5u)

// Stock's sender of sounds, past its first two instructions, where the jump to x_beep is. It sends nothing while the BEEP setting is 0
__attribute__((naked, noinline)) static void send(void) { __asm volatile("push {r4, lr}\n movs r4, #6\n b.w s_beep_on\n"); }
void beep(u32 k)
{
	while (S.own) s_delay(1);		// one at a time: x_chime may still be busy, in another task
	if (BEEP == 3) return;			// the RF board has missed the start of its receiver. Stock keeps asking for it: nothing may take its place
	S.own = 1; BEEP = (u8)k; send(); S.own = 0;
}
// What stock asks for is because of a key, but for 3, which starts the receiver, and 8: the time-out timer has stopped a transmission
void x_beep(void)
{
	if (OPT(3) / 100u & 1u && !S.own && BEEP != 3 && BEEP != 8) BEEP = 0;
	send();
}

// Stock's start-up chime. The RF board sets its receiver up when it gets this one, so it has to be sent, but it is played at
// volume 0: the start-up scene has a sound of its own. After a transfer it is heard: all done
void x_chime(void)
{
	u8 volume = OPT(0);
	S.own = 1;				// no other sound may take the place of this one, or come before the RF board has its volume back
	if (!TESTMODE) LISTEN |= 2;		// the speaker stays off until the scene ends: intro() in fw/ui.c. The request to tune that is in
	V8(0x2000005Bu) = 0;			// the same message waits at the RF board until its receiver is set up, as it always does. A
	s_send(0x9D);				// request to transmit that was left from before the radio was switched off is not sent on
	x_off();				// draws all: the scene starts now: stock waits half a second more before it asks for a screen, and before it takes keys
	BEEP = 3;
#if TUNE == 4			// the start-up tune is this chime
	if (!volume || (EEBUF[0] == 1 ? TRANSFER < 4u : !(START_OFF))) send();
#else
	if (!volume || (EEBUF[0] == 1 && TRANSFER < 4u)) send();
#endif
	else {
		OPT(0) = 0; s_send(0x8D); OPT(0) = volume;
		send();
		u8 i = 9;
		do { s_delay(20); s_send(0x8D); } while (V8(0x2000006Au) && --i);	// until the RF board has the volume back
	}
	S.own = 0;
}

// Each block of 16 bytes that goes to a computer or comes from it, in the task that handles them and after the block is done:
// a sound sent here cannot get in the way of the data. Notes from low to high, then a pause that keeps the speaker open
static void block(void)
{
	static const u8 NOTE[6] = { 2, 12, 1, 7, 5, 13 };
	u32 n = V16(0x2000044Eu) >> 4, in = EEBUF[0] == 4, kind = TRANSFER, k = 5, p;
	if (kind > 3u || !OPT(0)) return;
	p = n % (kind == 3u ? in ? 16u : 24u : in ? 4u : 6u);
	if (n > 0x326u) k = 2;				// the last one ends by itself
	else if (kind == 3u) {				// packets: a burst of five, then nothing
		if (p > 4u) return;
		k = (in ? 0x202u : 0x3242u) >> 4u * p & 15u;
	} else if (!kind) {				// sci-fi: the data picks the notes and the gaps
		if (!(n & 1u)) {
			u32 v = n * 37u + 11u;
			for (u32 i = 4; i < 20u; i++) v = (v * 31u + EEBUF[i]) & 0xFFFFu;
			v >>= 5;
			if (v & 3u) { k = v >> 2 & 3u; if (k) k++; }
		}
	} else if (!p) {				// blips, and the scale: they climb with the percentage, or go down
		k = kind == 1u ? 4u : n * 5u / 0x32Bu;
		if (in) k = 4u - k;
	} else if (!(p & 1u)) return;
	S.own = 1; BEEP = NOTE[k];
	s_send(0xA2);					// once: a sound the RF board misses is not worth making the computer wait for
	S.own = 0; BEEP = 0;
}

extern void s_post(u32, volatile u32 *);
// Stock's request to draw something again. The task that handles a computer makes one, number 2, when a block is done
void x_ask(u32 what)
{
	ASKED |= what;
	s_post(V32(0x2000011Cu), &ASKED);
	if (what == 2u && SCREEN == 6) block();
}
