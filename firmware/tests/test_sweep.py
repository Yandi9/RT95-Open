# SPDX-License-Identifier: MIT
"""Spectrum and activity search, on a simulated aerial. Usage: test_sweep.py STOCK_DIR BUILD_DIR CONFIGURED.img [SHOTS]"""
import sys, pathlib; H = pathlib.Path(__file__).resolve().parent.parent; sys.path[:0] = [str(H / 'tools'), str(H / 'tests')]
from emu import *
import build
new = (pathlib.Path(sys.argv[2]) / 'obj' / 'patched.CDD').read_bytes(); cfg = open(sys.argv[3], 'rb').read()[:0x32A0]; shots = pathlib.Path(sys.argv[4]) if len(sys.argv) > 4 else None
fails = 0
def ok(c, what, *info):
    global fails; fails += not c; print(('PASS  ' if c else 'FAIL  ') + what, *(info if not c or info else ()), flush=True)
SCN, UP, DN, PUSH, PTT, REL, A = 8, 0x33, 0x34, 0x31, 0x39, 0x3A, 1
W = 0x20004B44; N, I, PER, F0, STEP = W + 16, W + 18, W + 20, W + 28, W + 32; BARS = W + 80; FREQ, INFO, TOP, FALL = 16, 49, 64, 89     # sweep_t, and rows of the screen
def vfo(f, step=6, **k):                          # sides A and B in VFO mode on these frequencies (10 Hz units)
    d = bytearray(cfg); base = bytearray(d[0x1900:0x1920])
    for i, x in enumerate(f):
        r = bytearray(base); r[0:4] = bytes.fromhex('%08d' % x); r[4:8] = bytes.fromhex('00060000'); r[9] = r[9] & 0x7C | 2; r[10] &= 0xFC; r[11] = 5; r[12] = 8; r[13] = 12; r[0x14] = 1; r[24:30] = b' ' * 6; d[0x1900 + 32 * i:0x1920 + 32 * i] = r
    d[0x3261] |= 1; d[0x3268] |= 1; d[0x3201] = step; d[0x320B] = 0; d[0x3223] = k.get('tx', 0)
    c = 0x5A
    for x in d[0x3220:0x323F]:
        c ^= x
        for _ in range(8): c = (c << 1) & 255 ^ (7 if c & 128 else 0)
    d[0x323F] = c; return bytes(d)
def start(img, air): h = Head(new, img); h.watch_text(); h.main.air = air; h.boot(); h.run(ticks=420); return h
mode = lambda h: h.r8(W); st = lambda h: h.r8(W + 2); held = lambda h: h.r8(W + 3)
rec = lambda h: bytes(h.u.mem_read(h.r32(0x200000B4), 32)); freq = lambda r: int(r[:4].hex())
def shot(h, n):
    if shots: h.png(shots / (n + '.png'))
def writes(h, w0): return h.main.eewrites[w0:]

print('--- 1. Spectrum: 146 to 148 MHz, 25 kHz steps, three signals')
AIR = [dict(f=14652500, level=4, tone=None), dict(f=14692500, level=8, tone=('ct', 19)), dict(f=14735000, level=2, tone=None)]
h = start(vfo((14600000, 14800000)), AIR); r0 = rec(h); m0 = h.main.ram[0]; w0 = len(h.main.eewrites)
h.event(SCN, 1, 40); ok(mode(h) == 1 and h.r8(0x200002C8) == 4, 'holding SCN in VFO mode starts it')
t0 = h.ticks; h.run(until=lambda: struct.unpack('<H', h.u.mem_read(I, 2))[0] == 80, limit=400000); n = struct.unpack('<H', h.u.mem_read(N, 2))[0]
ok(n == 81, '81 steps'); print('      one sweep takes %.1f s, %.0f ms a step (stock scan: 250 ms)' % ((h.ticks - t0) * .005, (h.ticks - t0) * 5 / 80)); h.run(ticks=60)
bars = [b & 15 for b in h.u.mem_read(BARS, 81)]; want = [0] * 81
for a in AIR: want[(a['f'] - 14600000 + 1250) // 2500] = a['level']
ok([i for i, b in enumerate(bars) if b] == [i for i, b in enumerate(want) if b] and all(bars[i] == want[i] for i in range(81)), 'every bar is as high as the signal there', bars)
ok(h.main.flags[2] & 3 == 3, 'the speaker is off while it sweeps'); shot(h, '50-spectrum')
ok(h.text(FREQ) == '146.925', 'the strongest signal is picked out', h.text(FREQ), h.text(INFO))
ok(not writes(h, w0), 'nothing written to the memory chip')
px = lambda x, y: h.lcd[(y * 160 + x) * 2] << 8 | h.lcd[(y * 160 + x) * 2 + 1]
hi = [sum(px(5 + i * 150 // 81, y) not in (0, px(5, TOP + 19)) for y in range(TOP, TOP + 20)) for i in range(81)]
ok(all((hi[i] > 3) == (want[i] > 1) for i in range(81)), 'and drawn so', hi)

on = lambda a, b: lambda t: a <= t - t1 < b
t1 = h.ticks; h.main.air = AIR + [dict(f=14620000, level=9, tone=None, on=on(0, 2200)), dict(f=14760000, level=6, tone=None, on=on(4000, 9000)), dict(f=14702500, level=5, tone=None, on=lambda t: (t // 1100) % 3 == 0)]
row0 = h.r8(W + 12); k = 0
while k < 21: r1 = h.r8(W + 12); h.run(until=lambda: h.r8(W + 12) != r1, limit=400000); k += 1
h.run(ticks=30); shot(h, '57-waterfall'); fall = lambda i: [px(5 + i * 150 // 81, FALL + (r1 + 1 - k) % 24) not in (0, px(5, TOP + 19)) for k in range(1, 21)]
ok(all(fall(37)) and all(fall(21)) and not any(fall(50)), 'waterfall: a steady signal is a line all the way down'); f = fall(8); ok(0 < sum(f) < 6 and not any(f[:10]), 'one that has gone stays further down', f)
print('--- 2. Pointing with the knob, and staying there')
h.event(UP, 0, 30); h.event(DN, 0, 30); h.event(DN, 0, 30); cur = h.text(FREQ); shot(h, '51-cursor'); ok(mode(h) == 1 and cur != '', 'the knob moves the pointer', cur); h.run(ticks=60)
h.event(PUSH, 0, 200); r = rec(h); ok(mode(h) == 0 and '%.3f' % (freq(r) / 1e5) == cur and h.r8(0x200002C8) == 0, 'pressing it tunes the VFO there', freq(r))
ok(r[4:] == r0[4:] and h.main.ram[0][:32] == r and h.main.ee[0x1900:0x1920] == r and len([x for x in writes(h, w0) if 0x1900 <= x[0] < 0x1940]) == 1, 'shift, tones and the rest are as they were; saved once', [hex(x[0]) for x in writes(h, w0)])
ok(h.main.flags[2] & 3 == 0, 'the squelch works as before')

print('--- 3. Leaving without a change')
h = start(vfo((14600000, 14800000)), AIR); r0 = rec(h); w0 = len(h.main.eewrites); l0 = h.lcd[:]; h.event(SCN, 1, 600); h.event(A, 0, 300)
ok(mode(h) == 0 and rec(h) == r0 and h.main.ram[0][:32] == r0 and not writes(h, w0), 'any other key: the VFO is exactly as before, nothing written', writes(h, w0)[:3]); ok(h.r8(0x2000148B) & 1 == 0, 'and that key does nothing else')
h.run(ticks=200); ok(h.lcd == l0, 'the channel screen is back')

print('--- 4. Activity search with tones')
def find(air, limit=60, img=None, wait=None):
    h = start(img or vfo((14600000, 14700000)), air); h.event(SCN, 1, 40); h.event(SCN, 0, 40); assert mode(h) == 2; t = h.ticks; u = h.run(until=lambda: held(h) and st(h) == 4 and h.ticks > t + 200, limit=2500000) if not wait else h.run(ticks=wait); h.run(ticks=12); return h, (h.ticks - t) * .005
inv = lambda c: next(x for x in codes if same(x, c)); codes = [int('%d' % c, 8) for c in (23, 25, 26, 31, 32, 36, 43, 47, 51, 53, 54, 65, 71, 72, 73, 74, 114, 115, 116, 122, 125, 131, 132, 134, 143, 145, 152, 155, 156, 162, 165, 172, 174, 205, 212, 223, 225, 226, 243, 244, 245, 246, 251, 252, 255, 261, 263, 265, 266, 271, 274, 306, 311, 315, 325, 331, 332, 343, 346, 351, 356, 364, 365, 371, 411, 412, 413, 423, 431, 432, 445, 446, 452, 454, 455, 462, 464, 465, 466, 503, 506, 516, 523, 526, 532, 546, 565, 606, 612, 624, 627, 631, 632, 654, 662, 664, 703, 712, 723, 731, 732, 734, 743, 754)]
def word(c):
    m = (4 << 9 | c) << 11; d = m
    for i in range(22, 10, -1):
        if m >> i & 1: m ^= 0xC75 << (i - 11)
    return d | m
def same(x, c): w = word(c) ^ 0x7FFFFF; return any((w >> k | w << (23 - k)) & 0x7FFFFF == word(x) for k in range(23))
h, t = find([dict(f=14655000, level=5, tone=('ct', 19))]); ok(h.text(FREQ) == '146.550' and h.text(INFO) == 'TSQ 123.0', 'CTCSS: found %s, tone %s, in %.0f s' % (h.text(FREQ), h.text(INFO), t)); shot(h, '52-found-ctcss'); ok(h.main.flags[2] & 3 == 1, 'and it can be heard')
r0 = bytes(h.main.ee[0x1900:0x1920]); h.event(PUSH, 0, 200); r = rec(h); ok(mode(h) == 0 and freq(r) == 14655000 and r[11] & 15 == 5 and r[12] == r[13] == 19, 'pressing the knob stays there with the tone set'); ok(r[4:11] == r0[4:11] and r[18:32] == r0[18:32], 'and the rest as it was')
h, t = find([dict(f=14655000, level=5, tone=('dcs', 0o023))]); ok(h.text(INFO) == 'D023N', 'DCS: tone %s, in %.0f s' % (h.text(INFO), t)); shot(h, '53-found-dcs')
h, t = find([dict(f=14655000, level=5, tone=('dcs', 0o754))]); ok(h.text(INFO) == 'D754N', 'the last DCS code: %s, in %.0f s' % (h.text(INFO), t))
ok(all(any(same(x, c) for x in codes) for c in codes), 'every inverted DCS code is one of the list, so none is missed'); ok(inv(0o023) == 0o047, 'D023I is found as D047N')
h, t = find([dict(f=14655000, level=5, tone=None)]); ok(h.text(INFO) == 'NO TONE', 'no tone: says so after %.0f s' % t); own = bytes(h.main.ee[0x1900:0x1920])[11:18]; h.event(PUSH, 0, 200); ok(rec(h)[11:18] == own, 'staying there keeps the VFO\'s own tone')

print('--- 5. Real life: signals that come and go')
on = lambda t: (t // 500) % 2 == 0                 # 2.5 s on, 2.5 s off: the search must carry on across the pauses
h, t = find([dict(f=14655000, level=5, tone=('ct', 30), on=on)]); ok(h.text(INFO) == 'TSQ 167.9', 'tone found across pauses: %s, in %.0f s' % (h.text(INFO), t))
stop = [10 ** 9]; h, t = find([dict(f=14655000, level=5, tone=('ct', 3), on=lambda t: t < stop[0]), dict(f=14680000, level=6, tone=('ct', 5))]); first = h.text(FREQ); stop[0] = h.ticks; h.run(until=lambda: h.text(FREQ) == '146.800' and st(h) == 4, limit=900000); h.run(ticks=12)
ok(first == '146.550' and h.text(FREQ) == '146.800' and h.text(INFO) == 'TSQ 77.0', 'when it goes, the search goes on and finds the next', first, h.text(FREQ), h.text(INFO))
h.event(UP, 0, 60); ok(not held(h) and mode(h) == 2, 'turning the knob skips it'); shot(h, '54-searching')
h.event(SCN, 0, 60); ok(mode(h) == 1, 'SCN goes back to the spectrum')

print('--- 6. Nothing may be transmitted from a sweep')
h = start(vfo((14600000, 14800000)), AIR); h.event(SCN, 1, 500); h.event(PTT, 0, 30); ok(not h.main.keyed, 'PTT while sweeping does not transmit', h.main.keyed); shot(h, '55-ptt'); h.event(REL, 0, 100); ok(mode(h) == 0, 'it stops the sweep')
h.run(ticks=1200); h.event(PTT, 0, 60); ok(h.main.keyed and all(f == 14600000 for _, f in h.main.keyed), 'the next PTT transmits, on the VFO\'s own frequency', h.main.keyed)
h = start(vfo((14600000, 14800000)), AIR); h.event(SCN, 1, 500); h.main.status[3] |= 0x40; h.run(ticks=200); ok(all(f == 14600000 for _, f in h.main.keyed), 'VOX never transmits on a swept frequency either', h.main.keyed)

print('--- 7. Ranges')
h = start(vfo((14600000, 44600000)), []); h.event(SCN, 1, 60); f0, step = h.r32(F0), h.r32(STEP); n = struct.unpack('<H', h.u.mem_read(N, 2))[0]; ok((f0, f0 + (n - 1) * step) == (14500000, 14700000), 'A and B on different bands: 1 MHz either side of the VFO')
h = start(vfo((49000000, 40000000)), [dict(f=43322500, level=7, tone=None)]); h.event(SCN, 1, 60); n, per, cols = struct.unpack('<H', h.u.mem_read(N, 2))[0], struct.unpack('<H', h.u.mem_read(PER, 2))[0], h.r8(W + 6); ok(h.r32(F0) == 40000000 and n == 3601 and cols <= 150 and per * cols >= n, 'the whole of UHF fits: %d steps, %d a bar, %d bars; the order of A and B does not matter' % (n, per, cols))
h.u.mem_write(I, struct.pack('<H', 1320)); h.run(until=lambda: struct.unpack('<H', h.u.mem_read(I, 2))[0] == 1340, limit=400000); h.u.mem_write(I, struct.pack('<H', 3599)); h.run(until=lambda: struct.unpack('<H', h.u.mem_read(I, 2))[0] == 2, limit=100000); h.run(ticks=20); ok(h.text(FREQ) == '433.225', 'and still names the exact frequency', h.text(FREQ)); shot(h, '56-wide')
d = bytearray(vfo((14600000, 14800000))); d[0x3261] &= 0xFE; h = start(bytes(d), []); h.event(SCN, 1, 60); ok(mode(h) == 0, 'in memory mode a held SCN does what it always did')
ok(not h.flashw, 'no write to program memory')
print('%s: %d failed' % ('SWEEP: ALL PASSED' if not fails else 'PROBLEMS', fails)); sys.exit(bool(fails))
